"""Hardened model structuring: chunking, grounding, limits, merging and provenance."""

import json

from agents.parsing import structure
from agents.parsing.extract import extract_document
from agents.parsing.schema import Certification, Link, Profile, Project
from agents.parsing.structure import (
    ParseResult,
    profile_quality,
    reconcile_links,
    structure_profile_detailed,
    structure_profile_with_error,
)

from .parsing_pdfs import write_pdf

LONG_CV = (
    "Jane Doe\njane@example.com\n+92 300 1234567\n"
    "EDUCATION\nBSc Computer Science\nNUST, 2019 - 2023\n"
    "EXPERIENCE\nSoftware Engineer\nAcme Corp\n2021 - 2023\n"
    + "Built APIs and services for payments and reporting. "
    * 10
)


def reply(monkeypatch, value):
    monkeypatch.setattr(
        structure.llm,
        "generate_json",
        lambda *a, **k: value if isinstance(value, str) else json.dumps(value),
    )


def test_chunking_reads_the_whole_cv_and_merges_the_answers(monkeypatch):
    calls = []

    def fake(prompt, system=None, **k):
        calls.append(prompt)
        return json.dumps({"skills": ["Python"]})

    monkeypatch.setattr(structure.llm, "generate_json", fake)
    monkeypatch.setattr(structure, "MAX_CHARS", 80)
    monkeypatch.setattr(structure, "MAX_CHUNKS", 20)
    monkeypatch.setattr(structure, "CHUNK_OVERLAP", 20)
    text = "\n".join(f"Line {index} of a longer CV" for index in range(30))
    result = structure_profile_detailed(text)
    assert len(calls) > 1
    assert result.chunks == len(calls)
    assert result.model_used is True
    assert result.error is None
    assert result.profile.skills == ["Python"]


def test_a_failing_chunk_keeps_the_other_answers_and_reports_the_error(monkeypatch):
    calls = []

    def fake(prompt, system=None, **k):
        calls.append(prompt)
        if len(calls) == 1:
            return json.dumps({"skills": ["Python"]})
        raise RuntimeError("model stopped")

    monkeypatch.setattr(structure.llm, "generate_json", fake)
    monkeypatch.setattr(structure, "MAX_CHARS", 80)
    monkeypatch.setattr(structure, "MAX_CHUNKS", 20)
    monkeypatch.setattr(structure, "CHUNK_OVERLAP", 20)
    text = "\n".join(f"Line {index} of a longer CV" for index in range(30))
    result = structure_profile_detailed(text)
    assert result.model_used is True
    assert result.used_fallback is False
    assert "model stopped" in result.error
    assert result.profile.skills == ["Python"]


def test_ungrounded_model_fields_are_removed(monkeypatch):
    reply(
        monkeypatch,
        {
            "education": [{"institution": "Invented University", "degree": "BSc Computer Science"}],
            "experience": [{"title": "Software Engineer", "organization": "Fake Corp"}],
        },
    )
    result = structure_profile_detailed(LONG_CV)
    assert result.profile.education[0].institution is None
    assert result.profile.education[0].degree == "BSc Computer Science"
    assert result.profile.experience[0].organization is None
    assert result.profile.experience[0].title == "Software Engineer"
    assert "education.institution" in result.dropped_fields
    assert any("not found in the CV text" in warning for warning in result.warnings)


def test_model_entries_are_capped(monkeypatch):
    reply(monkeypatch, {"projects": [{"name": f"Project {index}"} for index in range(30)]})
    profile, error = structure_profile_with_error("Jane Doe")
    assert error is None
    assert len(profile.projects) == 20


def test_rules_fill_sections_the_model_left_empty(monkeypatch):
    reply(monkeypatch, {"name": "Jane Doe", "skills": ["Python"]})
    profile = structure.structure_profile(LONG_CV)
    assert profile.skills == ["Python"]
    assert [entry.institution for entry in profile.education] == ["NUST"]
    assert [entry.title for entry in profile.experience] == ["Software Engineer"]


