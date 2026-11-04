import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import assessment_service
from backend.app.db import SessionLocal
from backend.app.handlers import recover
from backend.app.main import app
from backend.app.models import (
    Application,
    Assessment,
    AssessmentStatus,
    AuditLog,
    DimensionScore,
    EvidenceRecord,
    Profile,
    Rubric,
    RubricStatus,
)

from .helpers import interrupt_job, new_open_job
from .test_parsing import apply, make_pdf

PARSED_PROFILE = {
    "name": "Jane Doe",
    "email": "jane.doe@example.com",
    "experience": [
        {
            "title": "Developer",
            "organization": "Acme",
            "start": "2021",
            "end": "2024",
            "description": "Jane Doe built Python services with SQL databases.",
        }
    ],
    "skills": ["Python", "SQL"],
}


def fake_model(profile=None, seen=None):
    """Answers the parser with a profile and the section agents with level 4 on the first claim."""

    def generate(prompt, system=None, **kwargs):
        if seen is not None:
            seen.append(prompt)
        if "Rubric dimensions" not in prompt:
            return json.dumps(profile or PARSED_PROFILE)
        keys = re.findall(r'"dimension_key": "(\w+)"', prompt)
        first = re.search(r'"id": "([^"]+)"', prompt).group(1)
        return json.dumps(
            {
                "dimensions": [
                    {
                        "dimension_key": key,
                        "level": 4,
                        "cited_claims": [first],
                        "rationale": "Clear evidence.",
                    }
                    for key in keys
                ]
            }
        )

    return generate


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.app.routers.applications.settings.upload_dir", str(tmp_path / "uploads")
    )
    with TestClient(app) as client:
        client.pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
        yield client


@pytest.fixture
def live(client, monkeypatch, real_background_tasks, real_assessment):
    """The real parse and assessment run in the background, with the model mocked."""
    seen = []
    monkeypatch.setattr("backend.app.llm.generate_json", fake_model(seen=seen))
    client.prompts = seen
    return client


def actions(application_id):
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter_by(entity_id=application_id).order_by(AuditLog.id).all()
        return [r.action for r in rows]


def apply_new(client, job_id=None, email="jane@example.com"):
    job_id = job_id or new_open_job(client)
    response = apply(client, job_id, client.pdf, email=email)
    assert response.status_code == 202, response.text
    return job_id, response.json()["id"]


# ---------- the whole flow ----------
def test_parse_done_starts_an_assessment_and_get_shows_scores(live):
    job_id, app_id = apply_new(live)
    body = live.get(f"/api/applications/{app_id}/assessment").json()
    assert body["status"] == "done" and body["error"] is None
    assert body["rubric_version"] == 1 and body["model"]
    assert body["started_at"] and body["finished_at"]
    assert body["overall_fit"] == 4.0 and 0 < body["coverage"] <= 1

    assert body["dimensions"], "one entry per rubric dimension"
    for dim in body["dimensions"]:
        assert dim["level"] in (4, None)
        if dim["level"]:
            assert dim["evidence"] and dim["rationales"] and dim["source"] == "llm"
            assert dim["confidence"] is not None
    claim_ids = {e["claim_id"] for e in body["evidence"]}
    assert {"exp-0", "skill-python"} <= claim_ids
    skill = next(e for e in body["evidence"] if e["claim_id"] == "skill-python")
    assert skill["verdict"] == "supported" and skill["verified_by"] == ["cv_internal"]
    assert skill["section"] == "skills" and skill["source"] == "cv" and skill["reason"]

    assert actions(app_id).count("assessment_started") == 1
    assert actions(app_id).count("assessment_completed") == 1
    assert live.get(f"/api/applications/{app_id}").json()["stage"] == "screened"


def test_model_input_never_contains_the_candidate_name(live):
    apply_new(live)
    section_prompts = [p for p in live.prompts if "Rubric dimensions" in p]
    assert section_prompts
    assert all("Jane" not in p and "Doe" not in p for p in section_prompts)
    assert any("the candidate built Python" in p for p in section_prompts)


