"""The dashboard, the pipeline board and retrying a failed job."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import (
    Application,
    Profile,
    QueueJob,
    QueueKind,
    QueueStatus,
    Rubric,
    RubricStatus,
)
from backend.tests.helpers import login_as, make_user, new_open_job, seed_assessed

FLAG_GAP = {"type": "must_have_gap", "detail": "No Python"}
FLAG_OWNER = {"type": "ownership_check", "detail": "Repo not confirmed"}
FLAG_OTHER = {"type": "rationale_flagged", "detail": "x"}


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def fresh_job(client, **fields):
    return new_open_job(client, **fields)


def board_cards(client, job_id):
    return client.get(f"/api/jobs/{job_id}/board").json()["cards"]


def refresh(client, job_id):
    client.post(f"/api/jobs/{job_id}/ranking/refresh")


# ---------- dashboard ----------
def test_a_job_card_has_stage_counts_suggestions_and_days_to_closing(client):
    closes = date.today() + timedelta(days=9)
    job_id = fresh_job(client, title="Dashboard Job", closes_at=closes.isoformat())
    seed_assessed(job_id, "Ada Strong", [5, 5, 5, 5], stage="screened")
    seed_assessed(job_id, "Bea Strong", [5, 5, 4, 5], stage="shortlisted")
    seed_assessed(job_id, "Cy Weak", [1, 1, 1, 1], stage="rejected")
    seed_assessed(job_id, "Di New", [3, 3, 3, 3], stage="applied")
    refresh(client, job_id)

    cards = {c["id"]: c for c in client.get("/api/dashboard").json()["jobs"]}
    card = cards[job_id]
    assert card["title"] == "Dashboard Job" and card["days_until_closing"] == 9
    assert card["counts"] == {
        "applied": 1,
        "screened": 1,
        "shortlisted": 1,
        "rejected": 1,
        "later": 0,
    }
    assert card["total"] == 4
    # only the strong candidate who is still undecided counts (the shortlisted one is decided)
    assert card["suggested_undecided"] == 1


def test_only_open_jobs_have_cards_and_a_job_without_a_closing_date_has_none(client):
    open_id = fresh_job(client, title="Open No Date")
    draft = client.post("/api/jobs", json={"title": "Just a draft", "description": "d"}).json()
    cards = {c["id"]: c for c in client.get("/api/dashboard").json()["jobs"]}
    assert cards[open_id]["days_until_closing"] is None
    assert draft["id"] not in cards


def test_attention_lists_flagged_candidates_that_are_not_decided(client):
    job_id = fresh_job(client, title="Flag Job")
    gap = seed_assessed(job_id, "Gap Person", [1, 4, 4, 4], flags=[FLAG_GAP])
    own = seed_assessed(job_id, "Owner Person", [4, 4, 4, 4], flags=[FLAG_OWNER, FLAG_OTHER])
    seed_assessed(job_id, "Plain Person", [4, 4, 4, 4], flags=[FLAG_OTHER])
    seed_assessed(job_id, "Decided Person", [1, 4, 4, 4], flags=[FLAG_GAP], stage="rejected")
    flagged = {
        f["application_id"]: f
        for f in client.get("/api/dashboard").json()["attention"]["flagged"]
        if f["job_id"] == job_id
    }
    assert set(flagged) == {gap, own}
    assert flagged[gap]["flags"] == ["must_have_gap"]
    assert flagged[own]["flags"] == ["ownership_check"]
    assert flagged[gap]["label"] == f"CV-{gap:06d}" and "Gap" not in str(flagged[gap])


def test_attention_lists_rubrics_awaiting_approval_and_failed_parses(client):
    job_id = fresh_job(client, title="Attention Job")
    with SessionLocal() as db:
        draft = Rubric(job_id=job_id, version=2, status=RubricStatus.draft, dimensions=[])
        db.add(draft)
        db.commit()
        rubric_id = draft.id
    broken = seed_assessed(job_id, "Broken Cv", [3, 3, 3, 3])
    with SessionLocal() as db:
        db.add(
            Profile(application_id=broken, data={"parse_status": "failed", "parse_error": "bad"})
        )
        db.commit()
    attention = client.get("/api/dashboard").json()["attention"]
    assert any(r["rubric_id"] == rubric_id and r["job_id"] == job_id for r in attention["rubrics"])
    assert any(p["application_id"] == broken for p in attention["parse_failed"])


def failed_job(kind=QueueKind.assess, target=1, error="boom"):
    with SessionLocal() as db:
        job = QueueJob(
            kind=kind,
            target_id=target,
            status=QueueStatus.failed,
            priority=10,
            attempts=2,
            last_error=error,
        )
        db.add(job)
        db.commit()
        return job.id


def test_attention_lists_failed_jobs_until_they_are_run_again(client):
    job_id = fresh_job(client)
    application = seed_assessed(job_id, "Fail Person", [3, 3, 3, 3])
    failed = failed_job(QueueKind.assess, application, "Model said no")
    items = client.get("/api/dashboard").json()["attention"]["failed_jobs"]
    (mine,) = [i for i in items if i["id"] == failed]
    assert mine["kind"] == "assess" and mine["error"] == "Model said no"
    assert mine["application_id"] == application and mine["job_id"] == job_id

    with SessionLocal() as db:  # a newer job for the same work supersedes the failure
        db.add(
            QueueJob(
                kind=QueueKind.assess,
                target_id=application,
                status=QueueStatus.done,
                priority=10,
                attempts=1,
            )
        )
        db.commit()
    items = client.get("/api/dashboard").json()["attention"]["failed_jobs"]
    assert failed not in [i["id"] for i in items]


def test_the_dashboard_carries_the_queue_status(client):
    queue = client.get("/api/dashboard").json()["queue"]
    assert {"counts", "by_kind", "running", "model"} <= set(queue)


def test_interviewers_cannot_open_the_dashboard(client):
    login_as(client, role="interviewer")
    assert client.get("/api/dashboard").status_code == 403


# ---------- retry ----------
def test_an_admin_retries_a_failed_job_and_it_goes_back_to_the_queue(client, monkeypatch):
    monkeypatch.setattr("backend.app.routers.queue.wake_workers", lambda: None)
    job_id = fresh_job(client)
    application = seed_assessed(job_id, "Retry Person", [3, 3, 3, 3])
    failed = failed_job(QueueKind.verify, application)
    response = client.post(f"/api/jobs/queue/{failed}/retry")
    assert response.status_code == 202
    with SessionLocal() as db:
        job = db.get(QueueJob, failed)
        assert job.status == QueueStatus.queued and job.attempts == 0 and job.last_error is None
    assert client.post(f"/api/jobs/queue/{failed}/retry").status_code == 409  # no longer failed
    assert client.post("/api/jobs/queue/999999/retry").status_code == 404


def test_a_failed_parse_goes_back_to_pending_on_retry(client, monkeypatch):
    monkeypatch.setattr("backend.app.routers.queue.wake_workers", lambda: None)
    job_id = fresh_job(client)
    application = seed_assessed(job_id, "Parse Person", [3, 3, 3, 3])
    with SessionLocal() as db:
        db.add(
            Profile(
                application_id=application,
                data={"parse_status": "failed", "parse_error": "bad file"},
            )
        )
        db.commit()
    failed = failed_job(QueueKind.parse, application, "bad file")
    assert client.post(f"/api/jobs/queue/{failed}/retry").status_code == 202
    with SessionLocal() as db:
        profile = db.query(Profile).filter_by(application_id=application).one()
        assert profile.data["parse_status"] == "pending" and profile.data["parse_error"] is None


def test_only_admins_retry_jobs(client):
    failed = failed_job(QueueKind.rank, 1)
    login_as(client, role="recruiter")
    assert client.post(f"/api/jobs/queue/{failed}/retry").status_code == 403


# ---------- board ----------
@pytest.fixture
def board_job(client):
    job_id = fresh_job(client, title="Board Job")
    ids = {
        "strong": seed_assessed(job_id, "Ada Strong", [5, 5, 5, 5], flags=[FLAG_OWNER]),
        "mid": seed_assessed(job_id, "Bea Middle", [3, 3, 3, 3]),
        "weak": seed_assessed(job_id, "Cy Weak", [1, 1, 1, 1], flags=[FLAG_GAP]),
        "fresh": seed_assessed(job_id, "Di Fresh", [3, 3, 3, 3], stage="applied"),
        "short": seed_assessed(job_id, "Ed Short", [5, 5, 5, 4], stage="shortlisted"),
    }
    refresh(client, job_id)
    return job_id, ids


def test_the_board_has_the_columns_and_one_card_per_application(client, board_job):
    job_id, ids = board_job
    board = client.get(f"/api/jobs/{job_id}/board").json()
    assert [c["key"] for c in board["columns"]] == [
        "applied",
        "screened",
        "shortlisted",
        "rejected",
        "interview",
        "decision",
    ]
    disabled = {c["key"]: c.get("note") for c in board["columns"] if c["disabled"]}
    assert disabled == {}
    decision = next(c for c in board["columns"] if c["key"] == "decision")
    assert decision["droppable"] is False
    assert decision["sub_labels"] == {
        "decision_pending": "Pending approval",
        "offered": "Offered",
        "hired": "Hired",
        "offer_declined": "Declined",
        "on_hold": "On hold",
    }
    interview = next(c for c in board["columns"] if c["key"] == "interview")
    assert interview["stages"] == ["interview_scheduled", "interviewed"]
    assert interview["sub_labels"] == {
        "interview_scheduled": "Scheduled",
        "interviewed": "Interviewed",
    }
    # nothing is dragged into it: a booking moves a candidate there
    assert not any(m["to"] in interview["stages"] for m in board["moves"])
    assert sorted(c["application_id"] for c in board["cards"]) == sorted(ids.values())
    assert board["job"]["title"] == "Board Job" and board["snapshot_id"]


def test_cards_show_the_blinded_label_tier_scores_flags_and_suggestion(client, board_job):
    job_id, ids = board_job
    cards = {
        c["application_id"]: c for c in client.get(f"/api/jobs/{job_id}/board").json()["cards"]
    }
    strong = cards[ids["strong"]]
    assert strong["label"] == f"CV-{ids['strong']:06d}" and "Ada" not in str(strong)
    assert strong["tier"] == "strong_match" and strong["suggested"] is True
    assert strong["flags"] == ["ownership_check"] and strong["fit_adjusted"] == 100.0
    assert strong["coverage"] == 1.0 and strong["note_count"] == 0
    assert cards[ids["weak"]]["flags"] == ["must_have_gap"]
    assert cards[ids["weak"]]["suggested"] is False
    assert cards[ids["fresh"]]["stage"] == "applied"


def test_note_counts_appear_on_cards(client, board_job):
    job_id, ids = board_job
    for text in ("one", "two"):
        client.post(f"/api/applications/{ids['mid']}/notes", json={"body": text})
    cards = {
        c["application_id"]: c for c in client.get(f"/api/jobs/{job_id}/board").json()["cards"]
    }
    assert cards[ids["mid"]]["note_count"] == 2 and cards[ids["strong"]]["note_count"] == 0


def test_the_boards_moves_are_the_rules_of_the_decision_endpoints(client, board_job):
    job_id, _ = board_job
    board = client.get(f"/api/jobs/{job_id}/board").json()
    moves = {(m["from"], m["to"]): m for m in board["moves"]}
    assert set(moves) == {
        ("screened", "shortlisted"),
        ("screened", "rejected"),
        ("shortlisted", "screened"),
        ("rejected", "screened"),
    }
    assert moves[("rejected", "screened")]["decision"] == "undo_reject"
    assert moves[("rejected", "screened")]["always_needs_reason"] is True
    assert moves[("screened", "shortlisted")]["always_needs_reason"] is False
    assert board["min_reason"] == 10


def test_a_board_for_a_job_without_a_ranking_still_lists_its_applications(client):
    job_id = fresh_job(client)
    with SessionLocal() as db:
        from backend.app.models import Candidate

        candidate = Candidate(name="No Rank", email="no.rank@example.com")
        db.add(candidate)
        db.flush()
        db.add(Application(job_id=job_id, candidate_id=candidate.id, cv_path="x.pdf"))
        db.commit()
    board = client.get(f"/api/jobs/{job_id}/board").json()
    (card,) = board["cards"]
    assert card["tier"] is None and card["fit_adjusted"] is None and card["suggested"] is False
    assert board["snapshot_id"] is None
    assert client.get("/api/jobs/999999/board").status_code == 404


def test_consider_with_gaps_and_the_gaps_are_on_the_cards(client):
    job_id = new_open_job(client, title="Gap Board", shortlist_target=3)
    gap = [{"type": "must_have_gap", "dimension_key": "python", "detail": "gap"}]
    plain = seed_assessed(job_id, "Plain One", [3, 3, 3, 3])
    gapped = seed_assessed(job_id, "Gap One", [1, 5, 5, 5], flags=gap)
    refresh(client, job_id)
    cards = {
        c["application_id"]: c for c in client.get(f"/api/jobs/{job_id}/board").json()["cards"]
    }
    assert cards[plain]["suggested"] and not cards[plain]["consider_with_gaps"]
    assert not cards[gapped]["suggested"]
    assert cards[gapped]["consider_with_gaps"] and cards[gapped]["gaps"] == ["Python"]


def test_interviewers_cannot_open_the_board(client, board_job):
    job_id, _ = board_job
    login_as(client, make_user("interviewer"))
    assert client.get(f"/api/jobs/{job_id}/board").status_code == 403
