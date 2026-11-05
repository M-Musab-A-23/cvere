"""The retention sweep: what it removes, what it keeps, the dry run, and running it twice."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import retention_service
from backend.app.audit import Actor, record
from backend.app.db import SessionLocal
from backend.app.handlers import HANDLERS, _daily_jobs
from backend.app.main import app
from backend.app.models import (
    Application,
    ApplicationStage,
    Assessment,
    AuditLog,
    Candidate,
    CandidateFeedback,
    Decision,
    DecisionOutcome,
    DecisionStatus,
    DemographicResponse,
    DimensionScore,
    EvidenceRecord,
    FeedbackStatus,
    Gender,
    InterviewInvitation,
    InterviewKit,
    Job,
    JobStatus,
    KitStatus,
    Note,
    Offer,
    OfferStatus,
    Profile,
    QueueJob,
    QueueKind,
    QueueStatus,
    ReviewRequest,
    Scorecard,
    SourceType,
    Verdict,
    Verification,
    VerificationStatus,
)
from backend.app.routers.public import hash_token
from backend.app.worker import JobRunner
from backend.tests.helpers import make_user, seed_interviewed

PH = "[removed]"
NAME = "Noor Fatima Siddiqui"
EMAIL = "noor.siddiqui@example.com"
PHONE = "+92 300 1234567"
GITHUB = "https://github.com/noorsiddiqui"


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def folders(tmp_path, monkeypatch):
    uploads, offers = tmp_path / "uploads", tmp_path / "offers"
    uploads.mkdir()
    offers.mkdir()
    monkeypatch.setattr(retention_service.settings, "upload_dir", str(uploads))
    monkeypatch.setattr(retention_service.settings, "offer_dir", str(offers))
    return {"uploads": uploads, "offers": offers}


def now():
    return retention_service.now()


def close_job(job_id: int, days_ago: float) -> None:
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        job.status = JobStatus.closed
        job.closed_at = now() - timedelta(days=days_ago)
        db.commit()


def full_application(client, folders, stage: str = "rejected", token: str | None = None) -> dict:
    """An interviewed candidate with every kind of personal data CVere stores: files, profile,
    claims, verification evidence, a kit, scorecards with notes, a decision, an offer letter,
    feedback, a review request, a note, self-ID answers and audit entries."""
    case = seed_interviewed(
        client,
        name=NAME,
        cards=[
            {"python": (4, f"{NAME} explained the code well."), "recommendation": "yes"},
            {"python": (3, "Solid."), "recommendation": "no", "summary": "Mixed."},
        ],
    )
    app_id = case["application"]
    staff = make_user("recruiter", name="Sara Recruiter")
    cv = folders["uploads"] / f"cv-{app_id}.pdf"
    cv.write_bytes(b"%PDF-1.4 cv")
    letter = folders["offers"] / f"offer-{app_id}.pdf"
    letter.write_bytes(b"%PDF-1.4 letter")
    with SessionLocal() as db:
        application = db.get(Application, app_id)
        application.stage = ApplicationStage(stage)
        application.cv_path = str(cv)
        application.phone = PHONE
        application.form_links = [{"url": GITHUB, "kind": "code_repository", "source": "form"}]
        application.status_token_hash = hash_token(token or f"tok-{app_id}")
        candidate = application.candidate
        candidate.name, candidate.email = NAME, EMAIL
        db.add(
            Profile(
                application_id=app_id,
                data={
                    "name": NAME,
                    "email": EMAIL,
                    "phone": PHONE,
                    "summary": "Backend developer in Lahore.",
                    "experience": [{"title": "Engineer", "organization": "Acme"}],
                    "skills": ["python"],
                    "raw_text": f"{NAME}\n{EMAIL}\nEngineer at Acme",
                    "parse_status": "parsed",
                },
                links=[{"url": GITHUB, "kind": "code_repository", "source": "cv"}],
            )
        )
        db.add(
            EvidenceRecord(
                application_id=app_id,
                claim="Built the payments API at Acme",
                source_type=SourceType.cv_span,
                source_ref="experience[0]",
                verdict=Verdict.supported,
                confidence=0.9,
                produced_by="claims",
                claim_id="exp-python",
                section="experience",
                reason="Dates are consistent",
                verified_by=["cv_internal", "github_repo"],
                verifications=[
                    {
                        "verifier": "github_repo",
                        "verdict": "supported",
                        "reason": "Owner is noorsiddiqui",
                        "evidence": [{"url": f"{GITHUB}/payments", "snippet": "payments"}],
                    }
                ],
            )
        )
        db.add(
            Verification(
                application_id=app_id,
                status=VerificationStatus.done,
                mode="online",
                counts={"supported": 1},
                results={
                    "exp-python": [
                        {
                            "verifier": "github_repo",
                            "verdict": "supported",
                            "reason": "Owner is noorsiddiqui",
                            "evidence": [{"url": f"{GITHUB}/payments", "snippet": "x"}],
                        }
                    ]
                },
            )
        )
        assessment = application.assessment
        assessment.flags = [{"type": "ownership_check", "detail": "Check payments repo"}]
        db.add(
            InterviewKit(
                application_id=app_id,
                stage_id=case["stage"],
                version=1,
                status=KitStatus.ready,
                source="fallback",
                created_by="system",
                dimensions=[
                    {
                        "key": "python",
                        "name": "Python",
                        "anchors": [],
                        "questions": [
                            {
                                "id": "q1",
                                "text": "Tell me more about the payments API at Acme",
                                "purpose": "verify a claim",
                                "claim_id": "exp-python",
                                "claim_text": "Built the payments API at Acme",
                            }
                        ],
                    }
                ],
            )
        )
        decision = Decision(
            application_id=app_id,
            outcome=DecisionOutcome.reject,
            reason="The panel found SQL depth below the bar for this role.",
            proposed_by=staff["name"],
            proposed_by_id=staff["id"],
            proposed_at=now(),
            packet={
                "dimensions": [{"key": "python", "name": "Python", "combined_level": 3.6}],
                "brief": ["Built the payments API at Acme: supported"],
                "open_issues": [{"type": "ownership_check", "detail": "payments repo"}],
            },
            status=DecisionStatus.final,
        )
        db.add(decision)
        db.flush()
        db.add(
            Offer(
                application_id=app_id,
                decision_id=decision.id,
                job_title="Backend engineer",
                start_date=date(2027, 1, 1),
                employment_type="full time",
                response_deadline=now() - timedelta(days=200),
                status=OfferStatus.expired,
                letter_text=f"Dear {NAME}, we are pleased...",
                letter_path=str(letter),
                token_hash=hash_token(f"offer-{app_id}"),
                created_by=staff["name"],
                created_at=now() - timedelta(days=210),
            )
        )
        db.add(
            CandidateFeedback(
                application_id=app_id,
                decision_id=decision.id,
                strengths=[{"dimension_key": "python", "name": "Python", "text": "Clear code."}],
                development=[{"dimension_key": "sql", "name": "SQL", "text": "More SQL."}],
                status=FeedbackStatus.approved,
                prepared_by=staff["name"],
                prepared_at=now(),
            )
        )
        db.add(
            ReviewRequest(
                application_id=app_id, message="Please look at my SQL project.", created_at=now()
            )
        )
        db.add(Note(application_id=app_id, author_id=staff["id"], body="Strong.", created_at=now()))
        db.add(DemographicResponse(application_id=app_id, gender=Gender.woman, submitted_at=now()))
        db.get(InterviewInvitation, case["invitation"]).token_hash = hash_token(f"inv-{app_id}")
        record(
            db,
            Actor("system"),
            "verification_request",
            "application",
            app_id,
            {"domain": "api.github.com", "path": "/users/noorsiddiqui", "status": 200},
        )
        record(
            db,
            Actor(staff["name"], staff["id"], staff["email"]),
            "identity_revealed",
            "application",
            app_id,
        )
        record(
            db,
            Actor(staff["name"], staff["id"], staff["email"]),
            "shortlisted",
            "application",
            app_id,
            {"reason": f"{NAME} has the strongest Python evidence"},
        )
        db.commit()
    return {**case, "staff": staff, "cv": cv, "letter": letter}


def snapshot(app_id: int) -> dict:
    """What the sweep must keep, read straight from the database."""
    with SessionLocal() as db:
        application = db.get(Application, app_id)
        return {
            "stage": application.stage.value,
            "fit": application.assessment.fit_adjusted,
            "coverage": application.assessment.coverage,
            "levels": sorted(
                (s.dimension, s.level, s.confidence)
                for s in db.query(DimensionScore).filter_by(application_id=app_id)
            ),
            "verdicts": [
                e.verdict.value for e in db.query(EvidenceRecord).filter_by(application_id=app_id)
            ],
            "cards": sorted(
                (c.interviewer_id, c.ratings["python"]["level"], c.recommendation)
                for c in db.query(Scorecard).filter_by(application_id=app_id)
            ),
            "decisions": [
                (d.outcome.value, d.reason, d.proposed_by, d.proposed_by_id)
                for d in db.query(Decision).filter_by(application_id=app_id)
            ],
            "audit": sorted(
                (e.action, e.actor, e.actor_email)
                for e in db.query(AuditLog).filter_by(entity_type="application", entity_id=app_id)
                if e.action not in ("application_anonymised",)
            ),
        }


def sweep(**kwargs) -> dict:
    with SessionLocal() as db:
        result = retention_service.sweep(db, **kwargs)
        db.commit()
        return result


def anonymised(app_id: int) -> bool:
    with SessionLocal() as db:
        return db.get(Application, app_id).anonymised_at is not None


# ---------- the dry run ----------
def test_the_dry_run_lists_what_would_be_removed_and_changes_nothing(client, folders):
    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    before = snapshot(case["application"])

    with SessionLocal() as db:
        preview = retention_service.preview(db)
    item = next(i for i in preview["applications"] if i["application_id"] == case["application"])
    assert preview["dry_run"] is True and preview["retention_days"] == 180
    assert item["reference"] == f"CV-{case['application']:06d}"
    assert item["cv_file"] is True and item["offer_letters"] == 1
    assert item["demographics"] is True and item["notes"] == 1
    assert set(item["personal_fields"]) == {"name", "email", "phone", "links", "profile text"}
    assert NAME not in str(preview) and EMAIL not in str(preview)

    result = sweep(dry_run=True)
    assert result["dry_run"] is True and case["application"] in result["application_ids"]
    assert case["cv"].exists() and case["letter"].exists()
    assert not anonymised(case["application"])
    assert snapshot(case["application"]) == before
    with SessionLocal() as db:
        assert (
            db.query(DemographicResponse).filter_by(application_id=case["application"]).count() == 1
        )
        assert db.get(Application, case["application"]).candidate.name == NAME


def test_the_preview_writes_no_audit_entry(client, folders):
    case = full_application(client, folders)
    close_job(case["job"], days_ago=200)
    with SessionLocal() as db:
        count = db.query(AuditLog).filter_by(action="retention_sweep").count()
        retention_service.preview(db)
        db.commit()
        assert db.query(AuditLog).filter_by(action="retention_sweep").count() == count


# ---------- the real sweep ----------
def test_the_sweep_removes_the_personal_data(client, folders):
    case = full_application(client, folders)
    app_id = case["application"]
    close_job(case["job"], days_ago=181)

    result = sweep()
    assert app_id in result["application_ids"] and result["dry_run"] is False
    assert result["files_deleted"] >= 2
    assert not case["cv"].exists() and not case["letter"].exists()

    with SessionLocal() as db:
        application = db.get(Application, app_id)
        assert application.anonymised_reason == "retention"
        assert application.candidate.name == PH and application.candidate.email == PH
        assert application.phone == PH and application.cv_path == PH
        assert [link["url"] for link in application.form_links] == [PH]
        assert application.status_token_hash is None
        profile = application.profile.data
        assert profile["name"] == PH and profile["raw_text"] == PH
        assert profile["experience"] == [] and profile["skills"] == []
        assert [link["url"] for link in application.profile.links] == [PH]

        evidence = db.query(EvidenceRecord).filter_by(application_id=app_id).one()
        assert evidence.claim == PH and evidence.source_ref == PH
        assert evidence.verifications[0]["evidence"] == []
        assert evidence.verifications[0]["reason"] == PH  # it named the GitHub account
        result_ = application.verification.results["exp-python"][0]
        assert result_["evidence"] == [] and result_["verdict"] == "supported"
        assert application.assessment.flags == [{"type": "ownership_check", "detail": PH}]

        question = (
            db.query(InterviewKit)
            .filter_by(application_id=app_id)
            .one()
            .dimensions[0]["questions"][0]
        )
        assert question["text"] == PH and question["claim_text"] == PH
        assert question["purpose"] == "verify a claim" and question["claim_id"] == "exp-python"

        cards = db.query(Scorecard).filter_by(application_id=app_id).all()
        assert {c.ratings["python"]["notes"] for c in cards} <= {PH, ""}
        assert all(c.summary == PH for c in cards)

        decision = db.query(Decision).filter_by(application_id=app_id).one()
        assert decision.packet["brief"] == [] and decision.packet["open_issues"][0]["detail"] == PH
        assert decision.packet["dimensions"][0]["combined_level"] == 3.6

        offer = db.query(Offer).filter_by(application_id=app_id).one()
        assert offer.letter_text == PH and offer.token_hash is None
        assert db.get(InterviewInvitation, case["invitation"]).token_hash is None
        assert db.query(ReviewRequest).filter_by(application_id=app_id).one().message == PH
        assert db.query(Note).filter_by(application_id=app_id).one().body == PH
        assert db.query(DemographicResponse).filter_by(application_id=app_id).count() == 0

        entries = db.query(AuditLog).filter_by(entity_type="application", entity_id=app_id).all()
        text = str([e.detail for e in entries])
        for secret in (NAME, EMAIL, "noorsiddiqui"):
            assert secret not in text


def test_the_sweep_keeps_what_fairness_and_accountability_need(client, folders):
    case = full_application(client, folders)
    app_id = case["application"]
    close_job(case["job"], days_ago=181)
    before = snapshot(app_id)

    sweep()

    after = snapshot(app_id)
    assert after == before  # stage, numbers, verdicts, interview levels, decisions, audit actors
    staff = case["staff"]
    assert (
        "identity_revealed",
        staff["name"],
        staff["email"],
    ) in after["audit"]  # staff emails stay
    with SessionLocal() as db:
        feedback = db.query(CandidateFeedback).filter_by(application_id=app_id).one()
        assert feedback.strengths[0]["text"] == "Clear code."
        entry = (
            db.query(AuditLog)
            .filter_by(entity_type="application", entity_id=app_id, action="application_anonymised")
            .one()
        )
        assert entry.actor == "system" and entry.detail["reason"] == "retention"
        assert entry.detail["demographics_deleted"] is True


def test_the_sweep_is_idempotent(client, folders):
    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    first = sweep()
    assert case["application"] in first["application_ids"]
    after_first = snapshot(case["application"])

    second = sweep()
    assert second["applications"] == 0 and second["application_ids"] == []
    assert snapshot(case["application"]) == after_first
    with SessionLocal() as db:
        assert (
            db.query(AuditLog)
            .filter_by(
                entity_type="application",
                entity_id=case["application"],
                action="application_anonymised",
            )
            .count()
            == 1
        )


def test_every_sweep_writes_an_audit_summary(client, folders):
    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    sweep()
    sweep()
    sweep(dry_run=True)
    with SessionLocal() as db:
        rows = (
            db.query(AuditLog)
            .filter_by(action="retention_sweep")
            .order_by(AuditLog.id.desc())
            .limit(3)
            .all()
        )
    dry, second, first = rows
    assert dry.detail["dry_run"] is True and dry.detail["applications"] == 0
    assert second.detail["applications"] == 0
    assert case["application"] in first.detail["application_ids"]
    assert first.entity_type == "retention" and first.actor == "system"
    assert {"cutoff", "retention_days", "files_deleted", "demographics"} <= set(first.detail)
    assert NAME not in str(first.detail)


@pytest.mark.parametrize(
    "days_ago,stage,status,swept",
    [
        (181, "rejected", "closed", True),
        (181, "screened", "closed", True),  # never decided, still past the period
        (179, "rejected", "closed", False),  # within the period
        (181, "hired", "closed", False),  # kept until an admin archives it
        (None, "rejected", "open", False),  # the job is still open
    ],
)
def test_only_applications_of_jobs_closed_past_the_period_are_swept(
    client, folders, days_ago, stage, status, swept
):
    case = full_application(client, folders, stage=stage)
    if days_ago is not None:
        close_job(case["job"], days_ago)
    sweep()
    assert anonymised(case["application"]) is swept
    assert case["cv"].exists() is not swept


def test_the_period_comes_from_the_setting(client, folders, monkeypatch):
    case = full_application(client, folders)
    close_job(case["job"], days_ago=31)
    sweep()
    assert not anonymised(case["application"])
    monkeypatch.setattr(retention_service.settings, "retention_days_after_close", 30)
    sweep()
    assert anonymised(case["application"])


def test_other_applications_of_the_same_candidate_keep_their_details(client, folders):
    case = full_application(client, folders)
    other_job = full_application(client, folders)
    with SessionLocal() as db:
        first = db.get(Application, case["application"])
        second = db.get(Application, other_job["application"])
        shared = first.candidate_id
        second.candidate_id = shared
        db.commit()
    close_job(case["job"], days_ago=181)
    sweep()
    with SessionLocal() as db:
        assert db.get(Candidate, shared).name == NAME
        assert db.get(Application, other_job["application"]).candidate.email == EMAIL
        assert db.get(Application, case["application"]).candidate.name == PH


def test_the_status_link_stops_working(client, folders):
    case = full_application(client, folders, token="tok-gone")
    assert client.get("/api/public/applications/status/tok-gone").status_code == 200
    close_job(case["job"], days_ago=181)
    sweep()
    assert client.get("/api/public/applications/status/tok-gone").status_code == 404


# ---------- the queue job ----------
def test_the_daily_job_is_scheduled_and_runs_in_the_lane_without_the_model(client, folders):
    from backend.app import queue_service

    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    assert QueueKind.retention_sweep in queue_service.OTHER_LANE
    assert QueueKind.retention_sweep not in queue_service.MODEL_LANE
    with SessionLocal() as db:
        _daily_jobs(db, now())
        db.commit()
        job = db.query(QueueJob).filter_by(kind=QueueKind.retention_sweep).one()
        assert job.status == QueueStatus.queued
    assert JobRunner(queue_service.OTHER_LANE, HANDLERS, name="t").drain() >= 1
    assert anonymised(case["application"])
    with SessionLocal() as db:
        _daily_jobs(db, now())  # done within the day: not added again
        db.commit()
        assert db.query(QueueJob).filter_by(kind=QueueKind.retention_sweep).count() == 1


def test_a_queued_dry_run_changes_nothing(client, folders):
    from backend.app import queue_service

    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    with SessionLocal() as db:
        queue_service.enqueue(db, QueueKind.retention_sweep, 0, {"dry_run": True})
        db.commit()
    JobRunner((QueueKind.retention_sweep,), HANDLERS, name="t").drain()
    assert not anonymised(case["application"]) and case["cv"].exists()


def test_parse_and_assessment_jobs_of_an_anonymised_application_are_cancelled(client, folders):
    from backend.app import queue_service

    case = full_application(client, folders)
    close_job(case["job"], days_ago=181)
    sweep()
    with SessionLocal() as db:
        job = queue_service.enqueue(db, QueueKind.assess, case["application"])
        db.commit()
        job_id = job.id
    JobRunner((QueueKind.assess,), HANDLERS, name="t").drain()
    with SessionLocal() as db:
        assert db.get(QueueJob, job_id).status == QueueStatus.cancelled
        assert db.get(Application, case["application"]).assessment.fit_adjusted is not None
        assert db.query(Assessment).filter_by(application_id=case["application"]).count() == 1


def test_the_scrubber_leaves_categories_alone():
    needles = ["noor"]
    value = {
        "type": "noor",  # structural: never touched
        "detail": "anything",
        "reason": "Owner is noor",
        "level": 3,
        "items": [{"text": "free", "key": "python"}],
    }
    assert retention_service.scrub(value, needles) == {
        "type": "noor",
        "detail": PH,
        "reason": PH,
        "level": 3,
        "items": [{"text": PH, "key": "python"}],
    }
