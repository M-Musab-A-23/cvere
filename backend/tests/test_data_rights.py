"""The candidate's data rights through the status link: a copy of their data, and deleting their
application (withdrawn before a final decision, anonymised after it)."""

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import retention_service
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import (
    Application,
    AuditLog,
    BookingStatus,
    CandidateFeedback,
    Decision,
    InterviewBooking,
    Offer,
    OfferStatus,
    QueueJob,
    QueueKind,
    QueueStatus,
)
from backend.tests.test_retention import EMAIL, GITHUB, NAME, PH, PHONE, close_job, full_application
from backend.tests.test_retention import folders as folders  # noqa: F401  (fixture)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def visitor():
    client = TestClient(app)
    client.cookies.clear()
    return client


def base(token: str) -> str:
    return f"/api/public/applications/status/{token}"


def export(token: str, confirm: bool = True):
    return visitor().post(f"{base(token)}/export", json={"confirm": confirm})


def delete(token: str, confirm: bool = True):
    return visitor().post(f"{base(token)}/delete", json={"confirm": confirm})


def actions(app_id: int) -> list[tuple[str, str]]:
    with SessionLocal() as db:
        return [
            (e.action, e.actor)
            for e in db.query(AuditLog)
            .filter_by(entity_type="application", entity_id=app_id)
            .order_by(AuditLog.id)
        ]


def set_stage(app_id: int, stage: str) -> None:
    with SessionLocal() as db:
        db.get(Application, app_id).stage = stage
        db.commit()


# ---------- the export ----------
def test_the_export_needs_a_confirmation_and_a_valid_link(client, folders):
    full_application(client, folders, token="tok-x1")
    assert export("tok-x1", confirm=False).status_code == 422
    assert export("nope").status_code == 404


def test_the_export_holds_everything_stored_about_the_application(client, folders):
    case = full_application(client, folders, token="tok-x2")
    response = export("tok-x2")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["content-disposition"] == (
        f'attachment; filename="CV-{case["application"]:06d}.json"'
    )
    data = json.loads(response.text)
    assert set(data) == {
        "format",
        "version",
        "generated_at",
        "reference",
        "application",
        "submitted",
        "parsed_profile",
        "cv_text",
        "claims",
        "verification",
        "interviews",
        "decisions_shown_to_you",
        "self_identification",
        "retention",
        "not_included",
    }
    assert data["submitted"]["name"] == NAME and data["submitted"]["email"] == EMAIL
    assert data["submitted"]["phone"] == PHONE
    assert data["submitted"]["links"] == [{"url": GITHUB, "kind": "code_repository"}]
    assert data["submitted"]["cv_file"]["stored"] is True
    assert len(data["submitted"]["cv_file"]["sha256"]) == 64
    assert data["application"]["status"] == "Decision made"
    assert data["parsed_profile"]["experience"] == [{"title": "Engineer", "organization": "Acme"}]
    assert data["cv_text"].startswith(NAME)
    [claim] = data["claims"]
    assert claim["claim"] == "Built the payments API at Acme" and claim["verdict"] == "supported"
    assert claim["checks"][0]["verifier"] == "github_repo"
    assert claim["checks"][0]["evidence"][0]["url"] == f"{GITHUB}/payments"
    assert data["verification"]["mode"] == "online"
    [interview] = data["interviews"]
    assert set(interview) == {"stage", "duration_minutes", "status", "starts_at", "ends_at"}
    shown = data["decisions_shown_to_you"]
    assert shown["feedback"] == {"strengths": ["Clear code."], "development": ["More SQL."]}
    assert shown["review"]["message"] == "Please look at my SQL project."
    assert shown["offer"]["status"] == "expired"
    assert data["self_identification"]["gender"] == "woman"
    assert data["retention"]["retention_days"] == 180


def test_the_export_leaves_out_notes_other_people_interviewers_and_scores(client, folders):
    case = full_application(client, folders, token="tok-x3")
    other = full_application(client, folders, token="tok-x3-other")
    with SessionLocal() as db:
        db.get(Application, other["application"]).candidate.name = "Someone Else Entirely"
        db.commit()
    text = export("tok-x3").text
    data = json.loads(text)
    for hidden in (
        "Strong.",  # the internal note
        "Someone Else Entirely",  # another candidate
        "Ira Panel",  # interviewers
        "Omar Panel",
        "Mixed.",  # a scorecard summary
        "explained the code well",  # scorecard notes
        "SQL depth below the bar",  # the internal reason of the decision
        "combined_level",
        "fit_adjusted",
        "panel_ids",
        case["staff"]["name"],
    ):
        assert hidden not in text, hidden
    whats = [item["what"] for item in data["not_included"]]
    assert "Internal notes written by the hiring team" in whats
    assert "Other candidates" in whats
    assert "Interviewer identities and scores" in whats
    assert all(item["why"] for item in data["not_included"])


def test_the_export_is_audited_as_the_candidates_action(client, folders):
    case = full_application(client, folders, token="tok-x4")
    export("tok-x4")
    assert ("candidate_exported_data", "candidate") in actions(case["application"])


# ---------- deleting ----------
def test_deleting_needs_a_confirmation(client, folders):
    case = full_application(client, folders, stage="interviewed", token="tok-d0")
    response = delete("tok-d0", confirm=False)
    assert response.status_code == 422
    with SessionLocal() as db:
        assert db.get(Application, case["application"]).anonymised_at is None


