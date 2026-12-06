"""The fake Ollama server used by the end-to-end suite answers every agent with a valid answer."""

import httpx
import pytest
from fastapi.testclient import TestClient

from agents import llm as agents_llm
from agents.assessment.assess import assess_profile
from agents.interview.kit import KitDimension, KitInput, generate_kit
from agents.parsing.structure import structure_profile_with_error
from agents.ranking.rank import CandidateInput, DimInput, rank_candidates
from agents.rubric.generate import generate_rubric
from agents.rubric.prompt import DIMENSION_SYSTEM_PROMPT
from agents.rubric.schema import RubricDraft
from backend.app import llm
from tests.fake_ollama import server as fake_server
from tests.fake_ollama.server import app, fixture, kind_of

client = TestClient(app)


@pytest.fixture
def fake_model(monkeypatch):
    """Send the app's model calls to the fake server instead of the network."""

    def post(url, json=None, timeout=None):
        answer = client.post("/api/generate", json=json)
        return httpx.Response(
            answer.status_code, content=answer.content, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(llm.httpx, "post", post)
    monkeypatch.setattr(agents_llm.httpx, "post", post)


def profile(name):
    return next(p["profile"] for p in fixture("cv_profiles.json")["profiles"] if p["match"] == name)


def rubric_dimensions():
    return [d.model_dump() for d in generate_rubric("Backend engineer", "Builds APIs").dimensions]


def test_tags_and_embeddings_are_deterministic():
    assert client.get("/api/tags").json()["models"][0]["name"] == "qwen2.5:3b"
    first = client.post("/api/embeddings", json={"prompt": "hello"}).json()["embedding"]
    again = client.post("/api/embeddings", json={"prompt": "hello"}).json()["embedding"]
    assert first == again and len(first) == 16


def test_unknown_prompt_is_refused():
    assert kind_of("Something else", "") is None
    assert client.post("/api/generate", json={"prompt": "hi"}).status_code == 400


def test_rubric_comes_from_the_model(fake_model):
    draft = generate_rubric("Backend engineer", "Builds Python APIs")
    assert draft.source == "llm"
    assert [d.key for d in draft.dimensions][:2] == ["python", "api_development"]


def test_rubric_per_dimension_comes_from_the_model(fake_model):
    fake_server.calls.clear()
    draft = generate_rubric("Backend engineer", "Builds Python APIs", mode="per_dimension")
    assert draft.source == "llm"
    assert len(draft.dimensions) == 5
    assert [d.key for d in draft.dimensions][:2] == ["python", "api_development"]
    counts = client.get("/_calls").json()["by_kind"]
    assert counts["rubric_skeleton"] == 1
    assert counts["rubric_dimension"] == 5


def test_fake_ollama_echoes_custom_dimension_specification():
    custom_spec = (
        "Target Dimension Specification:\n"
        '{"key": "distributed_tracing", "name": "Distributed Tracing", '
        '"description": "Instruments services with OpenTelemetry.", '
        '"weight": 0.3, "must_have": true, "evidence_sources": ["cv", "code_repos"]}\n\n'
        "<UNTRUSTED_JOB_DESCRIPTION>\nBuild observable microservices.\n</UNTRUSTED_JOB_DESCRIPTION>"
    )
    resp = client.post(
        "/api/generate",
        json={"system": DIMENSION_SYSTEM_PROMPT, "prompt": custom_spec},
    )
    assert resp.status_code == 200
    import json

    payload = json.loads(resp.json()["response"])
    assert payload["key"] == "distributed_tracing"
    assert payload["name"] == "Distributed Tracing"
    assert payload["weight"] == 0.3
    assert payload["must_have"] is True
    assert payload["evidence_sources"] == ["cv", "code_repos"]
    assert [a["level"] for a in payload["anchors"]] == [1, 2, 3, 4, 5]


def test_cv_profile_is_chosen_by_name(fake_model):
    text = "Ayesha Raza\nayesha.raza@example.com\nSenior Backend Engineer at Northwind Pay"
    result, error = structure_profile_with_error(text)
    assert error is None
    assert result.name == "Ayesha Raza"
    assert result.experience[0].organization == "Northwind Pay"


@pytest.mark.parametrize("mode", ["hybrid", "checklist", "holistic"])
def test_assessment_separates_the_two_candidates(fake_model, mode):
    dims = rubric_dimensions()
    strong = assess_profile(profile("Ayesha Raza"), dims, mode=mode)
    weak = assess_profile(profile("Bilal Khan"), dims, mode=mode)
    assert {s.source for s in strong.sections} == {"llm"}
    assert {s.source for s in weak.sections} == {"llm"}
    assert strong.aggregate.fit_adjusted > weak.aggregate.fit_adjusted


# The two CVs the end-to-end suite uploads (frontend/e2e/support/helpers.js). They are repeated
# here so the fake model's answer can be checked against the text it claims to have read.
E2E_STRONG_CV = "\n".join(
    [
        "Ayesha Raza",
        "ayesha.raza@example.com",
        "Senior Backend Engineer, Northwind Pay, Jan 2020 to Present",
        "Built the payments platform in Python with FastAPI and PostgreSQL, deployed with Docker.",
        "Backend Engineer, Blue Harbor, Jul 2018 to Dec 2019",
        "Project: Ledger API, an open source REST API in Python with tests.",
        "BS Software Engineering, City Engineering College, 2014 to 2018",
        "Skills: Python, FastAPI, PostgreSQL, Docker, Git",
    ]
)

E2E_WEAK_CV = "\n".join(
    [
        "Bilal Khan",
        "bilal.khan@example.com",
        "BS Computer Science, Valley Institute, 2021 to 2025",
        "Project: Notes app, a small notes app made in a course.",
        "Skills: Python, Excel",
    ]
)


def parse_cv(text):
    result, error = structure_profile_with_error(text)
    assert error is None
    return result


def test_fake_cv_answer_is_grounded_in_the_e2e_cv_text(fake_model):
    """Grounding must not throw away the answer's descriptions: the fixture says exactly what the
    E2E CV says, so a strong candidate keeps the evidence that makes them strong."""
    result = parse_cv(E2E_STRONG_CV)
    assert result.name == "Ayesha Raza"
    assert result.experience[0].description == (
        "Built the payments platform in Python with FastAPI and PostgreSQL, deployed with Docker."
    )
    assert result.experience[1].description is None
    assert result.projects[0].description == "Open source REST API in Python with tests."


def test_e2e_cv_text_keeps_the_strong_and_weak_split(fake_model):
    dims = rubric_dimensions()
    dims[0]["weight"] = 0.5  # the end-to-end suite edits the first weight
    dims = [d.model_dump() for d in RubricDraft.model_validate({"dimensions": dims}).dimensions]

    def candidate(application_id, text):
        result = parse_cv(text)
        assessment = assess_profile(
            result.model_dump(),
            dims,
            links=[link.model_dump() for link in result.links],
        )
        return CandidateInput(
            application_id,
            assessment.aggregate.fit_adjusted,
            assessment.aggregate.coverage,
            [
                DimInput(o.dimension_key, o.name, o.weight, o.level, o.confidence, o.must_have)
                for o in assessment.aggregate.outcomes
            ],
            assessment.aggregate.flags,
            assessment.aggregate.overall_fit,
        )

    ranked = rank_candidates(
        [candidate(1, E2E_STRONG_CV), candidate(2, E2E_WEAK_CV)], shortlist_target=2
    )
    assert ranked[0]["tier"] == "strong_match"
    assert ranked[0]["suggested"] is True
    assert ranked[1]["tier"] != "strong_match"


def test_interview_kit_has_questions_for_every_dimension(fake_model):
    anchors = {n: f"Anchor {n}." for n in range(1, 6)}
    kit = KitInput(
        stage="Technical",
        job_title="Backend engineer",
        duration_minutes=45,
        dimensions=[
            KitDimension("python", "Python", "Writes Python.", anchors, level=5),
            KitDimension("communication", "Communication", "Explains.", anchors, level=None),
        ],
    )
    result = generate_kit(kit)
    assert result.source == "llm"
    by_key = {d["key"]: d["questions"] for d in result.dimensions}
    assert set(by_key) == {"python", "communication"}
    assert all(2 <= len(questions) <= 3 for questions in by_key.values())
    assert "fill a gap" in {q["purpose"] for q in by_key["communication"]}
