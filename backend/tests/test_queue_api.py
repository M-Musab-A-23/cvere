"""The queue as the API shows it: endpoints that start work, positions, the queue summary."""

import pytest
from fastapi.testclient import TestClient

from backend.app import queue_service
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import (
    Application,
    Assessment,
    AssessmentStatus,
    QueueJob,
    QueueKind,
    QueueStatus,
    Rubric,
    RubricStatus,
)

from .helpers import DEFAULT_ADMIN_EMAIL, default_admin_id, new_open_job
from .test_assessment_api import PARSED_PROFILE
from .test_parsing import apply, make_pdf


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.app.routers.applications.settings.upload_dir", str(tmp_path / "uploads")
    )
    with TestClient(app) as client:
        client.pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
        yield client


def apply_n(client, job_id, count):
    ids = []
    for i in range(count):
        response = apply(client, job_id, client.pdf, email=f"person{i}@example.com")
        assert response.status_code == 202, response.text
        ids.append(response.json()["id"])
    return ids


def jobs_of(kind):
    with SessionLocal() as db:
        return db.query(QueueJob).filter_by(kind=kind).order_by(QueueJob.id).all()


def mark_parsed(app_id):
    from backend.app.models import Profile

    with SessionLocal() as db:
        profile = db.query(Profile).filter_by(application_id=app_id).one()
        profile.data = {**PARSED_PROFILE, "parse_status": "parsed", "parse_error": None}
        db.commit()


# ---------- endpoints enqueue and return 202 ----------
def test_applying_enqueues_a_parse_job_and_returns_202_with_the_queue_position(client):
    job_id = new_open_job(client)
    first, second, third = apply_n(client, job_id, 3)
    assert [j.target_id for j in jobs_of(QueueKind.parse)] == [first, second, third]
    body = client.get(f"/api/applications/{third}").json()
    assert body["parse_status"] == "pending"
    assert (body["job_status"], body["job_kind"], body["queue_position"]) == ("queued", "parse", 3)
    assert client.get(f"/api/applications/{first}").json()["queue_position"] == 1


def test_the_application_list_shows_each_candidates_job_and_position(client):
    job_id = new_open_job(client)
    ids = apply_n(client, job_id, 3)
    rows = {r["id"]: r for r in client.get(f"/api/jobs/{job_id}/applications").json()}
    assert [rows[i]["queue_position"] for i in ids] == [1, 2, 3]
    assert {rows[i]["job_status"] for i in ids} == {"queued"}
    with SessionLocal() as db:
        job = db.query(QueueJob).filter_by(target_id=ids[0]).one()
        job.status = QueueStatus.running
        db.commit()
    rows = {r["id"]: r for r in client.get(f"/api/jobs/{job_id}/applications").json()}
    assert rows[ids[0]]["job_status"] == "running" and rows[ids[0]]["queue_position"] is None
    assert [rows[i]["queue_position"] for i in ids[1:]] == [1, 2]


def test_a_candidate_with_no_work_waiting_has_no_job_status(client):
    job_id = new_open_job(client)
    (app_id,) = apply_n(client, job_id, 1)
    with SessionLocal() as db:
        db.query(QueueJob).delete()
        db.commit()
    body = client.get(f"/api/applications/{app_id}").json()
    assert body["job_status"] is None and body["queue_position"] is None


def test_a_rubric_goes_ahead_of_cvs_waiting_to_be_parsed(client):
    job_id = new_open_job(client)
    (app_id,) = apply_n(client, job_id, 1)
    with SessionLocal() as db:
        rubric = Rubric(job_id=job_id, version=9, status=RubricStatus.generating)
        db.add(rubric)
        db.flush()
        queue_service.enqueue(db, QueueKind.rubric, rubric.id)
        db.commit()
        rubric_id = rubric.id
    body = client.get(f"/api/jobs/{job_id}/rubric?version=9").json()
    assert (body["job_status"], body["queue_position"]) == ("queued", 1)
    listed = {r["id"]: r for r in client.get(f"/api/jobs/{job_id}/rubrics").json()}
    assert listed[rubric_id]["queue_position"] == 1 and listed[rubric_id]["job_status"] == "queued"
    assert client.get(f"/api/applications/{app_id}").json()["queue_position"] == 2


