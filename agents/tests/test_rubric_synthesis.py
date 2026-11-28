"""Standalone tests for Stage 3B dynamic rubric synthesis, fallback, and orchestration."""

from __future__ import annotations

import io
import json
import re

import docx
import pytest

from agents import rubric as pkg
from agents.rubric import fallback as fallback_mod
from agents.rubric import generate as generate_mod
from agents.rubric import parser as parser_mod
from agents.rubric.fallback import FALLBACK_WARNING, fallback_rubric
from agents.rubric.generate import (
    MAX_ATTEMPTS,
    SOFT_SKILL_TERMS,
    TEMPERATURE,
    TIMEOUT_SECONDS,
    apply_lint,
    enforce_must_have_cap,
    generate_rubric,
    strip_soft_skill_must_haves,
)
from agents.rubric.jd_schema import (
    CertificationItem,
    DegreeRequirement,
    ExtractedItem,
    JobMetadata,
    ParsedJobDescription,
)
from agents.rubric.lint import (
    FAIRNESS_PREFIX,
    MAX_MUST_HAVE,
    MAX_WEIGHT,
    POSTING_PREFIX,
    lint_rubric,
)
from agents.rubric.prompt import (
    EXAMPLE,
    MAX_CHARS,
    SYSTEM_PROMPT,
    build_prompt,
    build_synthesis_prompt,
    retry_prompt,
)
from agents.rubric.receiver import receive_job_description
from agents.rubric.rule_fallback import RuleBasedFallbackParser
from agents.rubric.schema import MAX_DIMENSIONS, MIN_DIMENSIONS, RubricDraft
from agents.tests.conftest import (
    SAMPLE_CV_JD_WITH_BOILERPLATE,
    make_rubric_payload,
)

_VAGUE_ADJECTIVES_RE = re.compile(
    r"\b(?:good|excellent|strong|proficient|familiar|knowledge\s+of|"
    r"understanding\s+of|experience\s+with)\b",
    re.IGNORECASE,
)


def _build_docx_bytes(paragraphs: list[str]) -> bytes:
    document = docx.Document()
    for para in paragraphs:
        document.add_paragraph(para)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def test_stage3b_exports_and_constants():
    assert pkg.FALLBACK_WARNING == FALLBACK_WARNING
    assert pkg.SYSTEM_PROMPT == SYSTEM_PROMPT
    assert pkg.apply_lint is apply_lint
    assert pkg.build_prompt is build_prompt
    assert pkg.build_synthesis_prompt is build_synthesis_prompt
    assert pkg.enforce_must_have_cap is enforce_must_have_cap
    assert pkg.fallback_rubric is fallback_rubric
    assert pkg.generate_rubric is generate_rubric
    assert pkg.retry_prompt is retry_prompt
    assert pkg.strip_soft_skill_must_haves is strip_soft_skill_must_haves

    assert MAX_CHARS == 6000
    assert MAX_ATTEMPTS == 3
    assert TEMPERATURE == 0.2
    assert TIMEOUT_SECONDS is None
    assert SOFT_SKILL_TERMS == (
        "communication",
        "teamwork",
        "collaboration",
        "attitude",
        "soft_skill",
    )


