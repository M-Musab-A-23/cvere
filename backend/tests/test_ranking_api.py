"""Ranking snapshots, the ranking endpoints and the audit trail."""

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Assessment, AssessmentStatus, AuditLog, Profile, RankingSnapshot

from .helpers import new_open_job, run_queue, seed_assessed


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def audit(action, entity_id=None):
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter(AuditLog.action == action).order_by(AuditLog.id).all()
        return [r for r in rows if entity_id is None or r.entity_id == entity_id]


def test_ranking_is_404_before_any_ranking_exists(client):
    job_id = new_open_job(client)
    assert client.get(f"/api/jobs/{job_id}/ranking").status_code == 404
    assert client.get("/api/jobs/99999/ranking").status_code == 404


def test_refresh_ranks_assessed_candidates_and_blinds_names(client):
    job_id = new_open_job(client)
    best = seed_assessed(job_id, "Ada Best", [5, 5, 5, 5])
    weak = seed_assessed(job_id, "Bo Weak", [1, 1, 1, 1])
    response = client.post(f"/api/jobs/{job_id}/ranking/refresh")
    assert response.status_code == 202

    body = client.get(f"/api/jobs/{job_id}/ranking").json()
    assert [c["application_id"] for c in body["candidates"]] == [best, weak]
    first = body["candidates"][0]
    assert first["tier"] == "strong_match" and first["suggested"] is True
    assert first["name"] is None and first["label"] == f"CV-{best:06d}"
    assert first["stage"] == "screened"
    assert body["suggested_ids"] == [best]
    assert body["shortlist_target"] == 5 and body["mode"] == "hybrid"
    assert "Ada Best" not in str(client.get(f"/api/jobs/{job_id}/ranking").json())


def test_reveal_shows_names_and_is_audited(client):
    job_id = new_open_job(client)
    app_id = seed_assessed(job_id, "Ada Best", [5, 5, 5, 5])
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    body = client.get(f"/api/jobs/{job_id}/ranking?reveal=true").json()
    assert body["candidates"][0]["name"] == "Ada Best"
    assert len(audit("identity_revealed", app_id)) == 1


def test_refresh_keeps_history_and_the_latest_is_current(client):
    job_id = new_open_job(client)
    seed_assessed(job_id, "Ada Best", [5, 5, 5, 5])
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    first = client.get(f"/api/jobs/{job_id}/ranking").json()["snapshot_id"]
    seed_assessed(job_id, "Cy Mid", [3, 3, 3, 3])
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    body = client.get(f"/api/jobs/{job_id}/ranking").json()
    assert body["snapshot_id"] > first and len(body["candidates"]) == 2
    with SessionLocal() as db:
        assert db.query(RankingSnapshot).filter_by(job_id=job_id).count() == 2


def test_refresh_is_audited_with_the_snapshot_id(client):
    job_id = new_open_job(client)
    seed_assessed(job_id, "Ada Best", [5, 5, 5, 5])
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    snapshot_id = client.get(f"/api/jobs/{job_id}/ranking").json()["snapshot_id"]
    (entry,) = audit("ranking_refreshed", job_id)
    assert entry.detail["snapshot_id"] == snapshot_id and entry.actor == "Test Admin"
    assert entry.actor_email == "test.admin@example.com" and entry.actor_user_id
    assert entry.detail["trigger"] == "on_demand"


def test_refresh_without_assessments_stores_nothing(client):
    job_id = new_open_job(client)
    assert client.post(f"/api/jobs/{job_id}/ranking/refresh").status_code == 202
    assert client.get(f"/api/jobs/{job_id}/ranking").status_code == 404
    assert client.post("/api/jobs/99999/ranking/refresh").status_code == 404


def test_other_jobs_candidates_are_not_ranked(client):
    job_a, job_b = new_open_job(client), new_open_job(client)
    seed_assessed(job_a, "Ada Best", [5, 5, 5, 5])
    seed_assessed(job_b, "Bo Other", [5, 5, 5, 5])
    client.post(f"/api/jobs/{job_a}/ranking/refresh")
    assert len(client.get(f"/api/jobs/{job_a}/ranking").json()["candidates"]) == 1


def test_shortlist_target_of_the_job_limits_possible_matches(client):
    job_id = new_open_job(client, shortlist_target=1)
    for i in range(3):
        seed_assessed(job_id, f"Person {i}", [3, 3, 3, 3 - i])
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    body = client.get(f"/api/jobs/{job_id}/ranking").json()
    assert len(body["suggested_ids"]) == 1 and body["shortlist_target"] == 1


def test_ranking_is_refreshed_when_an_assessment_completes(client, monkeypatch):

    job_id = new_open_job(client)
    app_id = seed_assessed(job_id, "Ada Best", [5, 5, 5, 5])
    with SessionLocal() as db:  # pending again, as a re-assessment would leave it
        db.query(Assessment).filter_by(application_id=app_id).update(
            {Assessment.status: AssessmentStatus.pending}
        )
        db.commit()
    assert client.get(f"/api/jobs/{job_id}/ranking").status_code == 404

    class Result:
        claims, corroboration, sections = [], {}, []
        aggregate = type(
            "A",
            (),
            {
                "outcomes": [],
                "overall_fit": 4.0,
                "coverage": 1.0,
                "fit_adjusted": 80.0,
                "flags": [],
            },
        )()

    with SessionLocal() as db:
        db.add(Profile(application_id=app_id, data={}, links=[]))
        db.commit()
    monkeypatch.setattr("backend.app.assessment_service.assess_profile", lambda *a, **k: Result)
    assert run_queue(("assess", app_id)) == 2  # the assessment, then the ranking it leads to

    body = client.get(f"/api/jobs/{job_id}/ranking").json()
    assert [c["application_id"] for c in body["candidates"]] == [app_id]
    assert body["trigger"] == "assessment_completed"
    (entry,) = audit("ranking_refreshed", job_id)
    assert entry.actor == "system"


def test_a_failed_assessment_does_not_refresh_the_ranking(client, monkeypatch):

    job_id = new_open_job(client)
    app_id = seed_assessed(job_id, "Ada Best", [5, 5, 5, 5])
    with SessionLocal() as db:
        db.add(Profile(application_id=app_id, data={}, links=[]))
        db.query(Assessment).filter_by(application_id=app_id).update(
            {Assessment.status: AssessmentStatus.pending}
        )
        db.commit()

    def boom(*args, **kwargs):
        raise RuntimeError("model fell over")

    monkeypatch.setattr("backend.app.assessment_service.assess_profile", boom)
    assert run_queue(("assess", app_id)) == 2  # tried twice, then failed for good
    assert client.get(f"/api/jobs/{job_id}/ranking").status_code == 404
    assert client.get(f"/api/applications/{app_id}/assessment").json()["status"] == "failed"


def test_assessments_without_a_stored_fit_are_ranked_from_their_levels(client):
    job_id = new_open_job(client)
    old = seed_assessed(job_id, "Old Format", [5, 5, 5, 5])
    seed_assessed(job_id, "Weak", [1, 1, 1, 1])
    with SessionLocal() as db:  # as left by a milestone before fit_adjusted and mode existed
        db.query(Assessment).filter_by(application_id=old).update(
            {Assessment.fit_adjusted: None, Assessment.coverage: None, Assessment.mode: None}
        )
        db.commit()
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    body = client.get(f"/api/jobs/{job_id}/ranking").json()
    first = body["candidates"][0]
    assert first["application_id"] == old and first["fit_adjusted"] == 100.0
    assert first["coverage"] == 1.0 and first["tier"] == "strong_match"
