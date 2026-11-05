"""The G2 demo seed (scripts/seed_demo.py), on a throwaway SQLite database of its own.

The API checks point the app's database dependency at that database, log in as the demo users
and load the pages the demo walks through: rankings, decision packets, kits, the dashboard, the
interviewer's list and the candidates' status pages."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app import auth, llm
from backend.app.config import settings
from backend.app.db import get_db
from backend.app.main import app
from backend.app.migrate import upgrade_to_head
from backend.app.models import (
    Application,
    ApplicationStage,
    AssessmentStatus,
    BookingStatus,
    CandidateFeedback,
    Decision,
    DecisionStatus,
    DemographicResponse,
    DimensionScore,
    EvidenceRecord,
    FeedbackStatus,
    InterviewBooking,
    InterviewKit,
    Job,
    KitStatus,
    Offer,
    OfferStatus,
    QueueJob,
    QueueStatus,
    RankingSnapshot,
    ReviewRequest,
    ReviewStatus,
    Rubric,
    RubricStatus,
    Scorecard,
    ScorecardStatus,
    ShortlistDecision,
    User,
    VerificationStatus,
)
from scripts import demo_data as data
from scripts import seed_demo as demo

EXPECTED_STAGES = {
    "backend": {
        "hired": 1,
        "decision_pending": 1,
        "rejected": 3,
        "interviewed": 1,
        "interview_scheduled": 1,
        "shortlisted": 1,
        "screened": 2,
    },
    "analyst": {
        "rejected": 2,
        "interview_scheduled": 2,
        "on_hold": 1,
        "shortlisted": 1,
        "screened": 2,
    },
    "frontend": {"rejected": 2, "interview_scheduled": 1, "shortlisted": 1, "screened": 3},
}
STAGE_OF_STORY = {
    "screened": "screened",
    "shortlist_reject": "rejected",
    "shortlisted": "shortlisted",
    "invited": "shortlisted",
    "upcoming": "interview_scheduled",
    "interviewed": "interviewed",
    "hold": "on_hold",
    "rejected": "rejected",
    "offer_pending": "decision_pending",
    "hired": "hired",
}


def _migrated(path):
    engine = create_engine(f"sqlite:///{path}")
    upgrade_to_head(engine)
    return engine


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """The demo, seeded once for the module. Model calls are counted (there must be none)."""
    folder = tmp_path_factory.mktemp("demo")
    engine = _migrated(folder / "demo.db")
    calls = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(settings, "upload_dir", str(folder / "uploads"))
        patch.setattr(settings, "offer_dir", str(folder / "offers"))
        patch.setattr(llm, "generate_json", lambda *a, **k: calls.append(a) or "{}")
        make = sessionmaker(bind=engine, autoflush=False)
        with make() as db:
            result = demo.seed(db)
            db.commit()
        yield {"engine": engine, "make": make, "result": result, "calls": calls, "dir": folder}
    engine.dispose()


@pytest.fixture
def db(world):
    with world["make"]() as session:
        yield session


def _app(db, code: str) -> Application:
    person = next(p for p in data.PEOPLE if p.code == code)
    return db.scalars(
        select(Application)
        .join(Application.candidate)
        .where(Application.candidate.has(email=person.email))
    ).one()


# ---------- what was written ----------
def test_the_seed_writes_three_jobs_and_25_candidates_without_calling_the_model(world, db):
    assert world["result"]["created"]
    assert world["calls"] == []
    assert db.query(Job).count() == 3
    assert db.query(Application).count() == len(data.PEOPLE) == 25
    assert db.scalars(select(QueueJob).where(QueueJob.status == QueueStatus.queued)).all() == []


def test_counts_per_stage_per_job(world, db):
    for key, expected in EXPECTED_STAGES.items():
        assert world["result"]["jobs"][key]["stages"] == expected, key


def test_every_application_is_in_a_valid_stage_for_its_story(db):
    valid = {s.value for s in ApplicationStage} - {"decided", "applied"}
    for person in data.PEOPLE:
        application = _app(db, person.code)
        assert application.stage.value in valid
        assert application.stage.value == STAGE_OF_STORY[person.story], person.code


def test_every_application_was_parsed_verified_and_assessed_with_cited_levels(db):
    for application in db.query(Application):
        assert application.profile.data["parse_status"] == "parsed"
        assert application.verification.status == VerificationStatus.done
        assert application.assessment.status == AssessmentStatus.done
        assert demo.SYNTHETIC_NOTE in application.assessment.notes
        claims = {
            e.claim_id
            for e in db.scalars(
                select(EvidenceRecord).where(EvidenceRecord.application_id == application.id)
            )
        }
        scores = db.scalars(
            select(DimensionScore).where(DimensionScore.application_id == application.id)
        ).all()
        assert len(scores) == 5
        for score in scores:
            if score.level is not None:
                assert score.citations and set(score.citations) <= claims
                assert 0 < score.confidence <= 1


def test_the_flags_the_demo_points_out(db):
    def flags(code):
        return {f["type"] for f in _app(db, code).assessment.flags}

    assert "ownership_check" in flags("B5")
    assert "contradicted_claim" in flags("B10")
    assert "must_have_gap" in flags("B7")
    gap = next(f for f in _app(db, "F4").assessment.flags if f["type"] == "must_have_gap")
    assert "level 1" in gap["detail"]
    assert flags("B1") == set()  # the strongest candidate has nothing to check


def test_rubrics_are_approved_with_five_anchors_and_no_lint_warnings(db):
    rubrics = db.query(Rubric).all()
    assert len(rubrics) == 3
    for rubric in rubrics:
        assert rubric.status == RubricStatus.approved and rubric.approved_by
        assert rubric.warnings == []
        assert abs(sum(d["weight"] for d in rubric.dimensions) - 1) < 0.01
        for dimension in rubric.dimensions:
            assert [a["level"] for a in dimension["anchors"]] == [1, 2, 3, 4, 5]


def test_rankings_and_shortlist_decisions_with_reasons(db):
    assert db.query(RankingSnapshot).count() == 3
    decisions = db.query(ShortlistDecision).all()
    shortlisted = [p for p in data.PEOPLE if p.story not in ("screened", "shortlist_reject")]
    rejected = [p for p in data.PEOPLE if p.story == "shortlist_reject"]
    assert len(decisions) == len(shortlisted) + len(rejected) == 18
    assert all(d.reason and d.snapshot_id for d in decisions)
    assert sum(d.decision == "reject" for d in decisions) == 4


def test_interviews_kits_bookings_and_scorecards(db):
    now = auth.now()
    kits = db.query(InterviewKit).all()
    assert len(kits) == 13 and all(k.status == KitStatus.ready for k in kits)
    assert all(k.source == "fallback" and k.assessment_id for k in kits)
    bookings = db.query(InterviewBooking).all()
    assert all(b.status == BookingStatus.booked for b in bookings)
    upcoming = [b for b in bookings if b.starts_at > now]
    assert len(upcoming) == 4
    assert all(b.starts_at < now + timedelta(days=8) for b in upcoming)
    past = [b for b in bookings if b.starts_at < now]
    assert len(past) == 7
    cards = db.query(Scorecard).all()
    assert len(cards) == 14 and all(c.status == ScorecardStatus.submitted for c in cards)
    assert all(c.kit_id and c.lint_warnings == [] for c in cards)
    split = {c.recommendation for c in cards if c.application_id == _app(db, "B4").id}
    assert split == {"strong_yes", "no"}


def test_decisions_offers_feedback_review_and_self_identification(db):
    hired = _app(db, "B1")
    offer = db.scalars(select(Offer).where(Offer.application_id == hired.id)).one()
    assert offer.status == OfferStatus.accepted
    pending = db.scalars(select(Decision).where(Decision.status == DecisionStatus.proposed)).all()
    assert [d.application_id for d in pending] == [_app(db, "B2").id]
    assert pending[0].proposed_by == "Mehwish Rauf"  # so the admin can approve it
    feedback = db.query(CandidateFeedback).all()
    assert len(feedback) == 3 and all(f.status == FeedbackStatus.approved for f in feedback)
    written = {t for texts in data.FEEDBACK.values() for t in texts.values()}
    for row in feedback:
        assert row.edited and {i["text"] for i in row.strengths + row.development} <= written
    reviews = db.query(ReviewRequest).all()
    assert len(reviews) == 1 and reviews[0].status == ReviewStatus.open
    assert reviews[0].application_id == _app(db, "B3").id
    answered = sum(p.self_id is not None for p in data.PEOPLE)
    assert db.query(DemographicResponse).count() == answered == 22


def test_everything_is_marked_synthetic(world, db):
    for job in db.query(Job):
        assert job.description.startswith(data.MARKER) and demo.is_demo_job(job)
        assert "(synthetic demo)" in job.department
    for application in db.query(Application):
        assert application.candidate.email.endswith("@example.invalid")
        assert application.consent_version == "synthetic"
        assert application.cv_path.startswith(str(world["dir"]))
        with open(application.cv_path, "rb") as cv:
            assert cv.read(5) == b"%PDF-"
        assert application.profile.data["raw_text"].startswith(demo.CV_BANNER)
    assert all(u.email.endswith("@demo.cvere.invalid") for u in db.query(User))


def test_the_credentials_hold_every_login_and_status_link(world):
    text = demo.credentials_text(world["result"], "sqlite:///demo.db")
    for user in world["result"]["users"]:
        assert user["email"] in text and user["password"] in text
    assert text.count("/status/") == 25


# ---------- running it ----------
def test_seeding_twice_writes_nothing_the_second_time(world, db):
    again = demo.seed(db)
    assert again == {"created": False, "job_ids": world["result"]["job_ids"]}


def test_the_guard_refuses_a_database_with_real_jobs_unless_forced(tmp_path):
    engine = _migrated(tmp_path / "other.db")
    with sessionmaker(bind=engine)() as db:
        assert demo.guard(db, force=False) is None
        db.add(Job(title="Real job", description="Real."))
        db.commit()
        assert "not synthetic demo jobs" in demo.guard(db, force=False)
        assert demo.guard(db, force=True) is None
    engine.dispose()


def test_main_needs_yes_and_writes_the_credentials_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "offer_dir", str(tmp_path / "offers"))
    engine = _migrated(tmp_path / "main.db")
    engine.dispose()
    url = f"sqlite:///{tmp_path / 'main.db'}"
    credentials = tmp_path / "creds.txt"
    args = ["--database-url", url, "--credentials", str(credentials)]
    assert demo.main(args) == 2 and not credentials.exists()
    assert demo.main(["--yes", *args]) == 0
    out = capsys.readouterr().out
    assert "Junior Backend Engineer" in out and "password" not in out.lower()
    assert "admin@demo.cvere.invalid" in credentials.read_text()
    assert demo.main(["--yes", *args]) == 0
    assert "nothing was written" in capsys.readouterr().out


# ---------- through the API ----------
@pytest.fixture
def api(world):
    def override():
        session = world["make"]()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override
    client = TestClient(app)

    def login(key: str) -> TestClient:
        spec = next(u for u in data.USERS if u.key == key)
        with world["make"]() as db:
            user = db.scalars(select(User).where(User.email == spec.email)).one()
            token = auth.create_session(db, user, "pytest")
            db.commit()
        client.cookies.clear()
        client.cookies.set(auth.SESSION_COOKIE, token)
        client.cookies.set(auth.CSRF_COOKIE, auth.csrf_token_for(token))
        return client

    yield login
    app.dependency_overrides.pop(get_db, None)


def test_the_rankings_and_packets_load_through_the_api(api, world, db):
    client = api("recruiter1")
    for key, job in world["result"]["jobs"].items():
        response = client.get(f"/api/jobs/{job['job_id']}/ranking")
        assert response.status_code == 200, response.text
        body = response.json()
        assert len(body["candidates"]) == sum(EXPECTED_STAGES[key].values())
        assert body["suggested_ids"] and all(c["name"] is None for c in body["candidates"])
        assert client.get(f"/api/jobs/{job['job_id']}/board").status_code == 200
    decided = [p for p in data.PEOPLE if p.story in ("interviewed", "hold", "rejected",
                                                     "offer_pending", "hired")]  # fmt: skip
    for person in decided:
        application = _app(db, person.code)
        response = client.get(f"/api/applications/{application.id}/decision-packet")
        assert response.status_code == 200, (person.code, response.text)
        results = client.get(f"/api/applications/{application.id}/interview-results")
        assert results.status_code == 200, (person.code, results.text)
    kit = db.scalars(
        select(InterviewKit).where(InterviewKit.application_id == _app(db, "B5").id)
    ).one()
    assert client.get(f"/api/interview-kits/{kit.id}").status_code == 200
    assert client.get("/api/dashboard").status_code == 200
    assert client.get(f"/api/applications/{_app(db, 'B10').id}/assessment").status_code == 200


def test_the_admin_sees_the_pending_offer_and_the_review_request(api, db):
    client = api("admin")
    pending = client.get("/api/decisions/pending")
    assert pending.status_code == 200
    assert _app(db, "B2").id in [d["application_id"] for d in pending.json()]
    assert client.get("/api/review-requests").status_code == 200
    assert client.get("/api/fairness/summary").status_code == 200


def test_the_interviewer_sees_upcoming_interviews(api):
    client = api("interviewer1")
    response = client.get("/api/my-interviews")
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["upcoming"]) + len(body["today"]) == 4
    assert len(body["past"]) == 7 and all(
        r["scorecard_status"] == "submitted" for r in body["past"]
    )
    assert all(r["kit_ready"] for r in body["upcoming"])
    assert "Zainab" not in response.text  # blinded: interviewers see references, not names


def test_the_candidate_status_pages_load(api, world):
    client = api("admin")
    client.cookies.clear()
    links = {c["code"]: c["status_link"].rsplit("/", 1)[-1] for c in world["result"]["candidates"]}
    for code, token in links.items():
        response = client.get(f"/api/public/applications/status/{token}")
        assert response.status_code == 200, (code, response.text)
    hired = client.get(f"/api/public/applications/status/{links['B1']}").json()
    assert hired["offer"]["status"] == "accepted"
    rejected = client.get(f"/api/public/applications/status/{links['B3']}").json()
    assert rejected["feedback"] and rejected["review"]
    invited = client.get(f"/api/public/applications/status/{links['B6']}").json()
    assert invited["stage_label"] == "Interview"
