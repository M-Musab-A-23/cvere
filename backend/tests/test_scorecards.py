"""Scorecards: drafts, submission and locking, independence, the bias guard, unlocking, the
stage, the side-by-side results with the disagreement flag, and My interviews."""

import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import (
    Application,
    Assessment,
    AuditLog,
    DimensionScore,
    RankingSnapshot,
    UserSession,
)
from backend.app.routers.public import hash_token
from backend.app.scorecard_service import aggregate
from backend.tests.helpers import (
    add_stage,
    assigned_interviewer,
    invite_direct,
    login_as,
    make_user,
    new_interview_job,
    seed_assessed,
)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def clock(monkeypatch):
    state = {"now": datetime(2026, 11, 10, 6, 0)}
    monkeypatch.setattr(auth, "now", lambda: state["now"])
    with SessionLocal() as db:
        for session in db.query(UserSession).all():
            session.last_seen_at = state["now"]
            session.expires_at = state["now"] + timedelta(days=30)
        db.commit()

    def move(**delta):
        state["now"] += timedelta(**delta)

    return move


@pytest.fixture
def interview(client, clock):
    """One candidate booked into a Technical interview (python, sql) with a panel of two."""
    job = new_interview_job(client)
    ira = assigned_interviewer(job, name="Ira Panel")
    omar = assigned_interviewer(job, name="Omar Panel")
    stage = add_stage(job, [ira["id"], omar["id"]], keys=("python", "sql"))
    application = seed_assessed(job, "Kim Candidate", [4, 2, 3, 3], stage="shortlisted")
    invitation = invite_direct(application, stage)
    token = f"tok-{uuid.uuid4().hex}"
    with SessionLocal() as db:
        db.get(Application, application).status_token_hash = hash_token(token)
        db.commit()
    login_as(client, ira)
    slot = client.post(
        "/api/interview-slots",
        json={"stage_id": stage, "start": "2026-11-12T15:00", "end": "2026-11-12T16:00"},
    ).json()[0]["id"]
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        booking = visitor.post(
            f"/api/public/applications/status/{token}/bookings",
            json={"invitation_id": invitation, "slot_id": slot},
        ).json()["id"]
    return {
        "job": job,
        "stage": stage,
        "ira": ira,
        "omar": omar,
        "application": application,
        "booking": booking,
        "token": token,
    }


def card(python=4, sql=3, recommendation="yes", summary="Clear answers on testing.", notes=""):
    return {
        "ratings": {
            "python": {"level": python, "notes": notes},
            "sql": {"level": sql, "not_assessed": sql is None, "notes": ""},
        },
        "recommendation": recommendation,
        "summary": summary,
    }


def save(client, interview, who, body):
    login_as(client, interview[who])
    return client.put(f"/api/interview-bookings/{interview['booking']}/scorecard", json=body)


def submit(client, interview, confirm=False):
    return client.post(
        f"/api/interview-bookings/{interview['booking']}/scorecard/submit",
        json={"confirm": confirm},
    )


def ranking_snapshots(job_id):
    with SessionLocal() as db:
        return db.query(RankingSnapshot).filter_by(job_id=job_id).count()


def stage_of(application_id):
    with SessionLocal() as db:
        return db.get(Application, application_id).stage.value


def test_the_interview_page_is_blinded_and_has_kit_anchors_and_the_form(client, interview):
    login_as(client, interview["ira"])
    page = client.get(f"/api/interview-bookings/{interview['booking']}").json()
    assert page["label"] == f"CV-{interview['application']:06d}"
    assert "Kim" not in str(page)
    assert [d["key"] for d in page["dimensions"]] == ["python", "sql"]
    assert page["dimensions"][0]["anchors"][4]["description"] == "Python at level 5."
    assert page["scorecard"] is None and page["on_panel"] and page["others_visible"] is False
    assert page["starts_local"] == "Thu 12 Nov 2026, 15:00 (Asia/Karachi, UTC+05:00)"
    login_as(client, assigned_interviewer(interview["job"]))  # on the job, not on this panel
    assert client.get(f"/api/interview-bookings/{interview['booking']}").status_code == 404


