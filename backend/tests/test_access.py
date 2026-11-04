"""What an interviewer can see: the jobs they are assigned to, and of those only the candidates in
the interview stages. Recruiters assign and remove interviewers."""

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import AuditLog
from backend.tests.helpers import (
    assigned_interviewer,
    login_as,
    make_user,
    new_open_job,
    seed_assessed,
)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def job(client):
    return new_open_job(client)


def test_an_interviewer_lists_only_shortlisted_candidates_of_an_assigned_job(client, job):
    screened = seed_assessed(job, "Ada Screened", [4, 4, 4, 4], stage="screened")
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    rejected = seed_assessed(job, "Cy Rejected", [1, 1, 1, 1], stage="rejected")
    everyone = {a["id"] for a in client.get(f"/api/jobs/{job}/applications").json()}
    assert {screened, shortlisted, rejected} <= everyone

    login_as(client, assigned_interviewer(job))
    visible = {a["id"] for a in client.get(f"/api/jobs/{job}/applications").json()}
    assert visible == {shortlisted}


def test_an_interviewer_who_is_not_assigned_sees_nothing_of_the_job(client, job):
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    login_as(client, role="interviewer")
    assert job not in {j["id"] for j in client.get("/api/jobs").json()}
    assert client.get(f"/api/jobs/{job}").status_code == 404
    assert client.get(f"/api/jobs/{job}/applications").status_code == 404
    for suffix in ("", "/assessment", "/verification", "/notes"):
        assert client.get(f"/api/applications/{shortlisted}{suffix}").status_code == 404


def test_an_interviewer_lists_only_the_jobs_they_are_assigned_to(client, job):
    other = new_open_job(client)
    interviewer = assigned_interviewer(job)
    login_as(client, interviewer)
    ids = {j["id"] for j in client.get("/api/jobs").json()}
    assert job in ids and other not in ids
    assert client.get(f"/api/jobs/{job}").status_code == 200
    assert client.get(f"/api/jobs/{other}").status_code == 404


def test_an_interviewer_gets_404_for_an_application_that_is_not_shortlisted(client, job):
    screened = seed_assessed(job, "Ada Screened", [4, 4, 4, 4], stage="screened")
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    login_as(client, assigned_interviewer(job))
    for suffix in ("", "/assessment", "/verification"):
        assert client.get(f"/api/applications/{screened}{suffix}").status_code == 404
        assert client.get(f"/api/applications/{shortlisted}{suffix}").status_code == 200


def test_an_interviewer_cannot_reveal_an_identity_or_decide(client, job):
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    login_as(client, assigned_interviewer(job))
    assert client.post(f"/api/applications/{shortlisted}/identity").status_code == 403
    assert client.post(f"/api/applications/{shortlisted}/undo", json={}).status_code == 403


def test_a_recruiter_sees_every_application_and_every_job(client, job):
    ids = [
        seed_assessed(job, f"Person {i}", [3, 3, 3, 3], stage=stage)
        for i, stage in enumerate(["screened", "shortlisted", "rejected"])
    ]
    login_as(client, role="recruiter")
    assert {a["id"] for a in client.get(f"/api/jobs/{job}/applications").json()} >= set(ids)
    assert job in {j["id"] for j in client.get("/api/jobs").json()}


def test_an_interviewer_never_sees_a_name_email_or_parsed_profile(client, job):
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    listing = client.get(f"/api/jobs/{job}/applications").json()
    row = next(a for a in listing if a["id"] == shortlisted)
    assert row["candidate_name"] == "Bea Shortlisted"  # a recruiter sees the list as before

    login_as(client, assigned_interviewer(job))
    listing = client.get(f"/api/jobs/{job}/applications").json()
    blind = next(a for a in listing if a["id"] == shortlisted)
    assert blind["candidate_name"] == f"CV-{shortlisted:06d}" and blind["email"] == ""
    assert "Bea" not in str(listing)
    detail = client.get(f"/api/applications/{shortlisted}").json()
    assert detail["profile"] is None and "Bea" not in str(detail)


# ---------- assignment ----------
def test_a_recruiter_assigns_and_removes_an_interviewer_and_both_are_audited(client, job):
    interviewer = make_user("interviewer", name="Ira Interviewer")
    login_as(client, role="recruiter")
    listing = client.get(f"/api/jobs/{job}/interviewers").json()
    assert interviewer["id"] in {u["id"] for u in listing["available"]}
    assert listing["assigned"] == []

    added = client.post(f"/api/jobs/{job}/interviewers", json={"user_id": interviewer["id"]})
    assert added.status_code == 201
    assert [u["id"] for u in added.json()["assigned"]] == [interviewer["id"]]
    assert interviewer["id"] not in {u["id"] for u in added.json()["available"]}
    again = client.post(f"/api/jobs/{job}/interviewers", json={"user_id": interviewer["id"]})
    assert again.status_code == 409

    removed = client.delete(f"/api/jobs/{job}/interviewers/{interviewer['id']}")
    assert removed.status_code == 200 and removed.json()["assigned"] == []
    assert client.delete(f"/api/jobs/{job}/interviewers/{interviewer['id']}").status_code == 404
    with SessionLocal() as db:
        actions = [
            (e.action, e.detail["user_id"])
            for e in db.query(AuditLog).filter_by(entity_type="job", entity_id=job)
            if e.action.startswith("interviewer_")
        ]
    assert actions == [
        ("interviewer_assigned", interviewer["id"]),
        ("interviewer_removed", interviewer["id"]),
    ]


def test_only_an_active_interviewer_can_be_assigned(client, job):
    recruiter = make_user("recruiter")
    inactive = make_user("interviewer", active=False)
    for person in (recruiter, inactive):
        response = client.post(f"/api/jobs/{job}/interviewers", json={"user_id": person["id"]})
        assert response.status_code == 422
    assert client.post("/api/jobs/999999/interviewers", json={"user_id": 1}).status_code == 404


def test_removing_an_interviewer_takes_the_job_away_from_them(client, job):
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    interviewer = assigned_interviewer(job)
    client.delete(f"/api/jobs/{job}/interviewers/{interviewer['id']}")
    login_as(client, interviewer)
    assert client.get(f"/api/applications/{shortlisted}").status_code == 404
    assert client.get(f"/api/jobs/{job}").status_code == 404