def test_prompt_builder_bounded_and_structured_ac_p1_to_p3():
    # EXAMPLE is a valid RubricDraft with zero vague anchor adjectives
    example_draft = RubricDraft.model_validate_json(EXAMPLE)
    assert MIN_DIMENSIONS <= len(example_draft.dimensions) <= MAX_DIMENSIONS
    for dim in example_draft.dimensions:
        for anchor in dim.anchors:
            assert not _VAGUE_ADJECTIVES_RE.search(anchor.description), anchor.description

    # AC-P2: SYSTEM_PROMPT rules
    sys_lower = SYSTEM_PROMPT.lower()
    assert '"dimensions"' in SYSTEM_PROMPT
    assert '"notes"' in SYSTEM_PROMPT
    assert "3 to 8" in SYSTEM_PROMPT
    assert "never must_have" in sys_lower
    assert "top university" in sys_lower
    assert "ivy league" in sys_lower
    assert "tier 1" in sys_lower
    for src in ("cv", "links", "code_repos", "publications", "certifications", "interview"):
        assert src in SYSTEM_PROMPT

    # AC-P1: Structured Stage 2 + bounded clean_text
    received = receive_job_description(SAMPLE_CV_JD_WITH_BOILERPLATE)
    parsed = RuleBasedFallbackParser().parse(
        received.raw_text, title="Senior Computer Vision Engineer"
    )
    long_clean = received.clean_text + ("\nAdditional context line." * 400)
    prompt = build_prompt(
        "Senior Computer Vision Engineer",
        SAMPLE_CV_JD_WITH_BOILERPLATE,
        "CUDA optimization",
        parsed=parsed,
        clean_text=long_clean,
        received=received,
        explicit_preferences=["Female"],
    )
    assert len(prompt) <= MAX_CHARS
    assert "Senior Computer Vision Engineer" in prompt
    assert "Minimum Qualifications" in prompt
    assert "Preferred Qualifications" in prompt
    assert "Responsibilities" in prompt
    assert "Clean Posting Context" in prompt
    assert "Female" in prompt
    assert "Equal Opportunity Employer" not in prompt

    # Fallback raw build_prompt without parsed is also bounded
    raw_prompt = build_prompt("Backend", "X " * 8000, "Python")
    assert len(raw_prompt) <= MAX_CHARS
    assert "Backend" in raw_prompt

    # AC-P3: retry_prompt embeds required markers
    retried = retry_prompt(prompt, "dimensions: minimum 3 required; invalid JSON")
    assert "previous answer was invalid" in retried.lower()
    assert "minimum 3 required" in retried
    assert "3 to 8" in retried


@pytest.mark.parametrize(
    ("title", "desc", "reqs", "expected_sources", "expect_non_empty_must_have"),
    [
        (
            "Registered Nurse - ICU",
            (
                "Responsibilities:\n"
                "- Monitor intensive care patients and administer critical medications.\n"
                "- Coordinate patient triage and bedside care with attending physicians.\n"
                "Minimum Qualifications:\n"
                "- Active RN license required.\n"
                "- Bachelor's degree in Nursing required.\n"
                "- 2+ years of acute clinical care experience.\n"
                "Preferred Qualifications:\n"
                "- BLS certification preferred.\n"
            ),
            "",
            {"cv", "certifications", "interview"},
            True,
        ),
        (
            "Warehouse Logistics Coordinator",
            (
                "Manage daily freight dispatch, forklift safety audits, and vendor shipping "
                "schedules across two distribution hubs. Requires 3+ years of supply chain "
                "operations experience, OSHA safety compliance certification, and inventory "
                "reconciliation skills. Bilingual Spanish fluency preferred."
            ),
            "",
            {"cv", "certifications"},
            True,
        ),
        (
            "Assistant Professor in Computer Science",
            (
                "Responsibilities:\n"
                "- Teach undergraduate and graduate courses in algorithms.\n"
                "- Supervise PhD and Master's students.\n"
                "Qualifications:\n"
                "- Earned PhD in Computer Science required.\n"
                "- Peer-reviewed publication record in IEEE or ACM venues.\n"
                "- Securing external research grants is preferred.\n"
            ),
            "",
            {"cv", "publications", "interview"},
            True,
        ),
        (
            "Front Desk Receptionist",
            (
                "Answer multi-line phone calls, greet visitors, and manage calendar appointments. "
                "Strong communication and teamwork skills required. Prior office coordination."
            ),
            "",
            {"cv", "interview"},
            False,
        ),
        (
            "Office Helper",
            "Need someone to help around the office.",
            "",
            {"cv"},
            False,
        ),
    ],
)
def test_fallback_role_agnostic_and_observable_ac_f1_to_f3(
    monkeypatch, title, desc, reqs, expected_sources, expect_non_empty_must_have
):
    # Ensure fallback_rubric is 100% offline (never calls llm)
    monkeypatch.setattr(
        parser_mod.llm,
        "generate_json",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("LLM should not be called")),
    )

    draft = fallback_rubric(title, desc, reqs)
    assert draft.source == "fallback"
    assert FALLBACK_WARNING in draft.warnings
    assert MIN_DIMENSIONS <= len(draft.dimensions) <= MAX_DIMENSIONS

    total_weight = sum(d.weight for d in draft.dimensions)
    assert abs(total_weight - 1.0) <= 1e-6
    for dim in draft.dimensions:
        assert 0.0 < dim.weight <= MAX_WEIGHT
        assert len(dim.anchors) == 5
        for anchor in dim.anchors:
            assert not _VAGUE_ADJECTIVES_RE.search(anchor.description), anchor.description

    must_haves = [d for d in draft.dimensions if d.must_have]
    assert len(must_haves) <= MAX_MUST_HAVE
    if expect_non_empty_must_have:
        assert len(must_haves) >= 1
    for dim in must_haves:
        ident = f"{dim.key} {dim.name}".lower()
        assert not any(term in ident for term in SOFT_SKILL_TERMS)

    all_sources = {src for d in draft.dimensions for src in d.evidence_sources}
    assert expected_sources.issubset(all_sources), (all_sources, expected_sources)


