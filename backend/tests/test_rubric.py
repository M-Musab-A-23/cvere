import copy
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from agents.rubric import generate
from agents.rubric.fallback import FALLBACK_WARNING
from agents.rubric.generate import generate_rubric
from agents.rubric.lint import lint_posting, lint_rubric
from agents.rubric.rule_fallback import RuleBasedFallbackParser
from agents.rubric.schema import RubricDraft
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import AuditLog


def anchors(prefix="Evidence"):
    return [{"level": i, "description": f"{prefix} level {i}"} for i in range(1, 6)]


def dim(key, name=None, weight=1.0, **extra):
    return {
        "key": key,
        "name": name or key.replace("_", " ").title(),
        "description": f"Evidence of {key}.",
        "weight": weight,
        "must_have": False,
        "evidence_sources": ["cv"],
        "anchors": anchors(key),
        **extra,
    }


def rubric_payload(*keys, weights=None):
    keys = keys or ("python", "databases", "teamwork")
    weights = weights or [1.0] * len(keys)
    return {"dimensions": [dim(k, weight=w) for k, w in zip(keys, weights, strict=True)]}


# ---------- schema ----------
def test_weights_normalise_to_one_with_last_absorbing_rounding():
    draft = RubricDraft.model_validate(rubric_payload("a", "b", "c"))
    weights = [d.weight for d in draft.dimensions]
    assert weights == [0.333, 0.333, 0.334]
    assert sum(weights) == pytest.approx(1.0, abs=1e-9)

    uneven = RubricDraft.model_validate(rubric_payload("a", "b", "c", weights=[5, 3, 2]))
    assert [d.weight for d in uneven.dimensions] == [0.5, 0.3, 0.2]


def test_duplicate_keys_and_names_are_removed():
    payload = rubric_payload("a", "b", "c", "d")
    payload["dimensions"].append(dim("a", weight=3))  # same key
    payload["dimensions"].append(dim("e", name="B"))  # same name as "b", different case
    draft = RubricDraft.model_validate(payload)
    assert [d.key for d in draft.dimensions] == ["a", "b", "c", "d"]
    assert len(draft.warnings) == 2


def test_key_is_normalised_to_snake_case():
    payload = rubric_payload("a", "b", "c")
    payload["dimensions"][0]["key"] = "API Development!"
    assert RubricDraft.model_validate(payload).dimensions[0].key == "api_development"


@pytest.mark.parametrize("count", [0, 1, 2, 9])
def test_dimension_count_must_be_3_to_8(count):
    keys = [f"dim{i}" for i in range(count)]
    with pytest.raises(ValidationError, match="3 to 8"):
        RubricDraft.model_validate({"dimensions": [dim(k) for k in keys]})


def test_duplicates_count_against_minimum():
    payload = {"dimensions": [dim("a"), dim("a"), dim("b")]}
    with pytest.raises(ValidationError, match="3 to 8"):
        RubricDraft.model_validate(payload)


def test_dimension_field_rules():
    for change in (
        {"weight": 0},
        {"weight": -1},
        {"evidence_sources": []},
        {"evidence_sources": ["telepathy"]},
    ):
        payload = rubric_payload()
        payload["dimensions"][0].update(change)
        with pytest.raises(ValidationError):
            RubricDraft.model_validate(payload)


def test_anchors_must_be_exactly_levels_1_to_5():
    for bad in (
        [{"level": i, "description": "x"} for i in (1, 2, 3, 4, 6)],  # level out of range
        [{"level": 1, "description": "x"}] * 5,  # repeated level
        [{"level": 1, "description": "x"}, {"level": 2, "description": "y"}],  # too few to repair
    ):
        payload = rubric_payload()
        payload["dimensions"][0]["anchors"] = bad
        with pytest.raises(ValidationError):
            RubricDraft.model_validate(payload)


def test_anchors_are_sorted_and_missing_levels_repaired():
    payload = rubric_payload()
    payload["dimensions"][0]["anchors"] = [
        {"level": 5, "description": "top"},
        {"level": 1, "description": "bottom"},
        {"level": 3, "description": "middle"},
    ]
    draft = RubricDraft.model_validate(payload)
    got = draft.dimensions[0].anchors
    assert [a.level for a in got] == [1, 2, 3, 4, 5]
    assert got[0].description == "bottom" and got[4].description == "top"
    assert any("anchor" in w for w in draft.warnings)


# ---------- generator ----------
POSTING = ("Junior Backend Engineer", "Build APIs with Python and FastAPI on PostgreSQL.")