def test_assessment_falls_back_when_the_model_is_unreachable(live, monkeypatch):
    def parse_only(prompt, system=None, **kwargs):
        if "Rubric dimensions" in prompt:
            raise httpx.ConnectError("down")
        return json.dumps(PARSED_PROFILE)

    monkeypatch.setattr("backend.app.llm.generate_json", parse_only)
    _, app_id = apply_new(live)
    body = live.get(f"/api/applications/{app_id}/assessment").json()
    assert body["status"] == "done"
    sources = {d["source"] for d in body["dimensions"] if d["level"]}
    assert sources <= {"fallback"}
    assert any("fallback" in n for n in body["notes"])
    for dim in body["dimensions"]:
        assert dim["confidence"] is None or dim["confidence"] <= 0.4


def test_application_list_shows_assessment_columns(live):
    job_id, app_id = apply_new(live)
    row = live.get(f"/api/jobs/{job_id}/applications").json()[0]
    assert row["assessment_status"] == "done"
    assert row["overall_fit"] == 4.0 and row["coverage"] > 0
    assert row["flag_count"] >= 0


def test_status_page_shows_under_review_once_assessed(live):
    job_id, app_id = apply_new(live)
    assert live.get(f"/api/applications/{app_id}").json()["stage"] == "screened"


def test_no_assessment_is_started_without_an_approved_rubric(live):
    job_id, app_id = apply_new(live)
    with SessionLocal() as db:
        db.query(Assessment).delete()
        db.query(Rubric).update({Rubric.status: RubricStatus.draft})
        db.commit()
    other = apply(live, job_id, live.pdf, email="other@example.com")
    assert live.get(f"/api/applications/{other.json()['id']}/assessment").json()["status"] == "none"


# ---------- POST /assess ----------
def test_assess_requires_a_parsed_profile(client):
    job_id, app_id = apply_new(client)  # parse is stubbed, so the profile stays pending
    response = client.post(f"/api/applications/{app_id}/assess")
    assert response.status_code == 409 and "parsed" in response.json()["detail"]
    assert client.post("/api/applications/99999/assess").status_code == 404


def mark_parsed(app_id):
    with SessionLocal() as db:
        profile = db.query(Profile).filter_by(application_id=app_id).one()
        profile.data = {**PARSED_PROFILE, "parse_status": "parsed", "parse_error": None}
        db.commit()


def test_assess_requires_an_approved_rubric(client):
    job_id, app_id = apply_new(client)
    mark_parsed(app_id)
    with SessionLocal() as db:
        db.query(Rubric).update({Rubric.status: RubricStatus.draft})
        db.commit()
    response = client.post(f"/api/applications/{app_id}/assess")
    assert response.status_code == 409 and "rubric" in response.json()["detail"]


def test_assess_is_refused_while_one_is_in_progress(client):
    _, app_id = apply_new(client)
    mark_parsed(app_id)
    first = client.post(f"/api/applications/{app_id}/assess")
    assert first.status_code == 202 and first.json()["status"] == "pending"
    assert client.post(f"/api/applications/{app_id}/assess").status_code == 409


def test_reassessment_replaces_the_result_and_keeps_an_audit_trail(live, monkeypatch):
    _, app_id = apply_new(live)
    first = live.get(f"/api/applications/{app_id}/assessment").json()
    assert first["overall_fit"] == 4.0

    answer = fake_model()

    def level_two(prompt, system=None, **kwargs):
        return answer(prompt, system).replace('"level": 4', '"level": 2')

    monkeypatch.setattr("backend.app.llm.generate_json", level_two)
    assert live.post(f"/api/applications/{app_id}/assess").status_code == 202
    second = live.get(f"/api/applications/{app_id}/assessment").json()
    assert second["status"] == "done" and second["overall_fit"] == 2.0

    with SessionLocal() as db:
        assert db.query(Assessment).filter_by(application_id=app_id).count() == 1
        claims = [e.claim_id for e in db.query(EvidenceRecord).filter_by(application_id=app_id)]
        assert len(claims) == len(set(claims))
        assert db.query(DimensionScore).filter_by(application_id=app_id).count() == len(
            second["dimensions"]
        )
    log = actions(app_id)
    assert log.count("assessment_started") == 2 and log.count("assessment_completed") == 2


def test_a_failing_assessment_is_stored_as_failed(live, monkeypatch):
    _, app_id = apply_new(live)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    working = assessment_service.assess_profile
    monkeypatch.setattr(assessment_service, "assess_profile", boom)
    assert live.post(f"/api/applications/{app_id}/assess").status_code == 202
    body = live.get(f"/api/applications/{app_id}/assessment").json()
    assert body["status"] == "failed" and "boom" in body["error"]
    assert "assessment_failed" in actions(app_id)
    # the previous result is kept, and the failed run can simply be retried
    assert body["dimensions"]
    monkeypatch.setattr(assessment_service, "assess_profile", working)
    assert live.post(f"/api/applications/{app_id}/assess").status_code == 202