def test_fallback_reuses_pre_parsed_and_supports_2_and_3_arg_calls(monkeypatch):
    received = receive_job_description(SAMPLE_CV_JD_WITH_BOILERPLATE)
    parsed = RuleBasedFallbackParser().parse(
        received.raw_text, title="Senior Computer Vision Engineer"
    )

    monkeypatch.setattr(
        fallback_mod,
        "receive_job_description",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("Should reuse received")),
    )
    monkeypatch.setattr(
        fallback_mod.RuleBasedFallbackParser,
        "parse",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("Should reuse parsed")),
    )

    reused = fallback_rubric(
        "Senior Computer Vision Engineer",
        SAMPLE_CV_JD_WITH_BOILERPLATE,
        parsed=parsed,
        received=received,
    )
    assert reused.source == "fallback"
    assert MIN_DIMENSIONS <= len(reused.dimensions) <= MAX_DIMENSIONS


def test_fallback_2_and_3_arg_compatibility():
    d2 = fallback_rubric("Backend Engineer", "Build Python APIs and PostgreSQL schemas.")
    d3 = fallback_rubric(
        "Backend Engineer",
        "Build Python APIs.",
        "3+ years Python and PostgreSQL required.",
    )
    assert d2.source == "fallback"
    assert d3.source == "fallback"
    assert abs(sum(d.weight for d in d3.dimensions) - 1.0) <= 1e-6


