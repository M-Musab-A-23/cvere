"""What an interviewer can see: shortlisted candidates and nothing earlier."""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.tests.helpers import login_as, new_open_job, seed_assessed


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def job(client):
    return new_open_job(client)


def test_an_interviewer_lists_only_shortlisted_candidates(client, job):
    screened = seed_assessed(job, "Ada Screened", [4, 4, 4, 4], stage="screened")
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    rejected = seed_assessed(job, "Cy Rejected", [1, 1, 1, 1], stage="rejected")
    everyone = {a["id"] for a in client.get(f"/api/jobs/{job}/applications").json()}
    assert {screened, shortlisted, rejected} <= everyone

    login_as(client, role="interviewer")
    visible = {a["id"] for a in client.get(f"/api/jobs/{job}/applications").json()}
    assert visible == {shortlisted}


def test_an_interviewer_gets_404_for_an_application_that_is_not_shortlisted(client, job):
    screened = seed_assessed(job, "Ada Screened", [4, 4, 4, 4], stage="screened")
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    login_as(client, role="interviewer")
    for suffix in ("", "/assessment", "/verification"):
        assert client.get(f"/api/applications/{screened}{suffix}").status_code == 404
        assert client.get(f"/api/applications/{shortlisted}{suffix}").status_code == 200


def test_an_interviewer_cannot_reveal_an_identity_or_decide(client, job):
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    login_as(client, role="interviewer")
    assert client.post(f"/api/applications/{shortlisted}/identity").status_code == 403
    assert client.post(f"/api/applications/{shortlisted}/undo", json={}).status_code == 403


def test_a_recruiter_sees_every_application(client, job):
    ids = [
        seed_assessed(job, f"Person {i}", [3, 3, 3, 3], stage=stage)
        for i, stage in enumerate(["screened", "shortlisted", "rejected"])
    ]
    login_as(client, role="recruiter")
    assert {a["id"] for a in client.get(f"/api/jobs/{job}/applications").json()} >= set(ids)


def test_an_interviewer_never_sees_a_name_email_or_parsed_profile(client, job):
    shortlisted = seed_assessed(job, "Bea Shortlisted", [5, 5, 5, 5], stage="shortlisted")
    listing = client.get(f"/api/jobs/{job}/applications").json()
    row = next(a for a in listing if a["id"] == shortlisted)
    assert row["candidate_name"] == "Bea Shortlisted"  # a recruiter sees the list as before

    login_as(client, role="interviewer")
    listing = client.get(f"/api/jobs/{job}/applications").json()
    blind = next(a for a in listing if a["id"] == shortlisted)
    assert blind["candidate_name"] == f"CV-{shortlisted:06d}" and blind["email"] == ""
    assert "Bea" not in str(listing)
    detail = client.get(f"/api/applications/{shortlisted}").json()
    assert detail["profile"] is None and "Bea" not in str(detail)
