"""Every recruiter action is recorded under the logged-in user, never under a name from the
request."""

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import AuditLog
from backend.tests.helpers import login_as, make_user, new_open_job, seed_assessed


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def sara(client):
    user = make_user("recruiter", name="Sara Khan")
    login_as(client, user)
    return user


def entries(action, entity_id=None):
    with SessionLocal() as db:
        query = db.query(AuditLog).filter_by(action=action)
        if entity_id is not None:
            query = query.filter_by(entity_id=entity_id)
        return query.order_by(AuditLog.id).all()


def assert_by(entry, user):
    assert entry.actor == user["name"]
    assert entry.actor_email == user["email"]
    assert entry.actor_user_id == user["id"]


def test_job_actions_are_recorded_under_the_user(client, sara):
    job_id = client.post("/api/jobs", json={"title": "Lecturer", "description": "Teach."}).json()[
        "id"
    ]
    client.put(f"/api/jobs/{job_id}", json={"title": "Lecturer II", "description": "Teach."})
    for action in ("job_created", "job_updated"):
        (entry,) = entries(action, job_id)
        assert_by(entry, sara)


def test_rubric_actions_are_recorded_under_the_user(client, sara):
    job_id = client.post("/api/jobs", json={"title": "T", "description": "D"}).json()["id"]
    rubric_id = client.post(
        f"/api/jobs/{job_id}/rubric/generate", json={"actor": "Mallory"}
    ).json()["id"]
    client.put(
        f"/api/rubrics/{rubric_id}",
        json={
            "dimensions": client.get(f"/api/jobs/{job_id}/rubric").json()["dimensions"],
            "edited_by": "Mallory",
        },
    )
    client.post(f"/api/rubrics/{rubric_id}/approve", json={"approved_by": "Mallory"})
    client.post(f"/api/rubrics/{rubric_id}/revise", json={"actor": "Mallory"})
    for action in (
        "rubric_generation_started",
        "rubric_edited",
        "rubric_approved",
        "rubric_revised",
    ):
        rows = [
            e for e in entries(action) if e.detail.get("rubric_id") in (rubric_id, rubric_id + 1)
        ]
        assert rows, action
        assert_by(rows[-1], sara)
    approved = client.get(f"/api/jobs/{job_id}/rubric?version=1").json()
    assert approved["approved_by"] == "Sara Khan"


def test_decisions_and_identity_reveals_are_recorded_under_the_user(client, sara):
    job_id = new_open_job(client)
    app_id = seed_assessed(job_id, "Ada Best", [5, 5, 5, 5])
    other_id = seed_assessed(job_id, "Bo Second", [3, 3, 3, 3])
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    client.post(f"/api/applications/{app_id}/identity")
    client.get(f"/api/jobs/{job_id}/ranking?reveal=true")
    client.get(f"/api/jobs/{job_id}/compare?ids={app_id},{other_id}&reveal=true")
    reveals = entries("identity_revealed", app_id)
    assert {e.detail.get("via") for e in reveals} == {None, "ranking", "compare"}
    for entry in reveals:
        assert_by(entry, sara)
    client.post(f"/api/applications/{app_id}/shortlist", json={"decided_by": "Mallory"})
    (decision,) = entries("candidate_shortlisted", app_id)
    assert_by(decision, sara)
    (ranking,) = entries("ranking_refreshed", job_id)
    assert_by(ranking, sara)


def test_system_work_is_recorded_as_system_with_no_user(client, sara):
    job_id = new_open_job(client)
    seed_assessed(job_id, "Ada Best", [5, 5, 5, 5])
    from backend.tests.helpers import run_queue

    run_queue(("rank", job_id))
    rows = [e for e in entries("ranking_refreshed", job_id) if e.actor == "system"]
    assert rows and rows[0].actor_user_id is None and rows[0].actor_email is None