def test_generate_rubric_llm_success_retry_and_fallback_ac_g1(monkeypatch):
    valid_payload = {
        **make_rubric_payload(
            "python_apis",
            "postgresql_schemas",
            "automated_testing",
            "communication",
            weights=[0.35, 0.30, 0.20, 0.15],
        ),
        "notes": [],
    }
    valid_payload["dimensions"][0]["must_have"] = True
    valid_payload["dimensions"][1]["must_have"] = True
    valid_payload["dimensions"][3]["must_have"] = True  # soft skill to be stripped

    # Keep Stage 2 deterministic offline while testing Stage 3B LLM retries
    monkeypatch.setattr(
        generate_mod,
        "parse_job_description",
        lambda raw, title="": RuleBasedFallbackParser().parse(raw, title=title),
    )

    calls: list[dict] = []
    replies = iter(["{invalid json", f"```json\n{json.dumps(valid_payload)}\n```"])

    def fake_synth(prompt: str, system: str | None = None, **kwargs) -> str:
        calls.append({"prompt": prompt, "system": system, **kwargs})
        return next(replies)

    monkeypatch.setattr(generate_mod.llm, "generate_json", fake_synth)

    draft = generate_rubric("Backend Engineer", SAMPLE_CV_JD_WITH_BOILERPLATE)
    assert len(calls) == 2
    assert calls[0]["temperature"] == TEMPERATURE
    assert calls[0]["timeout"] is None
    assert "previous answer was invalid" in calls[1]["prompt"].lower()
    assert draft.source == "llm"
    assert FALLBACK_WARNING not in draft.warnings
    assert "must_have removed from soft skill 'communication'" in draft.warnings
    assert not any(d.key == "communication" and d.must_have for d in draft.dimensions)
    # EEO footer stripped from clean_text so zero spurious posting warnings
    assert not any(w.startswith(POSTING_PREFIX) for w in draft.warnings)

    # Exhausted validation retries trigger fallback cleanly
    retry_calls = []
    monkeypatch.setattr(
        generate_mod.llm,
        "generate_json",
        lambda *_a, **_k: retry_calls.append(1) or "not json at all",
    )
    fb_draft = generate_rubric("Backend Engineer", "Build Python REST APIs and SQL schemas.")
    assert len(retry_calls) == MAX_ATTEMPTS
    assert fb_draft.source == "fallback"
    assert FALLBACK_WARNING in fb_draft.warnings

    # Transport error switches immediately to fallback
    transport_calls = []

    def fail_transport(*_a, **_k):
        transport_calls.append(1)
        raise ConnectionError("server unreachable")

    monkeypatch.setattr(generate_mod.llm, "generate_json", fail_transport)
    err_draft = generate_rubric("Backend Engineer", "Build Python REST APIs and SQL schemas.")
    assert len(transport_calls) == 1
    assert err_draft.source == "fallback"
    assert FALLBACK_WARNING in err_draft.warnings


def test_constraint_enforcement_soft_skills_and_must_have_cap_ac_g2():
    payload = make_rubric_payload(
        "python_core",
        "system_design",
        "sql_databases",
        "cloud_ops",
        "communication_skills",
        "english_proficiency",
        weights=[0.25, 0.22, 0.18, 0.15, 0.10, 0.10],
    )
    for dim in payload["dimensions"]:
        dim["must_have"] = True

    draft = RubricDraft.model_validate(payload)
    stripped = strip_soft_skill_must_haves(draft)
    assert "must_have removed from soft skill 'communication_skills'" in stripped.warnings
    by_key = {d.key: d for d in stripped.dimensions}
    assert by_key["communication_skills"].must_have is False
    # Explicit language proficiency is preserved
    assert by_key["english_proficiency"].must_have is True

    capped = enforce_must_have_cap(stripped)
    kept_mh = [d.key for d in capped.dimensions if d.must_have]
    assert len(kept_mh) == MAX_MUST_HAVE
    # Top 3 weighted non-soft dimensions remain must_have
    assert set(kept_mh) == {"python_core", "system_design", "sql_databases"}