def test_get_assessment_before_one_exists(client):
    _, app_id = apply_new(client)
    body = client.get(f"/api/applications/{app_id}/assessment").json()
    assert body["status"] == "none" and body["dimensions"] == []
    assert client.get("/api/applications/99999/assessment").status_code == 404


# ---------- recovery ----------
def test_startup_recovery_fails_stale_assessments(client):
    _, app_id = apply_new(client)
    mark_parsed(app_id)
    client.post(f"/api/applications/{app_id}/assess")  # stays queued: the worker is not running
    with SessionLocal() as db:
        db.get(Application, app_id).assessment.status = AssessmentStatus.running
        db.commit()
    interrupt_job("assess", app_id)  # a server stop while it ran, on its last attempt

    recover()
    body = client.get(f"/api/applications/{app_id}/assessment").json()
    assert body["status"] == "failed" and body["error"] == "Interrupted by server restart"
    assert "assessment_failed" in actions(app_id)
    recover()
    assert actions(app_id).count("assessment_failed") == 1


# ---------- identity ----------
def test_showing_identity_is_audited_and_the_assessment_is_blind(client):
    _, app_id = apply_new(client)
    assert "Jane" not in json.dumps(client.get(f"/api/applications/{app_id}/assessment").json())
    revealed = client.post(f"/api/applications/{app_id}/identity").json()
    assert revealed["name"] == "Jane Doe" and revealed["email"] == "jane@example.com"
    assert "identity_revealed" in actions(app_id)
    assert client.post("/api/applications/99999/identity").status_code == 404


# ---------- modes and coverage-adjusted fit ----------
def checklist_model(prompt, system=None, **kwargs):
    if "Statements to check" not in prompt:
        return fake_model()(prompt, system, **kwargs)
    keys = re.search(r"dimension keys exactly \(([^)]*)\)", prompt).group(1).split(", ")
    first = re.search(r'"id": "([^"]+)"', prompt).group(1)
    levels = {str(n): {"met": n <= 3, "cited": [first] if n <= 3 else []} for n in (2, 3, 4, 5)}
    return json.dumps({key: levels for key in keys})


def test_assessment_stores_its_mode_and_fit_adjusted(live):
    job_id, app_id = apply_new(live)
    body = live.get(f"/api/applications/{app_id}/assessment").json()
    assert body["mode"] == "holistic"
    # every scored dimension is level 4; the unscored ones count as 0
    assert body["fit_adjusted"] == pytest.approx(body["coverage"] * 80, abs=0.1)
    row = live.get(f"/api/jobs/{job_id}/applications").json()[0]
    assert row["fit_adjusted"] == body["fit_adjusted"]


def test_the_configured_mode_is_used_and_recorded(live, monkeypatch):
    monkeypatch.setattr(assessment_service.settings, "assessment_mode", "checklist")
    monkeypatch.setattr("backend.app.llm.generate_json", checklist_model)
    job_id, app_id = apply_new(live)
    body = live.get(f"/api/applications/{app_id}/assessment").json()
    assert body["status"] == "done" and body["mode"] == "checklist"
    assert {d["level"] for d in body["dimensions"]} <= {None, 1, 3}
    assert 3 in {d["level"] for d in body["dimensions"]}
    assert body["fit_adjusted"] > 0
    completed = [a for a in actions(app_id) if a == "assessment_completed"]
    assert completed


def test_hybrid_mode_runs_through_the_api(live, monkeypatch):
    monkeypatch.setattr(assessment_service.settings, "assessment_mode", "hybrid")
    monkeypatch.setattr("backend.app.llm.generate_json", checklist_model)
    _, app_id = apply_new(live)
    body = live.get(f"/api/applications/{app_id}/assessment").json()
    assert body["status"] == "done" and body["mode"] == "hybrid"


def test_unassessed_application_has_no_fit_adjusted(client):
    job_id, app_id = apply_new(client)
    row = client.get(f"/api/jobs/{job_id}/applications").json()[0]
    assert row["fit_adjusted"] is None
    assert client.get(f"/api/applications/{app_id}/assessment").json()["mode"] is None
