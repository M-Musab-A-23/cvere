"""Human review requests: once per application, only after a decision, resolution rules, what the
candidate sees, reopening on "changed", and the dashboard."""

import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Application, ReviewRequest
from backend.app.routers.public import hash_token
from backend.tests.helpers import audit_actions, login_as, seed_assessed, seed_interviewed, stage_of

NO_CARDS = [
    {"python": (2, "Thin."), "sql": (2, ""), "recommendation": "no"},
    {"python": (2, "Weak."), "sql": (3, ""), "recommendation": "strong_no"},
]
RESPONSE = "A second person re-read the interviews and agrees with the decision."


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def give_token(application_id: int) -> str:
    token = f"tok-{uuid.uuid4().hex}"
    with SessionLocal() as db:
        db.get(Application, application_id).status_token_hash = hash_token(token)
        db.commit()
    return token


@pytest.fixture
def rejected(client):
    case = seed_interviewed(client, cards=NO_CARDS)
    case["token"] = give_token(case["application"])
    login_as(client, role="recruiter")
    done = client.post(
        f"/api/applications/{case['application']}/decisions",
        json={"outcome": "reject", "reason": "Not enough depth in the core skills."},
    )
    assert done.status_code == 201
    return case


def status(case):
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        return visitor.get(f"/api/public/applications/status/{case['token']}").json()


def ask(case, message=None):
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        body = {} if message is None else {"message": message}
        return visitor.post(f"/api/public/applications/status/{case['token']}/review", json=body)


def attention(client, *cases):
    ids = {c["application"] for c in cases}
    rows = client.get("/api/dashboard").json()["attention"]["review_requests"]
    return [r for r in rows if r["application_id"] in ids]


def test_the_status_page_offers_a_review_after_a_decision_only(client, rejected):
    page = status(rejected)
    assert page["stage_label"] == "Decision made"
    assert page["review"]["can_request"] is True and page["review"]["max_message"] == 1000
    assert page["review"]["status"] is None
    waiting = seed_interviewed(client, name="Lee Candidate")
    waiting["token"] = give_token(waiting["application"])
    assert status(waiting)["review"]["can_request"] is False
    assert ask(waiting).status_code == 409  # no decision to review


def test_a_review_is_requested_once_with_an_optional_message(client, rejected):
    made = ask(rejected, "I think the panel missed my project work.")
    assert made.status_code == 201, made.text
    body = made.json()
    assert body["can_request"] is False and body["status"] == "open"
    assert body["response"] is None
    assert ask(rejected).status_code == 409
    with SessionLocal() as db:
        row = db.query(ReviewRequest).filter_by(application_id=rejected["application"]).one()
        assert row.message == "I think the panel missed my project work."
    assert "review_requested" in audit_actions(rejected["application"])


def test_the_message_is_optional_and_limited_to_a_thousand_characters(client, rejected):
    assert ask(rejected, "x" * 1001).status_code == 422
    assert ask(rejected, "x" * 5001).status_code == 422
    assert status(rejected)["review"]["can_request"] is True  # nothing was stored
    assert ask(rejected, "   ").status_code == 201
    with SessionLocal() as db:
        assert (
            db.query(ReviewRequest).filter_by(application_id=rejected["application"]).one().message
            is None
        )


def test_a_bad_token_gets_nothing(client):
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        assert (
            visitor.post("/api/public/applications/status/nope/review", json={}).status_code == 404
        )


def test_open_requests_are_on_the_dashboard_for_staff_and_in_the_list(client, rejected):
    ask(rejected, "Please look again.")
    seen = attention(client, rejected)
    assert [r["application_id"] for r in seen] == [rejected["application"]]
    login_as(client, role="admin")
    assert len(attention(client, rejected)) == 1
    listed = client.get("/api/review-requests").json()
    mine = [r for r in listed if r["application_id"] == rejected["application"]]
    assert mine[0]["message"] == "Please look again." and mine[0]["status"] == "open"
    assert mine[0]["label"] == f"CV-{rejected['application']:06d}"
    assert client.get("/api/review-requests?status=nonsense").status_code == 422