def test_clean_text_posting_lint_explicit_prefs_and_apply_lint_round_trip_ac_g3(monkeypatch):
    # Keep Stage 2 deterministic offline and default Stage 3B to fallback
    monkeypatch.setattr(
        generate_mod,
        "parse_job_description",
        lambda raw, title="": RuleBasedFallbackParser().parse(raw, title=title),
    )
    monkeypatch.setattr(
        generate_mod.llm,
        "generate_json",
        lambda *_a, **_k: (_ for _ in ()).throw(ConnectionError("offline")),
    )

    # 1. Real unrequested bias in JD body MUST still trigger posting warning
    biased_jd = (
        "Front Desk Coordinator\n\n"
        "Responsibilities:\n- Greet visitors.\n"
        "Requirements:\n- Must be young and energetic.\n\n"
        "Equal Opportunity Employer:\nWe do not discriminate by age, gender, or religion."
    )
    biased_draft = generate_rubric("Front Desk Coordinator", biased_jd)
    posting_warns = [w for w in biased_draft.warnings if w.startswith(POSTING_PREFIX)]
    assert any("'young'" in w for w in posting_warns)
    assert not any("'gender'" in w or "'religion'" in w for w in posting_warns)

    # 2. Explicit recruiter preference & explicit language requirement + 1-arg round-trip
    llm_pref_payload = {
        **make_rubric_payload(
            "reception_duties",
            "spoken_language",
            "scheduling_tools",
            weights=[0.4, 0.35, 0.25],
        ),
        "notes": [],
    }
    llm_pref_payload["dimensions"][0]["description"] = (
        "Female front-desk receptionist per recruiter role preference."
    )
    llm_pref_payload["dimensions"][1]["description"] = (
        "Native English speaker for live client phone reception."
    )
    monkeypatch.setattr(
        generate_mod.llm,
        "generate_json",
        lambda *_a, **_k: json.dumps(llm_pref_payload),
    )

    rec_jd = (
        "Receptionist\n\n"
        "Recruiter preference: Female for front desk reception. "
        "Language requirement: native English speaker.\n"
        "Equal Opportunity Employer:\nEqual opportunity regardless of race or religion."
    )
    pref_draft = generate_rubric("Receptionist", rec_jd)
    assert pref_draft.source == "llm"
    assert not any(w.startswith(POSTING_PREFIX) for w in pref_draft.warnings)
    assert not any(w.startswith(FAIRNESS_PREFIX) for w in pref_draft.warnings)
    assert any("female" in n.lower() for n in pref_draft.notes)
    assert any("native speaker" in n.lower() for n in pref_draft.notes)

    # 1-arg apply_lint(draft) after manual edit preserves suppression via draft.notes
    # and strips stale fairness warnings without accumulating duplicates
    edited = pref_draft.model_copy(
        update={
            "warnings": [
                FALLBACK_WARNING,
                "posting: description contains protected attribute 'age'",
                "fairness: stale warning that must be stripped",
            ]
        }
    )
    edited.dimensions[0] = edited.dimensions[0].model_copy(
        update={"description": "Female candidate handling front desk check-ins."}
    )
    re_linted = apply_lint(edited)
    assert FALLBACK_WARNING in re_linted.warnings
    assert "posting: description contains protected attribute 'age'" in re_linted.warnings
    assert "fairness: stale warning that must be stripped" not in re_linted.warnings
    assert not any(w.startswith(FAIRNESS_PREFIX) for w in re_linted.warnings)

    # Explicit parameter override also propagates into notes without needing JD trigger text
    monkeypatch.setattr(
        generate_mod.llm,
        "generate_json",
        lambda *_a, **_k: (_ for _ in ()).throw(ConnectionError("offline")),
    )
    param_draft = generate_rubric(
        "Support Specialist",
        "Handle global phone support.",
        explicit_preferences=["native English speaker"],
    )
    assert any("native speaker" in n.lower() for n in param_draft.notes)
    assert not any(w.startswith(FAIRNESS_PREFIX) for w in param_draft.warnings)


def test_generate_rubric_multimodal_docx_source(monkeypatch):
    monkeypatch.setattr(
        generate_mod,
        "parse_job_description",
        lambda raw, title="": RuleBasedFallbackParser().parse(raw, title=title),
    )
    monkeypatch.setattr(
        generate_mod.llm,
        "generate_json",
        lambda *_a, **_k: (_ for _ in ()).throw(ConnectionError("offline")),
    )

    docx_bytes = _build_docx_bytes(
        [
            "Data Platform Engineer",
            "Responsibilities:",
            "- Build Apache Spark ETL pipelines in Python and SQL.",
            "- Maintain Airflow DAGs and BigQuery tables.",
            "Minimum Qualifications:",
            "- 3+ years of data engineering experience.",
            "- Proficiency in Python, SQL, and Docker.",
        ]
    )
    draft = generate_rubric("", source=docx_bytes, filename="jd.docx")
    assert draft.source == "fallback"
    assert MIN_DIMENSIONS <= len(draft.dimensions) <= MAX_DIMENSIONS
    assert abs(sum(d.weight for d in draft.dimensions) - 1.0) <= 1e-6
    assert any(
        "code_repos" in d.evidence_sources for d in draft.dimensions
    )