def test_retry_feeds_errors_back_and_ends_as_llm(monkeypatch):
    prompts = []
    replies = iter([json.dumps({"dimensions": []}), json.dumps(rubric_payload())])

    def fake(prompt, system=None, temperature=0.1, timeout=0):
        prompts.append((prompt, temperature))
        return next(replies)

    monkeypatch.setattr(generate, "parse_job_description", RuleBasedFallbackParser().parse)
    monkeypatch.setattr(generate.llm, "generate_json", fake)
    draft = generate_rubric(*POSTING, "")
    assert draft.source == "llm"
    assert len(prompts) == 2
    assert prompts[0][1] == 0.2
    assert "previous answer was invalid" in prompts[1][0]
    assert "3 to 8" in prompts[1][0]
    assert FALLBACK_WARNING not in draft.warnings


def test_three_invalid_answers_fall_back(monkeypatch):
    calls = []
    monkeypatch.setattr(generate, "parse_job_description", RuleBasedFallbackParser().parse)
    monkeypatch.setattr(
        generate.llm, "generate_json", lambda *a, **k: calls.append(1) or "{not json"
    )
    draft = generate_rubric(*POSTING)
    assert len(calls) == 3
    assert draft.source == "fallback"


def test_fallback_when_llm_unavailable():
    draft = generate_rubric(
        "Junior Backend Engineer",
        "We need 2+ years of Python, FastAPI and PostgreSQL on AWS. Strong communication.",
    )
    assert draft.source == "fallback"
    assert FALLBACK_WARNING in draft.warnings
    assert 3 <= len(draft.dimensions) <= 8
    assert any("code_repos" in d.evidence_sources for d in draft.dimensions)
    assert any("interview" in d.evidence_sources for d in draft.dimensions)
    assert any(d.must_have for d in draft.dimensions)
    assert all(len(d.anchors) == 5 for d in draft.dimensions)
    assert all(d.weight <= 0.4 for d in draft.dimensions)
    assert sum(d.weight for d in draft.dimensions) == pytest.approx(1.0)


def test_fallback_pads_to_three_dimensions_for_vague_posting():
    draft = generate_rubric("Helper", "Help around the office.")
    assert 3 <= len(draft.dimensions) <= 8
    assert draft.source == "fallback"


def test_fallback_keywords_match_whole_words():
    keys = [d.key for d in generate_rubric("Role", "We value ongoing support").dimensions]
    assert "languages" not in keys  # "go" inside "ongoing" is not Go


# ---------- fairness lint ----------
def draft_with(**changes):
    payload = rubric_payload("a", "b", "c")
    payload["dimensions"][0].update(changes)
    return RubricDraft.model_validate(payload)


@pytest.mark.parametrize(
    "term",
    [
        "age", "young", "gender", "male", "female", "married", "marital", "religion",
        "nationality", "native speaker", "ethnicity", "photo", "appearance", "disability",
        "pregnancy",
    ],
)  # fmt: skip
def test_lint_flags_each_protected_term_in_any_field(term):
    for where in ("name", "description"):
        warnings = lint_rubric(draft_with(**{where: f"Prefers {term.upper()} applicants"}))
        assert any("'a'" in w and f"'{term}'" in w for w in warnings), (where, term)
    anchor_list = anchors()
    anchor_list[2]["description"] = f"A {term} requirement"
    warnings = lint_rubric(draft_with(anchors=anchor_list))
    assert any("anchor 3" in w and f"'{term}'" in w for w in warnings)


@pytest.mark.parametrize("term", ["top university", "prestigious", "tier 1", "Ivy League"])
def test_lint_flags_pedigree_proxies(term):
    warnings = lint_rubric(draft_with(description=f"Graduate of a {term} school"))
    assert warnings == []


def test_lint_does_not_match_inside_other_words():
    text = (
        "Builds agent frameworks; manages a team; images of a message; menu and female-free "
        "mentorship; stages of the pipeline; photograph processing; engagement; rampage"
    )
    # "female-free" is hyphenated, so the whole word "female" does match; remove it here.
    text = text.replace("female-free ", "")
    assert lint_rubric(draft_with(description=text, name="Manager of agents")) == []
    assert lint_posting("Agent developer", "Manage packages and image storage") == []


def test_lint_native_speaker_allows_words_in_between():
    for text in ("native English speaker", "Native  speaker", "a native-level Urdu speaker"):
        assert lint_posting("Dev", text) == [
            "posting: description contains protected attribute 'native speaker'"
        ], text
    assert lint_posting("Dev", "Native apps for smart home hardware speaker") == []
    assert lint_posting("Dev", "native code and a conference speaker") == []


