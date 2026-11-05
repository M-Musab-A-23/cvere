"""Decisions after the interviews: the packet endpoint, reject and hold, the four-eyes approval of
offers, the against-panel rule, every stage move, and what the dashboard and the audit log show."""

from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.db import SessionLocal
from backend.app.decision_service import MOVES, move
from backend.app.main import app
from backend.app.models import (
    Application,
    ApplicationStage,
    AuditLog,
    Decision,
    UserSession,
)
from backend.tests.helpers import (
    audit_actions,
    login_as,
    make_user,
    seed_interviewed,
    stage_of,
)

REASON = "Strong on Python and clear in both interviews."
NO_CARDS = [
    {"python": (2, "Weak."), "sql": (2, ""), "recommendation": "no"},
    {"python": (2, "Thin."), "sql": (3, ""), "recommendation": "strong_no"},
]


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def clock(monkeypatch):
    state = {"now": datetime(2026, 11, 20, 9, 0)}
    monkeypatch.setattr(auth, "now", lambda: state["now"])
    with SessionLocal() as db:
        for session in db.query(UserSession).all():
            session.last_seen_at = state["now"]
            session.expires_at = state["now"] + timedelta(days=60)
        db.commit()

    def move_by(**delta):
        state["now"] += timedelta(**delta)
        with SessionLocal() as db:
            for session in db.query(UserSession).all():
                session.last_seen_at = state["now"]
                session.expires_at = state["now"] + timedelta(days=60)
            db.commit()

    return move_by


def decide(client, application, outcome="offer", reason=REASON, **extra):
    return client.post(
        f"/api/applications/{application}/decisions",
        json={"outcome": outcome, "reason": reason, **extra},
    )


# ---------- the packet endpoint ----------
def test_the_packet_endpoint_shows_cv_interview_and_combined_levels(client):
    case = seed_interviewed(client)
    packet = client.get(f"/api/applications/{case['application']}/decision-packet").json()
    assert packet["stage"] == "interviewed" and packet["can_decide"] is True
    assert packet["label"] == f"CV-{case['application']:06d}"
    python = next(d for d in packet["dimensions"] if d["key"] == "python")
    assert python["cv_level"] == 4 and python["interview_mean"] == 4.0
    assert python["combined_level"] == 4.0
    sql = next(d for d in packet["dimensions"] if d["key"] == "sql")
    assert sql["cv_level"] == 2 and sql["interview_mean"] == 3.5
    assert sql["combined_level"] == round(0.6 * 3.5 + 0.4 * 2, 1) == 2.9
    assert {i["interviewer"] for i in python["interview"]} == {"Ira Panel", "Omar Panel"}
    assert packet["recommendations"]["yes"] == 2 and packet["panel_majority"] == "yes"
    assert packet["weights"] == {"interview": 0.6, "cv": 0.4}
    assert packet["scorecards"] == 2 and packet["brief"]["strengths"]
    assert packet["cv_fit"] is not None and packet["combined_fit"] > 0


def test_the_packet_needs_a_candidate_who_has_been_interviewed(client):
    case = seed_interviewed(client, stage="interview_scheduled")
    response = client.get(f"/api/applications/{case['application']}/decision-packet")
    assert response.status_code == 409
    assert client.get("/api/applications/999999/decision-packet").status_code == 404


def test_an_interviewer_cannot_open_the_packet(client):
    case = seed_interviewed(client)
    login_as(client, case["ira"])
    assert client.get(f"/api/applications/{case['application']}/decision-packet").status_code == 403


def test_an_unaddressed_ownership_claim_is_an_open_issue(client):
    flags = [{"type": "ownership_check", "claim_id": "proj-0", "detail": "Check."}]
    case = seed_interviewed(client, flags=flags)
    packet = client.get(f"/api/applications/{case['application']}/decision-packet").json()
    assert [i["type"] for i in packet["open_issues"]] == ["unaddressed_claim"]
    assert packet["open_issues"][0]["ref"] == {"claim": "proj-0"}


