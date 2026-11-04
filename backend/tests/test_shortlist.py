"""Stage transitions, the reason rule, undo, bulk decisions and their audit entries."""

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Application, ApplicationStage, AuditLog, ShortlistDecision

from .helpers import new_open_job, seed_assessed

WHO = {}
REASON = "Strong portfolio outside the rubric"


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def job(client):
    """A job with one suggested candidate (strong), one possible and one unlikely."""
    job_id = new_open_job(client, shortlist_target=1)
    ids = {
        "strong": seed_assessed(job_id, "Ada Strong", [5, 5, 5, 5]),
        "possible": seed_assessed(job_id, "Bo Possible", [3, 3, 3, 3]),
        "unlikely": seed_assessed(job_id, "Cy Unlikely", [1, 1, 1, 1]),
    }
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    return job_id, ids


def stage(app_id):
    with SessionLocal() as db:
        return db.get(Application, app_id).stage.value


def post(client, app_id, verb, **body):
    return client.post(f"/api/applications/{app_id}/{verb}", json={**WHO, **body})


def audit(action, entity_id):
    with SessionLocal() as db:
        return (
            db.query(AuditLog)
            .filter(AuditLog.action == action, AuditLog.entity_id == entity_id)
            .order_by(AuditLog.id)
            .all()
        )


# ---------- transitions ----------
def test_suggested_candidate_can_be_shortlisted_without_a_reason(client, job):
    _, ids = job
    response = post(client, ids["strong"], "shortlist")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "shortlisted" and response.json()["suggested"] is True
    assert stage(ids["strong"]) == "shortlisted"


def test_rejecting_a_non_suggested_candidate_needs_no_reason(client, job):
    _, ids = job
    assert post(client, ids["unlikely"], "reject").status_code == 200
    assert stage(ids["unlikely"]) == "rejected"


@pytest.mark.parametrize(
    "first,second",
    [
        ("shortlist", "shortlist"),
        ("shortlist", "reject"),
        ("reject", "shortlist"),
        ("reject", "reject"),
        ("reject", "undo"),
    ],
)
def test_invalid_transitions_are_409_and_change_nothing(client, job, first, second):
    _, ids = job
    app_id = ids["strong"]
    assert post(client, app_id, first, reason=REASON).status_code == 200
    before = stage(app_id)
    assert post(client, app_id, second, reason=REASON).status_code == 409
    assert stage(app_id) == before


def test_undo_requires_a_shortlisted_application(client, job):
    _, ids = job
    assert post(client, ids["strong"], "undo").status_code == 409


def test_undo_returns_to_screened_and_can_shortlist_again(client, job):
    _, ids = job
    app_id = ids["strong"]
    post(client, app_id, "shortlist")
    undone = post(client, app_id, "undo")
    assert undone.status_code == 200 and undone.json()["stage"] == "screened"
    assert len(audit("shortlist_undone", app_id)) == 1
    assert post(client, app_id, "shortlist").status_code == 200


def test_unassessed_application_cannot_be_shortlisted(client, job):
    _, ids = job
    with SessionLocal() as db:
        db.get(Application, ids["strong"]).stage = ApplicationStage.applied
        db.commit()
    assert post(client, ids["strong"], "shortlist").status_code == 409


def test_unknown_application_is_404(client):
    assert post(client, 99999, "shortlist").status_code == 404


# ---------- the reason rule ----------
def test_shortlisting_a_non_suggested_candidate_needs_a_reason(client, job):
    _, ids = job
    app_id = ids["possible"]  # target is 1, and the strong candidate already fills it
    assert post(client, app_id, "shortlist").status_code == 422
    assert post(client, app_id, "shortlist", reason="too short").status_code == 422
    assert post(client, app_id, "shortlist", reason="          ").status_code == 422
    assert stage(app_id) == "screened"
    ok = post(client, app_id, "shortlist", reason=REASON)
    assert ok.status_code == 200 and ok.json()["suggested"] is False


def test_rejecting_a_suggested_candidate_needs_a_reason(client, job):
    _, ids = job
    assert post(client, ids["strong"], "reject").status_code == 422
    assert stage(ids["strong"]) == "screened"
    assert post(client, ids["strong"], "reject", reason=REASON).status_code == 200