def test_fallback_sanitizes_gapped_native_speaker_and_protected_degree_cert():
    draft = fallback_rubric("Support", "Must be a native English speaker.")
    assert lint_rubric(draft, title="Support") == []

    parsed = ParsedJobDescription(
        job_metadata=JobMetadata(title="Policy Analyst", seniority="mid", domain="policy"),
        degree_requirement=DegreeRequirement(
            level="Master's",
            field_of_study="Gender Studies",
            is_mandatory=True,
            raw_quote="Master's degree in Gender Studies required.",
        ),
        certifications=[
            CertificationItem(
                name="Age Care Certificate",
                is_mandatory=True,
                raw_quote="Active Age Care Certificate required.",
            )
        ],
        minimum_qualifications=[
            ExtractedItem(text="Draft policy evaluation briefs", raw_quote="Draft policy briefs")
        ],
        source_text="",
    )
    deg_cert_draft = fallback_rubric("Policy Analyst", "", parsed=parsed)
    assert lint_rubric(deg_cert_draft, title="Policy Analyst") == []


def test_fallback_long_key_dedup_collision_prevented():
    prefix_43 = "a" * 43
    parsed = ParsedJobDescription(
        job_metadata=JobMetadata(title="Role", seniority="mid", domain="general"),
        minimum_qualifications=[
            ExtractedItem(text=f"{prefix_43} alpha bravo charlie delta", raw_quote="q1"),
            ExtractedItem(text=f"{prefix_43} alphabet echo foxtrot golf", raw_quote="q2"),
            ExtractedItem(text=f"{prefix_43} 2", raw_quote="q3"),
        ],
        source_text="",
    )
    draft = fallback_rubric("Role", "", parsed=parsed)
    keys = [d.key for d in draft.dimensions]
    assert len(keys) == 3
    assert len(set(keys)) == 3


def test_strip_soft_skill_must_haves_token_boundaries_and_language_exemption():
    payload = make_rubric_payload(
        "telecommunications_engineering",
        "english_communication",
        "inter_service_communication",
        "verbal_communication_skills",
        "teamwork_collaboration",
        "positive_attitude",
        "soft_skill",
        weights=[0.20, 0.15, 0.15, 0.15, 0.15, 0.10, 0.10],
    )
    for dim in payload["dimensions"]:
        dim["must_have"] = True

    out = strip_soft_skill_must_haves(RubricDraft.model_validate(payload))
    by_key = {d.key: d for d in out.dimensions}
    assert by_key["telecommunications_engineering"].must_have is True
    assert by_key["english_communication"].must_have is True
    assert by_key["inter_service_communication"].must_have is True
    assert by_key["verbal_communication_skills"].must_have is False
    assert by_key["teamwork_collaboration"].must_have is False
    assert by_key["positive_attitude"].must_have is False
    assert by_key["soft_skill"].must_have is False