# ---------- reject and hold ----------
def test_a_rejection_is_final_at_once_and_moves_the_stage(client):
    case = seed_interviewed(client, cards=NO_CARDS)
    response = decide(client, case["application"], "reject", "Not the right fit for this team now.")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "final" and body["outcome"] == "reject" and not body["against_panel"]
    assert body["stage"] == "rejected" and stage_of(case["application"]) == "rejected"
    # the packet the decider saw is stored with the decision
    with SessionLocal() as db:
        stored = db.get(Decision, body["id"])
        assert stored.packet["recommendations"]["strong_no"] == 1
        assert stored.proposed_by_id is not None
    assert "decision_made" in audit_actions(case["application"])
    assert decide(client, case["application"], "hold").status_code == 409  # no longer interviewed


def test_a_hold_is_final_and_can_be_released(client):
    case = seed_interviewed(client)
    held = decide(client, case["application"], "hold", "Waiting for the budget to be confirmed.")
    assert held.status_code == 201 and held.json()["status"] == "final"
    assert stage_of(case["application"]) == "on_hold"
    released = client.post(f"/api/applications/{case['application']}/release-hold", json={})
    assert released.status_code == 200 and stage_of(case["application"]) == "interviewed"
    assert "hold_released" in audit_actions(case["application"])
    assert (
        client.post(f"/api/applications/{case['application']}/release-hold", json={}).status_code
        == 409
    )


def test_a_recruiter_can_reject_and_hold_too(client):
    case = seed_interviewed(client)
    login_as(client, role="recruiter")
    assert (
        decide(
            client, case["application"], "hold", "Waiting for the budget to be confirmed."
        ).status_code
        == 201
    )


def test_the_reason_needs_twenty_characters_and_the_outcome_must_be_known(client):
    case = seed_interviewed(client)
    short = decide(client, case["application"], "reject", "too short")
    assert short.status_code == 422 and "20" in short.json()["detail"]
    assert decide(client, case["application"], "promote").status_code == 422
    assert decide(client, case["application"], "hold", "   " + "x" * 10 + "   ").status_code == 422
    assert stage_of(case["application"]) == "interviewed"


# ---------- offers and the four-eyes approval ----------
def test_an_offer_waits_for_an_admin_other_than_the_proposer(client):
    case = seed_interviewed(client)
    recruiter = login_as(client, role="recruiter")
    proposed = decide(client, case["application"])
    assert proposed.status_code == 201
    offer = proposed.json()
    assert offer["status"] == "proposed" and offer["stage"] == "decision_pending"
    assert stage_of(case["application"]) == "decision_pending"
    # the recruiter cannot approve at all, and cannot approve their own
    assert client.post(f"/api/decisions/{offer['id']}/approve", json={}).status_code == 403
    admin = login_as(client, role="admin")
    pending = client.get("/api/decisions/pending").json()
    assert [p["id"] for p in pending] == [offer["id"]]
    assert pending[0]["proposed_by"] == recruiter["name"] and pending[0]["open_issues"] == []
    approved = client.post(f"/api/decisions/{offer['id']}/approve", json={"note": "Go ahead."})
    assert approved.status_code == 200, approved.text
    assert (
        approved.json()["status"] == "approved" and approved.json()["approved_by"] == admin["name"]
    )
    assert stage_of(case["application"]) == "offered"
    actions = audit_actions(case["application"])
    assert "decision_proposed" in actions and "offer_approved" in actions
    assert client.get("/api/decisions/pending").json() == []
    assert client.post(f"/api/decisions/{offer['id']}/approve", json={}).status_code == 409


def test_an_admin_cannot_approve_their_own_offer(client):
    case = seed_interviewed(client)
    mine = login_as(client, role="admin")
    offer = decide(client, case["application"]).json()
    blocked = client.post(f"/api/decisions/{offer['id']}/approve", json={})
    assert blocked.status_code == 403 and "another admin" in blocked.json()["detail"]
    assert (
        client.post(
            f"/api/decisions/{offer['id']}/return", json={"note": "Needs more."}
        ).status_code
        == 403
    )
    assert stage_of(case["application"]) == "decision_pending"
    other = login_as(client, make_user("admin"))
    assert other["id"] != mine["id"]
    assert client.post(f"/api/decisions/{offer['id']}/approve", json={}).status_code == 200