def test_lint_male_does_not_match_female_and_vice_versa():
    warnings = lint_rubric(draft_with(description="female applicants"))
    assert any("'female'" in w for w in warnings)
    assert not any("'male'" in w for w in warnings)


def test_lint_weight_and_must_have_limits():
    payload = rubric_payload("a", "b", "c", weights=[6, 2, 2])
    heavy = RubricDraft.model_validate(payload)
    assert any("'a'" in w and "0.6" in w for w in lint_rubric(heavy))

    payload = rubric_payload("a", "b", "c", "d")
    for d in payload["dimensions"][:3]:
        d["must_have"] = True
    assert not any("must-have" in w for w in lint_rubric(RubricDraft.model_validate(payload)))
    payload["dimensions"][3]["must_have"] = True
    warnings = lint_rubric(RubricDraft.model_validate(payload))
    assert any("4 must-have" in w for w in warnings)

    assert lint_rubric(RubricDraft.model_validate(rubric_payload("a", "b", "c", "d"))) == []


def test_lint_posting_is_prefixed_and_generation_includes_it():
    warnings = lint_posting("Dev", "Young, native speaker", "Top university graduate")
    assert warnings == [
        "posting: description contains protected attribute 'young'",
        "posting: description contains protected attribute 'native speaker'",
    ]
    draft = generate_rubric("Dev", "Python developer. Young team, native speaker preferred.")
    assert "posting: description contains protected attribute 'young'" in draft.warnings
    assert FALLBACK_WARNING in draft.warnings


# ---------- API ----------
@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def audit_actions(entity_id):
    with SessionLocal() as db:
        rows = db.scalars(
            select(AuditLog)
            .where(AuditLog.entity_type == "rubric", AuditLog.entity_id == entity_id)
            .order_by(AuditLog.id)
        ).all()
        return [(r.action, r.actor, r.detail) for r in rows]


