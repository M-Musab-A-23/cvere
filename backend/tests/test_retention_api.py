"""The admin's Data retention API: the policy, the next sweep, the dry-run preview, running a
sweep now, the history and archiving a hired candidate's application."""

import pytest
from fastapi.testclient import TestClient

from backend.app import queue_service
from backend.app.db import SessionLocal
from backend.app.handlers import HANDLERS
from backend.app.main import app
from backend.app.models import Application, AuditLog, QueueJob, QueueKind, QueueStatus
from backend.app.worker import JobRunner
from backend.tests.helpers import DEFAULT_ADMIN_EMAIL, login_as
from backend.tests.test_retention import PH, close_job, full_application
from backend.tests.test_retention import folders as folders  # noqa: F401  (fixture)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def drain() -> int:
    return JobRunner(queue_service.OTHER_LANE, HANDLERS, name="t").drain()


def is_anonymised(app_id: int) -> bool:
    with SessionLocal() as db:
        return db.get(Application, app_id).anonymised_at is not None


def test_the_overview_has_the_policy_the_next_sweep_and_the_hired_to_archive(client, folders):
    hired = full_application(client, folders, stage="hired")
    body = client.get("/api/retention").json()
    assert body["policy"]["retention_days_after_close"] == 180
    assert "180 days after the job closes" in body["policy"]["text"]
    assert {"at", "last_run_at", "pending", "job_id"} <= set(body["next_sweep"])
    row = next(r for r in body["hired_to_archive"] if r["application_id"] == hired["application"])
    assert row["reference"] == f"CV-{hired['application']:06d}"
    assert "Noor" not in str(body)


def test_the_next_sweep_is_a_day_after_the_last(client, folders):
    client.post("/api/retention/run")
    drain()
    body = client.get("/api/retention").json()["next_sweep"]
    assert body["pending"] is None and body["last_run_at"] is not None
    assert body["at"] > body["last_run_at"]


def test_the_preview_is_a_dry_run(client, folders):
    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    body = client.get("/api/retention/preview").json()
    assert body["dry_run"] is True
    assert case["application"] in [i["application_id"] for i in body["applications"]]
    assert body["totals"]["applications"] >= 1
    assert not is_anonymised(case["application"]) and case["cv"].exists()


def test_run_now_queues_a_sweep_that_records_the_admin(client, folders):
    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    response = client.post("/api/retention/run")
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    with SessionLocal() as db:
        job = db.get(QueueJob, job_id)
        assert job.kind == QueueKind.retention_sweep and job.status == QueueStatus.queued
        assert job.payload["actor"]["email"] == DEFAULT_ADMIN_EMAIL
    assert client.post("/api/retention/run").json()["job_id"] == job_id  # not queued twice
    assert drain() >= 1
    assert is_anonymised(case["application"])
    history = client.get("/api/retention").json()["history"]
    latest = history[0]
    assert latest["actor_email"] == DEFAULT_ADMIN_EMAIL and latest["dry_run"] is False
    assert latest["applications"] >= 1 and latest["files_deleted"] >= 2
    with SessionLocal() as db:
        entry = (
            db.query(AuditLog)
            .filter_by(entity_id=case["application"], action="application_anonymised")
            .one()
        )
        assert entry.actor_email == DEFAULT_ADMIN_EMAIL


def test_run_now_can_be_a_dry_run(client, folders):
    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    response = client.post("/api/retention/run", json={"dry_run": True})
    assert response.json()["dry_run"] is True
    drain()
    assert not is_anonymised(case["application"])
    assert client.get("/api/retention").json()["history"][0]["dry_run"] is True


def test_an_admin_archives_a_hired_candidates_application(client, folders):
    case = full_application(client, folders, stage="hired")
    url = f"/api/retention/applications/{case['application']}/archive"
    assert client.post(url, json={}).status_code == 422  # not confirmed
    response = client.post(url, json={"confirm": True})
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        application = db.get(Application, case["application"])
        assert application.anonymised_reason == "archived"
        assert application.candidate.name == PH and application.stage.value == "hired"
        entry = (
            db.query(AuditLog)
            .filter_by(entity_id=case["application"], action="application_anonymised")
            .one()
        )
        assert entry.actor_email == DEFAULT_ADMIN_EMAIL and entry.detail["reason"] == "archived"
    assert not case["cv"].exists()
    assert client.post(url, json={"confirm": True}).status_code == 409  # already archived
    ids = [r["application_id"] for r in client.get("/api/retention").json()["hired_to_archive"]]
    assert case["application"] not in ids


def test_only_hired_applications_are_archived_by_hand(client, folders):
    case = full_application(client, folders, stage="rejected")
    url = f"/api/retention/applications/{case['application']}/archive"
    assert client.post(url, json={"confirm": True}).status_code == 409
    assert (
        client.post("/api/retention/applications/999999/archive", json={"confirm": True})
    ).status_code == 404


@pytest.mark.parametrize("role", ["recruiter", "interviewer"])
def test_the_retention_routes_are_for_admins_only(client, folders, role):
    case = full_application(client, folders, stage="hired")
    login_as(client, role=role)
    assert client.get("/api/retention").status_code == 403
    assert client.get("/api/retention/preview").status_code == 403
    assert client.post("/api/retention/run").status_code == 403
    archive = f"/api/retention/applications/{case['application']}/archive"
    assert client.post(archive, json={"confirm": True}).status_code == 403
    assert not is_anonymised(case["application"])


@pytest.mark.usefixtures("anonymous")
def test_a_visitor_gets_401():
    with TestClient(app) as client:
        assert client.get("/api/retention").status_code == 401
        assert client.post("/api/retention/run").status_code == 401