def test_a_draft_saves_again_and_again_then_submits_and_locks(client, interview):
    first = save(client, interview, "ira", card(python=None, sql=None, recommendation=None))
    assert first.status_code == 200 and first.json()["status"] == "draft"
    incomplete = submit(client, interview)
    assert incomplete.status_code == 422
    assert (
        "python" in incomplete.json()["detail"] and "recommendation" in incomplete.json()["detail"]
    )
    again = save(client, interview, "ira", card())
    assert again.json()["id"] == first.json()["id"]
    done = submit(client, interview)
    assert done.status_code == 200 and done.json()["submitted"] is True
    assert done.json()["scorecard"]["status"] == "submitted"
    assert done.json()["scorecard"]["kit_version"] is None  # no kit was made in this test
    assert save(client, interview, "ira", card(python=5)).status_code == 409
    assert submit(client, interview).status_code == 409


def test_levels_must_be_1_to_5_and_dimensions_must_be_the_stages(client, interview):
    bad = card()
    bad["ratings"]["python"]["level"] = 6
    assert save(client, interview, "ira", bad).status_code == 422
    other = card()
    other["ratings"]["talk"] = {"level": 3}
    assert save(client, interview, "ira", other).status_code == 422
    wrong = card(recommendation="maybe")
    assert save(client, interview, "ira", wrong).status_code == 422


def test_not_assessed_is_a_valid_answer(client, interview):
    save(client, interview, "ira", card(sql=None))
    response = submit(client, interview)
    assert response.json()["submitted"] is True
    assert response.json()["scorecard"]["ratings"]["sql"] == {
        "level": None,
        "not_assessed": True,
        "notes": "",
    }


def test_only_the_panel_fills_in_scorecards(client, interview):
    login_as(client, make_user("recruiter"))
    response = client.put(f"/api/interview-bookings/{interview['booking']}/scorecard", json=card())
    assert response.status_code == 403


def test_an_interviewer_cannot_read_others_before_submitting_their_own(client, interview):
    save(client, interview, "omar", card(python=2))
    assert submit(client, interview).json()["submitted"]  # Omar submits
    login_as(client, interview["ira"])
    url = f"/api/interview-bookings/{interview['booking']}/scorecards"
    hidden = client.get(url)
    assert hidden.status_code == 403 and "Submit your own" in hidden.json()["detail"]
    page = client.get(f"/api/interview-bookings/{interview['booking']}").json()
    assert page["others_visible"] is False and "Omar" not in str(page["scorecard"])
    save(client, interview, "ira", card(python=5))
    assert client.get(url).status_code == 403  # a draft is not enough
    submit(client, interview)
    visible = client.get(url).json()
    assert {c["interviewer"] for c in visible} == {"Ira Panel", "Omar Panel"}


def test_recruiters_see_all_submitted_scorecards_but_never_drafts(client, interview):
    save(client, interview, "omar", card())
    submit(client, interview)
    save(client, interview, "ira", card())  # draft only
    login_as(client, make_user("recruiter"))
    listing = client.get(f"/api/interview-bookings/{interview['booking']}/scorecards").json()
    assert [c["interviewer"] for c in listing] == ["Omar Panel"]


def test_the_bias_guard_warns_and_records_but_does_not_block(client, interview):
    save(
        client,
        interview,
        "ira",
        card(notes="Strong, though quite young for the role", summary="A good female engineer."),
    )
    first = submit(client, interview)
    body = first.json()
    assert body["submitted"] is False
    assert {w["term"] for w in body["warnings"]} == {"young", "female"}
    assert "Please revise" in body["message"]
    assert body["scorecard"]["status"] == "draft"
    anyway = submit(client, interview, confirm=True).json()
    assert anyway["submitted"] is True
    assert {w["term"] for w in anyway["scorecard"]["lint_warnings"]} == {"young", "female"}
    with SessionLocal() as db:
        entries = {
            e.action: e.detail
            for e in db.query(AuditLog)
            .filter_by(entity_id=interview["application"])
            .order_by(AuditLog.id)
            if e.action.startswith("scorecard_")
        }
    assert "scorecard_lint_warning" in entries
    assert entries["scorecard_submitted"]["submitted_despite_warnings"] is True