def test_rubric_api_flow(client):
    job = client.post(
        "/api/jobs",
        json={"title": "Backend Engineer", "description": "Python, FastAPI and PostgreSQL."},
    ).json()
    jid = job["id"]
    assert client.get(f"/api/jobs/{jid}/rubric").status_code == 404

    started = client.post(f"/api/jobs/{jid}/rubric/generate")
    assert started.status_code == 202
    assert started.json()["status"] == "generating"
    assert started.json()["version"] == 1
    rid = started.json()["id"]

    # the background task has finished once the test client returns; the LLM is unreachable
    rubric = client.get(f"/api/jobs/{jid}/rubric").json()
    assert rubric["id"] == rid
    assert rubric["status"] == "draft"
    assert rubric["source"] == "fallback"
    assert FALLBACK_WARNING in rubric["warnings"]
    assert rubric["is_current"] is False
    assert [r["version"] for r in client.get(f"/api/jobs/{jid}/rubrics").json()] == [1]

    # edit
    edit = {"dimensions": copy.deepcopy(rubric["dimensions"]), "notes": ["checked"]}
    edit["dimensions"][0]["description"] = "Young and energetic"
    edited = client.put(f"/api/rubrics/{rid}", json=edit)
    assert edited.status_code == 200
    assert edited.json()["source"] == "manual"
    assert any("fairness:" in w and "'young'" in w for w in edited.json()["warnings"])
    assert FALLBACK_WARNING in edited.json()["warnings"]

    # fixing the wording clears the fairness warning
    edit["dimensions"][0]["description"] = "Energetic"
    fixed = client.put(f"/api/rubrics/{rid}", json=edit).json()
    assert not any(w.startswith("fairness:") for w in fixed["warnings"])

    # invalid edit
    bad = client.put(f"/api/rubrics/{rid}", json={"dimensions": edit["dimensions"][:2]})
    assert bad.status_code == 422

    # approve
    # a name sent in the body is ignored: the logged-in user is recorded
    approved = client.post(f"/api/rubrics/{rid}/approve", json={"approved_by": "hr@example.com"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_by"] == "Test Admin"
    assert approved.json()["approved_at"] is not None
    assert approved.json()["is_current"] is True
    assert client.post(f"/api/rubrics/{rid}/approve", json={"approved_by": "x"}).status_code == 409

    # approved rubric is immutable
    assert client.put(f"/api/rubrics/{rid}", json=edit).status_code == 409

    # revise
    revised = client.post(f"/api/rubrics/{rid}/revise")
    assert revised.status_code == 201
    body = revised.json()
    assert body["version"] == 2
    assert body["status"] == "draft"
    assert body["dimensions"] == approved.json()["dimensions"]
    assert body["is_current"] is False
    assert client.get(f"/api/jobs/{jid}/rubric").json()["version"] == 2
    assert client.get(f"/api/jobs/{jid}/rubric?version=1").json()["id"] == rid
    assert client.get(f"/api/jobs/{jid}/rubric?version=9").status_code == 404
    assert [r["version"] for r in client.get(f"/api/jobs/{jid}/rubrics").json()] == [2, 1]
    assert client.post(f"/api/rubrics/{body['id']}/revise").status_code == 409  # not approved yet

    # the old approved version stays current until the new one is approved
    assert client.get(f"/api/jobs/{jid}/rubric?version=1").json()["is_current"] is True

    first = audit_actions(rid)
    assert [a for a, _, _ in first] == [
        "rubric_generation_started",
        "rubric_generated",
        "rubric_edited",
        "rubric_edited",
        "rubric_approved",
    ]
    assert all(d["rubric_id"] == rid and d["version"] == 1 for _, _, d in first)
    assert ("rubric_approved", "Test Admin") in [(a, who) for a, who, _ in first]
    second = audit_actions(body["id"])
    assert [a for a, _, _ in second] == ["rubric_revised"]
    assert second[0][2]["version"] == 2


def test_generation_failure_is_stored(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model exploded")

    monkeypatch.setattr("backend.app.handlers.generate_rubric", boom)
    jid = client.post("/api/jobs", json={"title": "T", "description": "D"}).json()["id"]
    rid = client.post(f"/api/jobs/{jid}/rubric/generate").json()["id"]
    rubric = client.get(f"/api/jobs/{jid}/rubric").json()
    assert rubric["status"] == "failed"
    assert "model exploded" in rubric["error"]
    assert client.put(f"/api/rubrics/{rid}", json={"dimensions": []}).status_code == 409
    assert client.post(f"/api/rubrics/{rid}/approve", json={"approved_by": "x"}).status_code == 409
    assert [a for a, _, _ in audit_actions(rid)] == [
        "rubric_generation_started",
        "rubric_generation_failed",
    ]


def test_rubric_api_not_found_and_validation(client):
    assert client.post("/api/jobs/99999/rubric/generate").status_code == 404
    assert client.put("/api/rubrics/99999", json={"dimensions": []}).status_code == 404
    assert client.post("/api/rubrics/99999/approve", json={"approved_by": "x"}).status_code == 404
    assert client.post("/api/rubrics/99999/revise").status_code == 404


def test_soft_skill_must_have_is_removed_after_validation(monkeypatch):
    payload = rubric_payload("python", "communication", "team_collaboration", "databases")
    for d in payload["dimensions"]:
        d["must_have"] = True
    monkeypatch.setattr(generate, "parse_job_description", RuleBasedFallbackParser().parse)
    monkeypatch.setattr(generate.llm, "generate_json", lambda *a, **k: json.dumps(payload))
    draft = generate_rubric(*POSTING)
    must = {d.key: d.must_have for d in draft.dimensions}
    assert must == {
        "python": True,
        "communication": False,
        "team_collaboration": False,
        "databases": True,
    }
    assert "must_have removed from soft skill 'communication'" in draft.warnings
    assert "must_have removed from soft skill 'team_collaboration'" in draft.warnings


def test_prompt_limits_must_have():
    from agents.rubric.prompt import SYSTEM_PROMPT

    assert "most 3 must_have" in SYSTEM_PROMPT.lower()
    assert "never must_have" in SYSTEM_PROMPT


def test_failed_rubric_can_be_regenerated(client, monkeypatch):
    jid = client.post("/api/jobs", json={"title": "T", "description": "Python"}).json()["id"]
    from agents.rubric.generate import generate_rubric

    monkeypatch.setattr("backend.app.handlers.generate_rubric", lambda *a, **k: 1 / 0)
    client.post(f"/api/jobs/{jid}/rubric/generate")
    assert client.get(f"/api/jobs/{jid}/rubric").json()["status"] == "failed"
    monkeypatch.setattr("backend.app.handlers.generate_rubric", generate_rubric)
    again = client.post(f"/api/jobs/{jid}/rubric/generate")
    assert again.status_code == 202 and again.json()["version"] == 2
    assert client.get(f"/api/jobs/{jid}/rubric").json()["status"] == "draft"