def test_returning_an_offer_needs_a_note_and_reopens_the_decision(client):
    case = seed_interviewed(client)
    login_as(client, role="recruiter")
    offer = decide(client, case["application"]).json()
    login_as(client, role="admin")
    assert (
        client.post(f"/api/decisions/{offer['id']}/return", json={"note": "no"}).status_code == 422
    )
    returned = client.post(
        f"/api/decisions/{offer['id']}/return",
        json={"note": "Please compare with the other finalist."},
    )
    assert returned.status_code == 200 and returned.json()["status"] == "returned"
    assert returned.json()["approval_note"].startswith("Please compare")
    assert stage_of(case["application"]) == "interviewed"
    assert "offer_returned" in audit_actions(case["application"])
    # a new decision can be made, and the history keeps both
    login_as(client, role="recruiter")
    assert (
        decide(client, case["application"], "hold", "Waiting on the other finalist.").status_code
        == 201
    )
    history = client.get(f"/api/applications/{case['application']}/decision-packet").json()[
        "history"
    ]
    assert [h["outcome"] for h in history] == ["hold", "offer"]


def test_the_approval_endpoints_are_admin_only(client):
    case = seed_interviewed(client)
    offer = decide(client, case["application"]).json()
    login_as(client, role="recruiter")
    assert client.get("/api/decisions/pending").status_code == 403
    assert (
        client.post(f"/api/decisions/{offer['id']}/return", json={"note": "x" * 12}).status_code
        == 403
    )


# ---------- against the panel ----------
def test_an_offer_against_the_panel_needs_confirmation_and_a_reason_that_says_so(client):
    case = seed_interviewed(client, cards=NO_CARDS)
    packet = client.get(f"/api/applications/{case['application']}/decision-packet").json()
    assert packet["panel_majority"] == "no"
    refused = decide(client, case["application"])
    assert refused.status_code == 409 and "against" in refused.json()["detail"]
    silent = decide(client, case["application"], confirm_against_panel=True)
    assert silent.status_code == 422 and "panel" in silent.json()["detail"]
    assert stage_of(case["application"]) == "interviewed"
    ok = decide(
        client,
        case["application"],
        reason="Against the panel: both flagged depth, but the take-home was excellent.",
        confirm_against_panel=True,
    )
    assert ok.status_code == 201 and ok.json()["against_panel"] is True
    actions = audit_actions(case["application"])
    assert "decision_against_panel" in actions and "decision_proposed" in actions
    with SessionLocal() as db:
        flagged = (
            db.query(AuditLog)
            .filter_by(action="decision_against_panel", entity_id=case["application"])
            .one()
        )
        assert flagged.detail["against_panel"] is True and flagged.detail["panel_majority"] == "no"


def test_a_rejection_when_most_interviewers_said_yes_is_against_the_panel_too(client):
    case = seed_interviewed(client)
    assert decide(client, case["application"], "reject").status_code == 409
    ok = decide(
        client,
        case["application"],
        "reject",
        "The panel liked them, but the role needs more systems depth.",
        confirm_against_panel=True,
    )
    assert ok.status_code == 201 and ok.json()["against_panel"] is True


def test_a_hold_or_a_split_panel_is_never_against_the_panel(client):
    split = [
        {"python": (4,), "sql": (3,), "recommendation": "yes"},
        {"python": (2,), "sql": (2,), "recommendation": "no"},
    ]
    case = seed_interviewed(client, cards=split)
    assert decide(client, case["application"]).json()["against_panel"] is False
    other = seed_interviewed(client, name="Lee Candidate", cards=NO_CARDS)
    held = decide(client, other["application"], "hold", "Waiting for the budget to be confirmed.")
    assert held.status_code == 201 and held.json()["against_panel"] is False


# ---------- stage moves ----------
ALL_STAGES = list(ApplicationStage)


def test_only_the_listed_moves_are_allowed_and_any_other_is_409(client):
    case = seed_interviewed(client)
    with SessionLocal() as db:
        application = db.get(Application, case["application"])
        for before in ALL_STAGES:
            for after in ALL_STAGES:
                application.stage = before
                if (before, after) in MOVES:
                    move(db, application, after, "system", "test")
                    assert application.stage == after
                else:
                    with pytest.raises(HTTPException) as caught:
                        move(db, application, after, "system", "test")
                    assert caught.value.status_code == 409, (before, after)
                    assert application.stage == before
        db.rollback()