def test_generate_rubric_generator_explicit_preferences_not_exhausted(monkeypatch):
    monkeypatch.setattr(
        generate_mod,
        "parse_job_description",
        lambda raw, title="": RuleBasedFallbackParser().parse(raw, title=title),
    )
    seen_prompts: list[str] = []

    def fail_after_capture(prompt: str, **_kwargs) -> str:
        seen_prompts.append(prompt)
        raise ConnectionError("offline")

    monkeypatch.setattr(generate_mod.llm, "generate_json", fail_after_capture)

    draft = generate_rubric(
        "Receptionist",
        "Greet visitors and route phone calls.",
        explicit_preferences=(p for p in ["female"]),
    )
    assert seen_prompts and "female" in seen_prompts[0].lower()
    assert "Recruiter preference: female" in draft.notes
    assert not any(w.startswith(POSTING_PREFIX) for w in draft.warnings)
    assert not any(w.startswith(FAIRNESS_PREFIX) for w in draft.warnings)


def test_fallback_degree_evidence_sources_and_prefix_mandatory_cert():
    bachelor_parsed = ParsedJobDescription(
        job_metadata=JobMetadata(title="Software Engineer", seniority="mid", domain="software"),
        degree_requirement=DegreeRequirement(
            level="Bachelor's",
            field_of_study="Computer Science",
            is_mandatory=True,
            raw_quote="Bachelor's degree in Computer Science",
        ),
        source_text="",
    )
    bachelor_draft = fallback_rubric(
        "Software Engineer",
        "Build Python APIs, publish IEEE papers, and share your portfolio. "
        "Required: RN license. Mandatory: CISSP. Preferred: BLS certification.",
        parsed=bachelor_parsed,
    )
    by_key = {d.key: d for d in bachelor_draft.dimensions}
    deg_dim = next(d for k, d in by_key.items() if "bachelor" in k)
    assert deg_dim.evidence_sources == ["cv", "certifications"]

    phd_parsed = ParsedJobDescription(
        job_metadata=JobMetadata(title="Professor", seniority="senior", domain="academia"),
        degree_requirement=DegreeRequirement(
            level="PhD",
            field_of_study="Computer Science",
            is_mandatory=True,
            raw_quote="PhD in Computer Science",
        ),
        source_text="",
    )
    phd_draft = fallback_rubric(
        "Professor",
        "Lead academic curriculum and grant applications.",
        parsed=phd_parsed,
    )
    phd_dim = next(d for d in phd_draft.dimensions if "phd" in d.key)
    assert set(phd_dim.evidence_sources) == {"cv", "certifications", "publications"}

    cert_draft = fallback_rubric(
        "Security & Compliance Lead",
        "Required: PMP. Mandatory: CISSP. Preferred: CPA. Preferred: BLS certification.",
    )
    cert_by_key = {d.key: d for d in cert_draft.dimensions}
    assert cert_by_key["pmp"].must_have is True
    assert cert_by_key["pmp"].evidence_sources == ["cv", "certifications"]
    assert cert_by_key["cissp"].must_have is True
    assert cert_by_key["cissp"].evidence_sources == ["cv", "certifications"]
    assert cert_by_key["cpa"].must_have is False
    bls_dims = [d for k, d in cert_by_key.items() if "bls" in k]
    if bls_dims:
        assert bls_dims[0].must_have is False


def test_explicit_preferences_not_truncated_in_huge_parsed_prompt():
    huge_items = [
        ExtractedItem(
            text=(
                f"Requirement number {idx}: build distributed systems component {idx} "
                + ("x" * 120)
            ),
            raw_quote=f"item {idx}",
        )
        for idx in range(50)
    ]
    huge_parsed = ParsedJobDescription(
        job_metadata=JobMetadata(title="Principal Architect", seniority="lead", domain="systems"),
        minimum_qualifications=huge_items[:25],
        responsibilities=huge_items[25:],
        source_text="Clean body text " * 200,
    )
    prompt = build_synthesis_prompt(
        huge_parsed,
        explicit_preferences=["Recruiter preference: Female role model"],
    )
    assert len(prompt) <= MAX_CHARS
    assert "Explicit Recruiter Preferences" in prompt
    assert "Female role model" in prompt