def test_deleting_before_a_decision_withdraws_and_anonymises(client, folders):
    case = full_application(client, folders, stage="interviewed", token="tok-d1")
    app_id = case["application"]
    with SessionLocal() as db:
        for table in (Offer, CandidateFeedback, Decision):  # no decision yet
            db.query(table).filter_by(application_id=app_id).delete()
        db.add(QueueJob(kind=QueueKind.assess, target_id=app_id, status=QueueStatus.queued))
        db.commit()

    response = delete("tok-d1")
    assert response.status_code == 200, response.text
    assert response.json()["outcome"] == "withdrawn"
    assert "withdrawn" in response.json()["message"]

    with SessionLocal() as db:
        application = db.get(Application, app_id)
        assert application.stage.value == "withdrawn"
        assert application.anonymised_reason == "candidate"
        assert application.candidate.name == PH
        booking = db.get(InterviewBooking, case["booking"])
        assert booking.status == BookingStatus.cancelled and booking.active_slot_id is None
        assess = db.query(QueueJob).filter_by(kind=QueueKind.assess, target_id=app_id).one()
        assert assess.status == QueueStatus.cancelled
    assert not case["cv"].exists()
    logged = actions(app_id)
    assert ("interview_cancelled", "candidate") in logged
    assert ("stage_changed", "candidate") in logged
    assert ("candidate_deleted_application", "candidate") in logged
    assert ("application_anonymised", "candidate") in logged
    assert visitor().get(base("tok-d1")).status_code == 404


def ranked(client, job_id: int) -> list[int]:
    return [
        c["application_id"] for c in client.get(f"/api/jobs/{job_id}/ranking").json()["candidates"]
    ]


def test_a_withdrawn_candidate_leaves_the_ranking(client, folders):
    case = full_application(client, folders, stage="screened", token="tok-d2")
    client.post(f"/api/jobs/{case['job']}/ranking/refresh")
    assert case["application"] in ranked(client, case["job"])
    assert delete("tok-d2").json()["outcome"] == "withdrawn"
    assert case["application"] not in ranked(client, case["job"])  # ranked again on its own


def test_deleting_after_a_decision_anonymises_and_keeps_the_decision(client, folders):
    case = full_application(client, folders, stage="rejected", token="tok-d3")
    app_id = case["application"]
    response = delete("tok-d3")
    assert response.status_code == 200
    assert response.json()["outcome"] == "anonymised"
    with SessionLocal() as db:
        application = db.get(Application, app_id)
        assert application.stage.value == "rejected"  # the decision stays
        assert application.anonymised_reason == "candidate"
        assert application.candidate.email == PH and application.phone == PH
        decision = db.query(Decision).filter_by(application_id=app_id).one()
        assert decision.outcome.value == "reject"
        assert decision.proposed_by == case["staff"]["name"]
    assert ("candidate_deleted_application", "candidate") in actions(app_id)
    assert delete("tok-d3").status_code == 404  # the link no longer works
    texts = [e["text"] for e in client.get(f"/api/applications/{app_id}/timeline").json()]
    assert "The candidate deleted their personal data" in texts
    assert "Personal data removed because the candidate asked" in texts


def test_deleting_with_an_open_offer_declines_it_first(client, folders):
    case = full_application(client, folders, stage="offered", token="tok-d4")
    app_id = case["application"]
    with SessionLocal() as db:
        offer = db.query(Offer).filter_by(application_id=app_id).one()
        offer.status = OfferStatus.sent
        offer.response_deadline = retention_service.now() + timedelta(days=5)
        db.commit()
    assert delete("tok-d4").json()["outcome"] == "anonymised"
    with SessionLocal() as db:
        assert db.query(Offer).filter_by(application_id=app_id).one().status.value == "declined"
        assert db.get(Application, app_id).stage.value == "offer_declined"
    assert not case["letter"].exists()


def test_a_hired_candidate_cannot_delete_from_the_status_page(client, folders):
    case = full_application(client, folders, stage="hired", token="tok-d5")
    response = delete("tok-d5")
    assert response.status_code == 409
    assert "administrator archives it" in response.json()["detail"]
    with SessionLocal() as db:
        assert db.get(Application, case["application"]).anonymised_at is None
    assert case["cv"].exists()


# ---------- what the status page says ----------
def test_the_status_page_states_the_retention_period(client, folders):
    case = full_application(client, folders, stage="screened", token="tok-s1")
    notice = visitor().get(base("tok-s1")).json()["retention"]
    assert notice["removal_date"] is None and notice["can_delete"] is True
    assert notice["delete_effect"] == "withdraw"
    assert "180 days after this job closes" in notice["text"]

    close_job(case["job"], days_ago=10)
    notice = visitor().get(base("tok-s1")).json()["retention"]
    assert notice["removal_date"] is not None
    assert (
        "This job has closed" in notice["text"]
        and "180 days after the job closed" in (notice["text"])
    )

    set_stage(case["application"], "rejected")
    assert visitor().get(base("tok-s1")).json()["retention"]["delete_effect"] == "anonymise"

    set_stage(case["application"], "hired")
    notice = visitor().get(base("tok-s1")).json()["retention"]
    assert notice["can_delete"] is False and "employment records" in notice["text"]