def test_the_decider_is_the_logged_in_user_whatever_the_body_says(client, job):
    _, ids = job
    for body in ({}, {"decided_by": ""}, {"decided_by": "Somebody Else"}):
        response = client.post(f"/api/applications/{ids['strong']}/shortlist", json=body)
        assert response.status_code == 200
        client.post(f"/api/applications/{ids['strong']}/undo", json=body)
    with SessionLocal() as db:
        deciders = {
            r.decided_by
            for r in db.query(ShortlistDecision).filter_by(application_id=ids["strong"])
        }
    assert deciders == {"Test Admin"}


# ---------- records and audit ----------
def test_decision_is_stored_with_the_snapshot_and_audited(client, job):
    job_id, ids = job
    snapshot_id = client.get(f"/api/jobs/{job_id}/ranking").json()["snapshot_id"]
    post(client, ids["possible"], "shortlist", reason=f"  {REASON}  ")
    with SessionLocal() as db:
        (row,) = db.query(ShortlistDecision).filter_by(application_id=ids["possible"]).all()
        assert (row.decision, row.decided_by, row.reason) == ("shortlist", "Test Admin", REASON)
        assert row.snapshot_id == snapshot_id and row.suggested is False and row.job_id == job_id
    (entry,) = audit("candidate_shortlisted", ids["possible"])
    assert (entry.actor, entry.actor_email) == ("Test Admin", "test.admin@example.com")
    assert entry.detail["snapshot_id"] == snapshot_id and entry.detail["reason"] == REASON


def test_reject_and_undo_are_audited_with_the_snapshot_id(client, job):
    job_id, ids = job
    snapshot_id = client.get(f"/api/jobs/{job_id}/ranking").json()["snapshot_id"]
    post(client, ids["unlikely"], "reject")
    post(client, ids["strong"], "shortlist")
    post(client, ids["strong"], "undo")
    assert audit("candidate_rejected", ids["unlikely"])[0].detail["snapshot_id"] == snapshot_id
    assert audit("shortlist_undone", ids["strong"])[0].detail["snapshot_id"] == snapshot_id
    with SessionLocal() as db:
        rows = (
            db.query(ShortlistDecision)
            .filter_by(application_id=ids["strong"])
            .order_by(ShortlistDecision.id)
            .all()
        )
    assert [r.decision for r in rows] == ["shortlist", "undo"]


def test_decision_without_any_ranking_counts_as_not_suggested(client):
    job_id = new_open_job(client)
    app_id = seed_assessed(job_id, "Ada Strong", [5, 5, 5, 5])
    assert post(client, app_id, "shortlist").status_code == 422
    assert post(client, app_id, "shortlist", reason=REASON).status_code == 200


def test_ranking_endpoint_shows_the_new_stage(client, job):
    job_id, ids = job
    post(client, ids["strong"], "shortlist")
    stages = {
        c["application_id"]: c["stage"]
        for c in client.get(f"/api/jobs/{job_id}/ranking").json()["candidates"]
    }
    assert stages[ids["strong"]] == "shortlisted" and stages[ids["possible"]] == "screened"


# ---------- bulk ----------
def bulk(client, job_id, ids, decision, **body):
    return client.post(
        f"/api/jobs/{job_id}/shortlist/bulk",
        json={"application_ids": ids, "decision": decision, **WHO, **body},
    )


def test_bulk_shortlist_of_suggested_candidates(client, job):
    job_id, ids = job
    response = bulk(client, job_id, [ids["strong"]], "shortlist")
    assert response.status_code == 200
    assert response.json()["decided"][0]["stage"] == "shortlisted"


def test_bulk_is_all_or_nothing_on_a_reason_problem(client, job):
    job_id, ids = job
    response = bulk(client, job_id, [ids["strong"], ids["possible"]], "shortlist")
    assert response.status_code == 422
    assert stage(ids["strong"]) == "screened" and stage(ids["possible"]) == "screened"
    with SessionLocal() as db:
        assert db.query(ShortlistDecision).filter_by(job_id=job_id).count() == 0
    assert audit("candidate_shortlisted", ids["strong"]) == []