def test_service_communication_soft_skill_stripped_while_tech_preserved(monkeypatch):
    payload = make_rubric_payload(
        "customer_service_communication_skills",
        "client_service_communication",
        "inter_service_communication",
        "microservice_communication",
        "service_mesh_communication",
        "telecommunications_engineering",
        "english_communication",
        weights=[0.18, 0.14, 0.14, 0.14, 0.14, 0.13, 0.13],
    )
    for dim in payload["dimensions"]:
        dim["must_have"] = True

    stripped = strip_soft_skill_must_haves(RubricDraft.model_validate(payload))
    by_key = {d.key: d for d in stripped.dimensions}
    assert by_key["customer_service_communication_skills"].must_have is False
    assert by_key["client_service_communication"].must_have is False
    assert (
        "must_have removed from soft skill 'customer_service_communication_skills'"
        in stripped.warnings
    )
    assert (
        "must_have removed from soft skill 'client_service_communication'"
        in stripped.warnings
    )
    assert by_key["inter_service_communication"].must_have is True
    assert by_key["microservice_communication"].must_have is True
    assert by_key["service_mesh_communication"].must_have is True
    assert by_key["telecommunications_engineering"].must_have is True
    assert by_key["english_communication"].must_have is True

    monkeypatch.setattr(
        generate_mod,
        "parse_job_description",
        lambda raw, title="": RuleBasedFallbackParser().parse(raw, title=title),
    )
    monkeypatch.setattr(
        generate_mod.llm,
        "generate_json",
        lambda *_a, **_k: (_ for _ in ()).throw(ConnectionError("offline")),
    )
    e2e = generate_rubric(
        "Customer Support Specialist",
        "Minimum Qualifications:\n"
        "- Customer service communication skills\n"
        "- Ticketing system management\n"
        "- Escalation handling",
    )
    e2e_by_key = {d.key: d for d in e2e.dimensions}
    assert any(
        "customer_service_communication" in k and not d.must_have for k, d in e2e_by_key.items()
    )


def test_fallback_sanitizes_protected_title_and_empty_degree_field():
    exp_draft = fallback_rubric(
        "Young Female Receptionist",
        "3+ years front desk experience. Manage calendars and greet guests.",
    )
    assert (
        lint_rubric(
            exp_draft,
            title="Young Female Receptionist",
            description="3+ years front desk experience. Manage calendars and greet guests.",
        )
        == []
    )
    assert not any(
        "young" in d.description.lower() or "female" in d.description.lower()
        for d in exp_draft.dimensions
    )

    padded_draft = fallback_rubric("Native English Speaker Helper", "General duties.")
    assert lint_rubric(padded_draft, title="Native English Speaker Helper") == []

    all_protected_draft = fallback_rubric("Young / Female", "General duties.")
    assert lint_rubric(all_protected_draft, title="Young / Female") == []
    core_dim = next(d for d in all_protected_draft.dimensions if d.key == "core_role_execution")
    assert core_dim.description.endswith("for the role.")

    parsed = ParsedJobDescription(
        job_metadata=JobMetadata(title="Analyst", seniority="mid", domain="policy"),
        degree_requirement=DegreeRequirement(
            level="Bachelor's",
            field_of_study="Gender",
            is_mandatory=True,
            raw_quote="Bachelor's degree in Gender required.",
        ),
        minimum_qualifications=[
            ExtractedItem(text="Draft evaluation summaries", raw_quote="Draft evaluation summaries")
        ],
        source_text="",
    )
    deg_draft = fallback_rubric("Analyst", "", parsed=parsed)
    assert lint_rubric(deg_draft, title="Analyst") == []
    deg_dim = next(d for d in deg_draft.dimensions if "bachelor" in d.key)
    assert deg_dim.description == "Verifies academic qualification: Bachelor's Degree."


def test_fallback_strips_vague_adjectives_inside_gapped_native_speaker():
    draft = fallback_rubric(
        "Support",
        "Must be a native strong proven English speaker. Handle tickets and triage.",
    )
    assert lint_rubric(draft, title="Support") == []