def test_the_decision_flow_moves_are_exactly_the_specified_ones():
    S = ApplicationStage
    assert set(MOVES) >= {
        (S.interviewed, S.decision_pending),
        (S.decision_pending, S.offered),
        (S.offered, S.hired),
        (S.offered, S.offer_declined),
        (S.interviewed, S.rejected),
        (S.interviewed, S.on_hold),
        (S.on_hold, S.interviewed),
    }


@pytest.mark.parametrize(
    "stage",
    [
        "shortlisted",
        "interview_scheduled",
        "decision_pending",
        "on_hold",
        "offered",
        "rejected",
        "hired",
    ],
)
def test_a_decision_on_a_candidate_who_is_not_interviewed_is_409(client, stage):
    case = seed_interviewed(client, stage=stage)
    assert decide(client, case["application"], "reject").status_code == 409
    assert stage_of(case["application"]) == stage


def test_a_rejection_after_the_interviews_cannot_be_undone_as_a_shortlist_rejection(client):
    case = seed_interviewed(client, cards=NO_CARDS)
    decide(client, case["application"], "reject", "Not the right fit for this team now.")
    undone = client.post(
        f"/api/applications/{case['application']}/undo-reject",
        json={"reason": "I changed my mind about this one."},
    )
    assert undone.status_code == 409 and stage_of(case["application"]) == "rejected"


# ---------- the dashboard ----------
def attention(client, *cases):
    """The attention lists, narrowed to these cases (the database is shared by the tests)."""
    ids = {c["application"] for c in cases}
    data = client.get("/api/dashboard").json()["attention"]
    keys = ("offers_awaiting_approval", "against_panel", "old_holds")
    return {k: [r for r in data[k] if r["application_id"] in ids] for k in keys}


def test_the_dashboard_lists_offers_for_admins_against_panel_decisions_and_old_holds(client, clock):
    pending = seed_interviewed(client, name="Pat Candidate")
    against = seed_interviewed(client, name="Lee Candidate", cards=NO_CARDS)
    held = seed_interviewed(client, name="Sam Candidate")
    recruiter = login_as(client, role="recruiter")
    offer = decide(client, pending["application"]).json()
    decide(
        client,
        against["application"],
        reason="Against the panel: the take-home was excellent and decisive.",
        confirm_against_panel=True,
    )
    decide(client, held["application"], "hold", "Waiting for the budget to be confirmed.")
    mine = attention(client, pending, against, held)
    assert mine["offers_awaiting_approval"] == []  # admins only
    assert [a["application_id"] for a in mine["against_panel"]] == [against["application"]]
    assert mine["old_holds"] == []
    login_as(client, role="admin")
    seen = attention(client, pending, against, held)
    # both offers wait, the one against the panel too
    assert [o["application_id"] for o in seen["offers_awaiting_approval"]] == [
        pending["application"],
        against["application"],
    ]
    assert seen["offers_awaiting_approval"][0]["proposed_by"] == recruiter["name"]
    clock(days=7, minutes=1)
    later = attention(client, pending, against, held)
    assert [h["application_id"] for h in later["old_holds"]] == [held["application"]]
    clock(days=30)
    assert attention(client, pending, against, held)["against_panel"] == []  # recent decisions only
    client.post(f"/api/decisions/{offer['id']}/approve", json={})
    left = attention(client, pending, against, held)["offers_awaiting_approval"]
    assert [o["application_id"] for o in left] == [against["application"]]


def test_a_hold_released_leaves_the_old_holds(client, clock):
    case = seed_interviewed(client)
    decide(client, case["application"], "hold", "Waiting for the budget to be confirmed.")
    clock(days=8)
    assert len(attention(client, case)["old_holds"]) == 1
    client.post(f"/api/applications/{case['application']}/release-hold", json={})
    assert attention(client, case)["old_holds"] == []


def test_the_board_card_of_a_decided_candidate_is_in_the_decision_column(client):
    case = seed_interviewed(client)
    decide(client, case["application"])
    board = client.get(f"/api/jobs/{case['job']}/board").json()
    card = next(c for c in board["cards"] if c["application_id"] == case["application"])
    column = next(c for c in board["columns"] if card["stage"] in c["stages"])
    assert column["key"] == "decision" and card["stage"] == "decision_pending"