def test_resolving_needs_a_response_of_twenty_characters_and_a_known_outcome(client, rejected):
    ask(rejected)
    row = client.get("/api/review-requests").json()
    review = next(r for r in row if r["application_id"] == rejected["application"])
    url = f"/api/review-requests/{review['id']}/resolve"
    assert client.post(url, json={"outcome": "upheld", "response": "Too short."}).status_code == 422
    assert client.post(url, json={"outcome": "maybe", "response": RESPONSE}).status_code == 422
    assert client.post(url, json={"outcome": "upheld"}).status_code == 422
    assert status(rejected)["review"]["status"] == "open"


def test_upholding_shows_the_response_and_leaves_the_decision(client, rejected):
    ask(rejected)
    review = next(
        r
        for r in client.get("/api/review-requests").json()
        if r["application_id"] == rejected["application"]
    )
    done = client.post(
        f"/api/review-requests/{review['id']}/resolve",
        json={"outcome": "upheld", "response": RESPONSE},
    )
    assert done.status_code == 200 and done.json()["status"] == "resolved"
    shown = status(rejected)["review"]
    assert shown["status"] == "resolved" and shown["outcome"] == "upheld"
    assert shown["response"] == RESPONSE and shown["can_request"] is False
    assert stage_of(rejected["application"]) == "rejected"
    assert attention(client, rejected) == []
    assert "review_resolved" in audit_actions(rejected["application"])
    again = client.post(
        f"/api/review-requests/{review['id']}/resolve",
        json={"outcome": "changed", "response": RESPONSE},
    )
    assert again.status_code == 409
    assert ask(rejected).status_code == 409  # once per application, resolved or not


def test_changing_the_outcome_reopens_the_application_for_a_new_decision(client, rejected):
    ask(rejected)
    review = next(
        r
        for r in client.get("/api/review-requests").json()
        if r["application_id"] == rejected["application"]
    )
    done = client.post(
        f"/api/review-requests/{review['id']}/resolve",
        json={"outcome": "changed", "response": "We re-read the interviews and will decide again."},
    )
    assert done.status_code == 200
    assert stage_of(rejected["application"]) == "interviewed"
    shown = status(rejected)["review"]
    assert shown["outcome"] == "changed" and "decide again" in shown["response"]
    assert "stage_changed" in audit_actions(rejected["application"])
    # the normal flow: a new decision, this time an offer that an admin approves
    offer = client.post(
        f"/api/applications/{rejected['application']}/decisions",
        json={
            "outcome": "offer",
            "reason": "Against the panel: the review found strong evidence the panel missed.",
            "confirm_against_panel": True,
        },
    )
    assert offer.status_code == 201 and stage_of(rejected["application"]) == "decision_pending"


def test_a_rejection_at_shortlisting_can_be_reviewed_and_reopens_to_screened(client):
    job_case = seed_interviewed(client)
    application = seed_assessed(job_case["job"], "Pat Candidate", [3, 3, 3, 3], stage="screened")
    token = give_token(application)
    login_as(client, role="recruiter")
    assert client.post(
        f"/api/applications/{application}/reject", json={"reason": "Does not meet the must-have."}
    ).status_code in (200, 201, 202)
    case = {"application": application, "token": token}
    assert stage_of(application) == "rejected"
    assert ask(case, "Please check my certificates.").status_code == 201
    review = next(
        r for r in client.get("/api/review-requests").json() if r["application_id"] == application
    )
    client.post(
        f"/api/review-requests/{review['id']}/resolve",
        json={"outcome": "changed", "response": "We found the certificates and will look again."},
    )
    assert stage_of(application) == "screened"


def test_a_hired_or_declined_candidate_is_not_offered_a_review(client):
    case = seed_interviewed(client, stage="hired")
    case["token"] = give_token(case["application"])
    assert status(case)["review"]["can_request"] is False
    assert ask(case).status_code == 409