def test_reparse_enqueues_one_parse_job(client):
    job_id = new_open_job(client)
    (app_id,) = apply_n(client, job_id, 1)
    with SessionLocal() as db:
        db.query(QueueJob).delete()
        profile = db.get(Application, app_id).profile
        profile.data = {**profile.data, "parse_status": "failed", "parse_error": "x"}
        db.commit()
    response = client.post(f"/api/applications/{app_id}/reparse")
    assert response.status_code == 202
    assert response.json()["job_status"] == "queued" and response.json()["queue_position"] == 1
    assert len(jobs_of(QueueKind.parse)) == 1
    assert client.post(f"/api/applications/{app_id}/reparse").status_code == 409  # now pending
    assert len(jobs_of(QueueKind.parse)) == 1


def test_assess_and_verify_enqueue_jobs_and_a_second_request_is_refused(client):
    job_id = new_open_job(client)
    (app_id,) = apply_n(client, job_id, 1)
    mark_parsed(app_id)
    assert client.post(f"/api/applications/{app_id}/assess").status_code == 202
    assert client.post(f"/api/applications/{app_id}/assess").status_code == 409
    assert len(jobs_of(QueueKind.assess)) == 1
    with SessionLocal() as db:
        db.query(Assessment).filter_by(application_id=app_id).update(
            {Assessment.status: AssessmentStatus.done}
        )
        db.commit()
    assert client.post(f"/api/applications/{app_id}/verify").status_code == 202
    assert client.post(f"/api/applications/{app_id}/verify").status_code == 409
    assert len(jobs_of(QueueKind.verify)) == 1


def test_ranking_refresh_enqueues_one_rank_job_with_its_reason(client, monkeypatch):
    job_id = new_open_job(client)
    # nothing runs the job here: it should stay queued with the trigger recorded
    monkeypatch.setattr("backend.app.routers.ranking.wake_workers", lambda: None)
    for _ in range(2):
        assert client.post(f"/api/jobs/{job_id}/ranking/refresh").status_code == 202
    (job,) = jobs_of(QueueKind.rank)
    assert job.target_id == job_id
    assert job.payload == {
        "trigger": "on_demand",
        "actor": {
            "name": "Test Admin",
            "user_id": default_admin_id(),
            "email": DEFAULT_ADMIN_EMAIL,
        },
    }


# ---------- GET /api/jobs/queue ----------
def test_the_queue_summary_counts_by_status_and_kind(client):
    new_open_job(client)
    empty = client.get("/api/jobs/queue")
    assert empty.status_code == 200
    body = empty.json()
    assert body["counts"] == {"queued": 0, "running": 0, "done": 0, "failed": 0, "cancelled": 0}
    assert body["model"] == {"busy": False, "queued": 0, "running": None}

    job_id = new_open_job(client)
    ids = apply_n(client, job_id, 3)
    with SessionLocal() as db:
        running = db.query(QueueJob).filter_by(target_id=ids[0]).one()
        running.status = QueueStatus.running
        running.started_at = queue_service.utcnow()
        db.commit()
    body = client.get("/api/jobs/queue").json()
    assert body["counts"]["queued"] == 2 and body["counts"]["running"] == 1
    assert body["by_kind"]["parse"] == {
        "queued": 2,
        "running": 1,
        "done": 0,
        "failed": 0,
        "cancelled": 0,
    }
    assert body["model"]["busy"] is True and body["model"]["queued"] == 2
    assert body["model"]["running"]["kind"] == "parse"
    assert body["model"]["running"]["target_id"] == ids[0]
    assert body["model"]["running"]["elapsed_seconds"] >= 0
    assert body["running"][0]["id"] == body["model"]["running"]["id"]


def test_the_queue_route_is_not_taken_for_a_job_id(client):
    assert client.get("/api/jobs/queue").status_code == 200
    assert client.get("/api/jobs/999999").status_code == 404


# ---------- the app starts and stops its workers ----------
def test_the_app_recovers_jobs_then_starts_workers_and_stops_them_on_exit(monkeypatch):
    events = []

    class FakeRunner:
        def __init__(self, name):
            self.name = name

        def start(self):
            events.append(f"start {self.name}")

        def stop(self):
            events.append(f"stop {self.name}")

    monkeypatch.setattr("backend.app.main.settings.job_workers", True)
    monkeypatch.setattr("backend.app.main.recover", lambda: events.append("recover"))
    monkeypatch.setattr(
        "backend.app.main.build_runners", lambda: [FakeRunner("model"), FakeRunner("other")]
    )
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert events == ["recover", "start model", "start other"]
    assert events[-2:] == ["stop model", "stop other"]


def test_no_workers_are_started_when_switched_off(monkeypatch):
    monkeypatch.setattr("backend.app.main.settings.job_workers", False)
    monkeypatch.setattr(
        "backend.app.main.build_runners", lambda: pytest.fail("workers must not start")
    )
    with TestClient(app):
        pass