def test_a_revised_scorecard_submits_without_a_warning(client, interview):
    save(client, interview, "ira", card(summary="Married with kids, good fit."))
    assert submit(client, interview).json()["submitted"] is False
    save(client, interview, "ira", card(summary="Explained the indexing trade-offs well."))
    result = submit(client, interview).json()
    assert result["submitted"] is True and result["warnings"] == []


def test_an_admin_unlocks_with_a_reason_and_it_is_audited(client, interview):
    save(client, interview, "ira", card())
    card_id = submit(client, interview).json()["scorecard"]["id"]
    login_as(client, make_user("recruiter"))
    assert (
        client.post(f"/api/scorecards/{card_id}/unlock", json={"reason": "x" * 20}).status_code
        == 403
    )
    login_as(client, make_user("admin"))
    assert (
        client.post(f"/api/scorecards/{card_id}/unlock", json={"reason": "typo"}).status_code == 422
    )
    unlocked = client.post(
        f"/api/scorecards/{card_id}/unlock", json={"reason": "Level for SQL entered wrongly"}
    )
    assert unlocked.status_code == 200 and unlocked.json()["status"] == "draft"
    assert unlocked.json()["unlock_reason"] == "Level for SQL entered wrongly"
    assert save(client, interview, "ira", card(sql=4)).status_code == 200
    with SessionLocal() as db:
        actions = [
            e.action
            for e in db.query(AuditLog)
            .filter_by(entity_id=interview["application"])
            .order_by(AuditLog.id)
            if e.action.startswith("scorecard_")
        ]
    assert actions == [
        "scorecard_started",
        "scorecard_submitted",
        "scorecard_unlocked",
        "scorecard_draft_saved",
    ]


def test_the_stage_becomes_interviewed_when_every_scorecard_is_in(client, interview):
    assert stage_of(interview["application"]) == "interview_scheduled"
    save(client, interview, "ira", card())
    submit(client, interview)
    assert stage_of(interview["application"]) == "interview_scheduled"
    save(client, interview, "omar", card())
    card_id = submit(client, interview).json()["scorecard"]["id"]
    assert stage_of(interview["application"]) == "interviewed"
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        status = visitor.get(f"/api/public/applications/status/{interview['token']}").json()
    assert status["stage_label"] == "Interview"
    login_as(client, make_user("admin"))
    client.post(f"/api/scorecards/{card_id}/unlock", json={"reason": "Reopened for a fix"})
    assert stage_of(interview["application"]) == "interview_scheduled"


def test_results_show_cv_and_interview_levels_side_by_side_with_disagreement(client, interview):
    snapshots = ranking_snapshots(interview["job"])
    save(client, interview, "ira", card(python=5, sql=2, recommendation="strong_yes"))
    submit(client, interview)
    save(client, interview, "omar", card(python=3, sql=2, recommendation="no"))
    submit(client, interview)
    login_as(client, make_user("recruiter"))
    results = client.get(f"/api/applications/{interview['application']}/interview-results").json()
    rows = {r["key"]: r for r in results["dimensions"]}
    assert set(rows) == {"python", "sql"}
    python = rows["python"]
    assert python["cv_level"] == 4
    assert sorted(i["level"] for i in python["interview"]) == [3, 5]
    assert python["mean"] == 4 and python["spread"] == 2 and python["disagree"] is True
    assert rows["sql"]["cv_level"] == 2 and rows["sql"]["disagree"] is False
    assert {r["recommendation"] for r in results["recommendations"]} == {"strong_yes", "no"}
    assert results["pending"] == []
    # the CV-based assessment and its levels are untouched
    with SessionLocal() as db:
        score = (
            db.query(DimensionScore)
            .filter_by(application_id=interview["application"], dimension="python")
            .one()
        )
        assessment = db.query(Assessment).filter_by(application_id=interview["application"]).one()
        assert score.level == 4 and assessment.fit_adjusted == pytest.approx(62.0)
    assert ranking_snapshots(interview["job"]) == snapshots  # no re-ranking either