def test_bulk_with_one_reason_covers_every_disagreeing_candidate(client, job):
    job_id, ids = job
    both = [ids["strong"], ids["possible"]]
    assert bulk(client, job_id, both, "shortlist", reason=REASON).status_code == 200
    assert stage(ids["possible"]) == "shortlisted" == stage(ids["strong"])


def test_bulk_is_all_or_nothing_on_a_bad_transition(client, job):
    job_id, ids = job
    post(client, ids["unlikely"], "reject")
    response = bulk(client, job_id, [ids["possible"], ids["unlikely"]], "reject")
    assert response.status_code == 409
    assert stage(ids["possible"]) == "screened"


def test_bulk_rejects_applications_of_another_job(client, job):
    job_id, ids = job
    other = new_open_job(client)
    foreign = seed_assessed(other, "Di Other", [4, 4, 4, 4])
    response = bulk(client, job_id, [ids["unlikely"], foreign], "reject")
    assert response.status_code == 404
    assert stage(ids["unlikely"]) == "screened" and stage(foreign) == "screened"


def test_bulk_validates_the_request(client, job):
    job_id, ids = job
    assert bulk(client, job_id, [], "shortlist").status_code == 422
    assert bulk(client, job_id, [ids["strong"]], "promote").status_code == 422
    assert bulk(client, 99999, [ids["strong"]], "shortlist").status_code == 404


def test_bulk_ignores_duplicate_ids(client, job):
    job_id, ids = job
    response = bulk(client, job_id, [ids["strong"], ids["strong"]], "shortlist")
    assert response.status_code == 200 and len(response.json()["decided"]) == 1


# ---------- undo a rejection ----------
def test_undo_reject_needs_a_reason_of_at_least_ten_characters(client, job):
    _, ids = job
    app_id = ids["unlikely"]
    post(client, app_id, "reject")
    assert post(client, app_id, "undo-reject").status_code == 422
    assert post(client, app_id, "undo-reject", reason="too short").status_code == 422
    assert post(client, app_id, "undo-reject", reason="   ").status_code == 422
    assert stage(app_id) == "rejected"


def test_undo_reject_returns_to_screened_and_is_audited(client, job):
    job_id, ids = job
    app_id = ids["unlikely"]
    post(client, app_id, "reject")
    undone = post(client, app_id, "undo-reject", reason=REASON)
    assert undone.status_code == 200, undone.text
    assert undone.json()["stage"] == "screened" and undone.json()["decision"] == "undo_reject"
    assert stage(app_id) == "screened"
    entry = audit("rejection_undone", app_id)[0]
    assert entry.detail["reason"] == REASON
    assert entry.detail["from_stage"] == "rejected" and entry.detail["to_stage"] == "screened"
    with SessionLocal() as db:
        rows = (
            db.query(ShortlistDecision)
            .filter_by(application_id=app_id)
            .order_by(ShortlistDecision.id)
            .all()
        )
    assert [r.decision for r in rows] == ["reject", "undo_reject"]
    assert post(client, app_id, "shortlist", reason=REASON).status_code == 200


def test_undo_reject_only_applies_to_rejected_applications(client, job):
    _, ids = job
    assert post(client, ids["strong"], "undo-reject", reason=REASON).status_code == 409


def test_undone_rejection_shows_the_candidate_as_under_review():
    from backend.app.routers.public import STAGE_LABELS

    assert STAGE_LABELS[ApplicationStage.screened] == "Under review"


def test_bulk_undo_reject_is_all_or_nothing(client, job):
    job_id, ids = job
    post(client, ids["unlikely"], "reject")
    body = {"application_ids": [ids["unlikely"], ids["possible"]], "decision": "undo_reject", **WHO}
    assert client.post(f"/api/jobs/{job_id}/shortlist/bulk", json=body).status_code == 409
    body["application_ids"] = [ids["unlikely"]]
    assert client.post(f"/api/jobs/{job_id}/shortlist/bulk", json=body).status_code == 422
    body["reason"] = REASON
    assert client.post(f"/api/jobs/{job_id}/shortlist/bulk", json=body).status_code == 200
    assert stage(ids["unlikely"]) == "screened"