def test_fallback_builds_the_profile_from_sections(monkeypatch):
    monkeypatch.setattr(
        structure.llm, "generate_json", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down"))
    )
    result = structure_profile_detailed(LONG_CV)
    assert result.used_fallback is True
    assert result.model_used is False
    assert "down" in result.error
    assert result.profile.name == "Jane Doe"
    assert result.profile.education
    assert any("rule-based parser built the whole profile" in item for item in result.warnings)


def test_quality_record_counts_entries_and_links(monkeypatch):
    reply(monkeypatch, {"name": "Jane Doe"})
    profile = structure.structure_profile("Jane Doe\ngithub.com/jane/repo")
    quality = profile_quality(profile)
    assert quality["links"] == 1
    assert quality["entries"]["projects"] == 0
    assert quality["model_used"] is True
    assert quality["used_fallback"] is False


def test_parse_result_quality_exposes_fallback_state():
    result = ParseResult(profile=Profile(), error="down", used_fallback=True)
    assert result.quality()["used_fallback"] is True
    assert result.quality()["model_used"] is False


def test_project_link_can_come_from_the_label():
    profile = Profile(
        projects=[Project(name="Portfolio Site")],
        links=[Link(url="https://example.org/work", kind="portfolio", label="Portfolio Site")],
    )
    reconcile_links(profile)
    assert profile.projects[0].link == "https://example.org/work"


def test_project_link_can_come_from_the_project_text():
    profile = Profile(
        projects=[Project(name="Alpha", source_text="See https://gitlab.com/jane/alpha-repo")],
        links=[Link(url="https://gitlab.com/jane/alpha-repo", kind="code_repository")],
    )
    reconcile_links(profile)
    assert profile.projects[0].link == "https://gitlab.com/jane/alpha-repo"


def test_certificate_link_can_come_from_the_credential_id():
    profile = Profile(
        certifications=[Certification(name="Cloud", credential_id="ABC123")],
        links=[Link(url="https://credly.com/badges/ABC123", kind="certificate")],
    )
    reconcile_links(profile)
    assert profile.certifications[0].link == "https://credly.com/badges/ABC123"


def test_document_attaches_pages_to_entries_and_links(tmp_path, monkeypatch):
    path = write_pdf(
        tmp_path / "cv.pdf",
        [
            [(10, 20, "Jane Doe"), (10, 30, "Summary"), (10, 40, "A short summary.")],
            [
                (10, 20, "Experience"),
                (10, 30, "Software Engineer"),
                (10, 40, "Acme Corp, 2021 - 2023"),
                (10, 50, "https://github.com/jane/cvere"),
            ],
        ],
    )
    document = extract_document(path)
    reply(
        monkeypatch,
        {
            "experience": [
                {"title": "Software Engineer", "organization": "Acme Corp", "start": "2021"}
            ]
        },
    )
    profile = structure.structure_profile(
        document.text, [annotation.uri for annotation in document.annotations], document
    )
    assert profile.experience[0].page == 2
    assert profile.experience[0].source_text
    link = next(link for link in profile.links if "cvere" in (link.url or ""))
    assert link.page == 2


def test_model_contact_fields_are_overridden(monkeypatch):
    reply(monkeypatch, {"email": "invented@example.org", "name": "Invented Person"})
    profile = structure.structure_profile("Jane Doe\njane@example.com\n+92 300 1234567")
    assert profile.name == "Jane Doe"
    assert profile.email == "jane@example.com"
    assert profile.phone == "+92 300 1234567"


def test_model_links_are_always_replaced(monkeypatch):
    reply(
        monkeypatch,
        {"links": [{"url": "https://invented.example/portfolio", "kind": "portfolio"}]},
    )
    profile = structure.structure_profile("Jane Doe\ngithub.com/jane/repo")
    assert [link.url for link in profile.links] == ["https://github.com/jane/repo"]