def test_results_list_who_has_not_submitted(client, interview):
    save(client, interview, "ira", card())
    submit(client, interview)
    login_as(client, make_user("recruiter"))
    results = client.get(f"/api/applications/{interview['application']}/interview-results").json()
    assert [p["interviewer"] for p in results["pending"]] == ["Omar Panel"]
    login_as(client, interview["ira"])
    url = f"/api/applications/{interview['application']}/interview-results"
    assert client.get(url).status_code == 403


def test_aggregate_is_pure_and_flags_a_spread_of_two_or_more():
    dims = [{"key": "a", "name": "A"}, {"key": "b", "name": "B"}, {"key": "c", "name": "C"}]
    cards = [
        {"id": 1, "interviewer": "X", "ratings": {"a": {"level": 1}, "b": {"level": 4}}},
        {"id": 2, "interviewer": "Y", "ratings": {"a": {"level": 2}, "b": {"level": None}}},
        {"id": 3, "interviewer": "Z", "ratings": {"a": {"level": 3}}},
    ]
    rows = {r["key"]: r for r in aggregate(dims, {"a": {"level": 2, "confidence": 0.4}}, cards)}
    assert "c" not in rows  # nobody rated it
    assert rows["a"]["mean"] == 2 and rows["a"]["spread"] == 2 and rows["a"]["disagree"]
    assert rows["a"]["cv_level"] == 2 and rows["a"]["cv_confidence"] == 0.4
    assert rows["b"]["mean"] == 4 and rows["b"]["spread"] == 0 and not rows["b"]["disagree"]
    assert [n["interviewer"] for n in rows["b"]["not_assessed"]] == ["Y"]
    assert rows["b"]["cv_level"] is None


def test_my_interviews_lists_today_first_then_upcoming_then_past(client, interview, clock):
    login_as(client, interview["ira"])
    mine = client.get("/api/my-interviews").json()
    assert mine["today"] == [] and [r["id"] for r in mine["upcoming"]] == [interview["booking"]]
    row = mine["upcoming"][0]
    assert row["label"] == f"CV-{interview['application']:06d}" and row["stage"] == "Technical"
    assert row["kit_ready"] is False and row["scorecard_status"] is None
    clock(days=2, hours=1)  # 12 Nov 07:00 UTC, 12:00 in Karachi: the interview is today
    login_as(client, interview["ira"])
    assert [r["id"] for r in client.get("/api/my-interviews").json()["today"]] == [
        interview["booking"]
    ]
    clock(days=1)
    login_as(client, interview["ira"])
    later = client.get("/api/my-interviews").json()
    assert later["today"] == [] and [r["id"] for r in later["past"]] == [interview["booking"]]
    login_as(client, assigned_interviewer(interview["job"]))
    nobody = client.get("/api/my-interviews").json()
    assert nobody["today"] == nobody["upcoming"] == nobody["past"] == []


def test_a_scorecard_records_the_kit_version_used(client, interview):
    login_as(client, make_user("recruiter"))
    regen = client.post(
        f"/api/applications/{interview['application']}/interview-kits/{interview['stage']}/regenerate"
    )
    assert regen.status_code == 202
    save(client, interview, "ira", card())
    submitted = submit(client, interview).json()
    assert submitted["scorecard"]["kit_version"] == 1


def test_the_timeline_tells_the_interview_story_without_the_autosaves(client, interview):
    save(client, interview, "ira", card())
    save(client, interview, "ira", card(python=5))
    submit(client, interview)
    login_as(client, make_user("recruiter"))
    texts = [
        e["text"]
        for e in client.get(f"/api/applications/{interview['application']}/timeline").json()
    ]
    assert "Technical interview booked for 2026-11-12T10:00:00Z" in texts
    assert "Stage changed to interview scheduled" in texts
    assert "Scorecard started by Ira Panel" in texts
    assert "Scorecard submitted by Ira Panel" in texts
    assert not any("draft saved" in t.lower() for t in texts)
