"""Shared test helpers."""

from datetime import UTC, datetime

from agents.rubric.fallback import fallback_rubric
from backend.app import auth
from backend.app.db import SessionLocal
from backend.app.models import (
    QueueJob,
    QueueKind,
    QueueStatus,
    Rubric,
    RubricSource,
    RubricStatus,
    User,
    UserRole,
    UserSession,
)

TEST_PASSWORD = "correct horse battery"
DEFAULT_ADMIN_EMAIL = "test.admin@example.com"


def make_user(
    role: str = "recruiter",
    email: str | None = None,
    name: str | None = None,
    password: str = TEST_PASSWORD,
    active: bool = True,
    must_change_password: bool = False,
) -> dict:
    """Create a user. Returns {"id", "email", "name", "role", "password"}."""
    import uuid

    email = (email or f"{role}.{uuid.uuid4().hex[:8]}@example.com").lower()
    name = name or f"{role.title()} {email.split('@')[0][-4:]}"
    with SessionLocal() as db:
        user = User(
            email=email,
            full_name=name,
            role=UserRole(role),
            password_hash=auth.hash_password(password),
            is_active=active,
            must_change_password=must_change_password,
        )
        db.add(user)
        db.commit()
        return {
            "id": user.id,
            "email": user.email,
            "name": name,
            "role": role,
            "password": password,
        }


def assign_interviewer(job_id: int, user_id: int) -> None:
    """Assign an interviewer to a job directly in the database."""
    from backend.app.models import JobInterviewer

    with SessionLocal() as db:
        db.add(JobInterviewer(job_id=job_id, user_id=user_id, assigned_by="Test"))
        db.commit()


def assigned_interviewer(job_id: int, **kwargs) -> dict:
    """A new interviewer, assigned to the job."""
    user = make_user("interviewer", **kwargs)
    assign_interviewer(job_id, user["id"])
    return user


def application_job(application_id: int) -> int:
    from backend.app.models import Application

    with SessionLocal() as db:
        return db.get(Application, application_id).job_id


def default_admin_id() -> int:
    with SessionLocal() as db:
        user = db.query(User).filter_by(email=DEFAULT_ADMIN_EMAIL).first()
        if user is not None:
            return user.id
    return make_user("admin", DEFAULT_ADMIN_EMAIL, "Test Admin")["id"]


def start_session(user_id: int) -> str:
    with SessionLocal() as db:
        token = auth.create_session(db, db.get(User, user_id), "pytest")
        db.commit()
        return token


def clear_sessions() -> None:
    with SessionLocal() as db:
        db.query(UserSession).delete()
        db.commit()


def login_as(client, user: dict | None = None, role: str = "recruiter") -> dict:
    """Switch the client to a user (a new one of this role if none is given), without going
    through the login form."""
    user = user or make_user(role)
    token = start_session(user["id"])
    client.cookies.clear()
    client.cookies.set(auth.SESSION_COOKIE, token)
    client.cookies.set(auth.CSRF_COOKIE, auth.csrf_token_for(token))
    return user


def open_job(client, job_id: int) -> None:
    """Give the job an approved rubric, then publish it through the API."""
    draft = fallback_rubric("Role", "Python and SQL experience.")
    with SessionLocal() as db:
        db.add(
            Rubric(
                job_id=job_id,
                version=1,
                status=RubricStatus.approved,
                source=RubricSource.fallback,
                dimensions=[d.model_dump() for d in draft.dimensions],
                approved_by="Sam",
                approved_at=datetime.now(UTC).replace(tzinfo=None),
            )
        )
        db.commit()
    published = client.post(f"/api/jobs/{job_id}/publish")
    assert published.status_code == 200, published.text


def new_open_job(client, **fields) -> int:
    payload = {"title": "Lecturer", "description": "Teach.", **fields}
    job_id = client.post("/api/jobs", json=payload).json()["id"]
    open_job(client, job_id)
    return job_id


# key, weight, must_have: the rubric the seeded assessments below are scored against
SEED_DIMENSIONS = [
    ("python", 0.4, True),
    ("sql", 0.3, False),
    ("git", 0.2, False),
    ("talk", 0.1, False),
]


def seed_assessed(
    job_id: int,
    name: str,
    levels: list[int | None],
    confidence: float = 0.8,
    flags: list[dict] | None = None,
    stage: str = "screened",
) -> int:
    """Insert an application with a finished assessment, bypassing the model. Returns its id."""
    from backend.app.models import (
        Application,
        ApplicationStage,
        Assessment,
        AssessmentStatus,
        Candidate,
        DimensionScore,
    )

    total = sum(w for _, w, _ in SEED_DIMENSIONS)
    scored = sum(w for (_, w, _), lv in zip(SEED_DIMENSIONS, levels, strict=True) if lv)
    points = sum(w * (lv or 0) for (_, w, _), lv in zip(SEED_DIMENSIONS, levels, strict=True))
    with SessionLocal() as db:
        rubric = db.query(Rubric).filter(Rubric.job_id == job_id).first()
        candidate = Candidate(name=name, email=f"{name.lower().replace(' ', '.')}@example.com")
        db.add(candidate)
        db.flush()
        application = Application(
            job_id=job_id,
            candidate_id=candidate.id,
            cv_path="x.pdf",
            consent_given=True,
            stage=ApplicationStage(stage),
        )
        db.add(application)
        db.flush()
        db.add(
            Assessment(
                application_id=application.id,
                status=AssessmentStatus.done,
                rubric_id=rubric.id,
                rubric_version=rubric.version,
                mode="hybrid",
                fit_adjusted=round(points / total / 5 * 100, 1),
                overall_fit=None,
                coverage=round(scored / total, 3),
                flags=flags or [],
            )
        )
        for (key, weight, must), level in zip(SEED_DIMENSIONS, levels, strict=True):
            db.add(
                DimensionScore(
                    application_id=application.id,
                    rubric_id=rubric.id,
                    dimension=key,
                    name=key.title(),
                    weight=weight,
                    must_have=must,
                    level=level,
                    confidence=None if level is None else confidence,
                    citations=[] if level is None else [f"exp-{key}"],
                )
            )
        db.commit()
        return application.id


def seed_rubric_dimensions() -> list[dict]:
    """A rubric whose keys are those of SEED_DIMENSIONS, so seeded scores line up with it."""
    names = {"python": "Python", "sql": "SQL", "git": "Git", "talk": "Communication"}
    sources = {"talk": ["cv", "interview"], "git": ["cv", "code_repos", "interview"]}
    return [
        {
            "key": key,
            "name": names[key],
            "description": f"{names[key]} in real work.",
            "weight": weight,
            "must_have": must,
            "evidence_sources": sources.get(key, ["cv"]),
            "anchors": [
                {"level": level, "description": f"{names[key]} at level {level}."}
                for level in range(1, 6)
            ],
        }
        for key, weight, must in SEED_DIMENSIONS
    ]


def new_interview_job(client, title: str = "Backend engineer") -> int:
    """An open job with an approved rubric that matches the seeded assessments."""
    job_id = client.post("/api/jobs", json={"title": title, "description": "Build APIs."}).json()[
        "id"
    ]
    with SessionLocal() as db:
        db.add(
            Rubric(
                job_id=job_id,
                version=1,
                status=RubricStatus.approved,
                source=RubricSource.manual,
                dimensions=seed_rubric_dimensions(),
                approved_by="Sam",
                approved_at=datetime.now(UTC).replace(tzinfo=None),
            )
        )
        db.commit()
    assert client.post(f"/api/jobs/{job_id}/publish").status_code == 200
    return job_id


def add_stage(
    job_id: int,
    interviewer_ids: list[int],
    name: str = "Technical",
    keys: tuple[str, ...] = ("python", "sql"),
    minutes: int = 60,
    position: int = 1,
) -> int:
    """An interview stage, straight into the database. The interviewers must be assigned."""
    from backend.app.models import InterviewStage, InterviewStageInterviewer

    with SessionLocal() as db:
        stage = InterviewStage(
            job_id=job_id,
            name=name,
            position=position,
            duration_minutes=minutes,
            dimension_keys=list(keys),
        )
        stage.interviewer_links = [InterviewStageInterviewer(user_id=i) for i in interviewer_ids]
        db.add(stage)
        db.commit()
        return stage.id


def invite_direct(application_id: int, stage_id: int) -> int:
    """An invitation without a kit, straight into the database."""
    from backend.app.models import InterviewInvitation

    with SessionLocal() as db:
        invitation = InterviewInvitation(
            application_id=application_id,
            stage_id=stage_id,
            invited_by="Test",
            candidate_reschedules=0,
        )
        db.add(invitation)
        db.commit()
        return invitation.id


def interrupt_job(kind: str, target_id: int, attempts: int = 2) -> None:
    """Make the queued job of this kind and target look like a server stop left it running."""
    with SessionLocal() as db:
        job = (
            db.query(QueueJob)
            .filter_by(kind=QueueKind(kind), target_id=target_id)
            .order_by(QueueJob.id.desc())
            .first()
        )
        assert job is not None, f"no {kind} job for {target_id}"
        job.status = QueueStatus.running
        job.attempts = attempts
        db.commit()


def run_queue(*jobs: tuple[str, int]) -> int:
    """Add the given (kind, target) jobs and run the queue, follow-ups included, until it is
    empty. Returns how many jobs ran."""
    from backend.app import queue_service
    from backend.app.handlers import HANDLERS
    from backend.app.worker import JobRunner

    with SessionLocal() as db:
        for kind, target in jobs:
            queue_service.enqueue(db, kind, target)
        db.commit()
    return JobRunner(tuple(QueueKind), HANDLERS, name="test").drain()


def seed_interviewed(
    client,
    name: str = "Kim Candidate",
    cv: list[int | None] | None = None,
    cards: list[dict] | None = None,
    flags: list[dict] | None = None,
    stage: str = "interviewed",
) -> dict:
    """A candidate who has been interviewed: an open job with an approved rubric, a Technical
    stage (python, sql) with a panel of two, a booking, and the panel's submitted scorecards, all
    written straight into the database.

    `cards` is one dict per panelist, {"python": (level, notes), "sql": (level, notes),
    "recommendation": "yes", "summary": "..."}; the default is two positive scorecards."""
    from datetime import timedelta

    from backend.app.models import (
        BookingStatus,
        InterviewBooking,
        InterviewSlot,
        Scorecard,
        ScorecardStatus,
    )

    job = new_interview_job(client)
    ira = assigned_interviewer(job, name="Ira Panel")
    omar = assigned_interviewer(job, name="Omar Panel")
    stage_id = add_stage(job, [ira["id"], omar["id"]], keys=("python", "sql"))
    application = seed_assessed(job, name, cv or [4, 2, 3, 3], flags=flags, stage=stage)
    invitation = invite_direct(application, stage_id)
    panel = [ira, omar]
    cards = cards or [
        {"python": (4, "Clear."), "sql": (3, ""), "recommendation": "yes"},
        {"python": (4, "Solid."), "sql": (4, ""), "recommendation": "yes"},
    ]
    start = datetime(2026, 11, 12, 10, 0)
    with SessionLocal() as db:
        slot = InterviewSlot(
            stage_id=stage_id,
            interviewer_id=ira["id"],
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )
        db.add(slot)
        db.flush()
        booking = InterviewBooking(
            application_id=application,
            stage_id=stage_id,
            invitation_id=invitation,
            slot_id=slot.id,
            active_slot_id=slot.id,
            active_key=f"{application}-{stage_id}",
            status=BookingStatus.booked,
            panel_ids=[p["id"] for p in panel],
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            booked_by="candidate",
            created_at=start - timedelta(days=2),
        )
        db.add(booking)
        db.flush()
        for person, spec in zip(panel, cards, strict=False):
            ratings = {
                key: {
                    "level": spec[key][0],
                    "not_assessed": spec[key][0] is None,
                    "notes": spec[key][1] if len(spec[key]) > 1 else "",
                }
                for key in ("python", "sql")
                if key in spec
            }
            db.add(
                Scorecard(
                    booking_id=booking.id,
                    application_id=application,
                    stage_id=stage_id,
                    interviewer_id=person["id"],
                    status=ScorecardStatus.submitted,
                    ratings=ratings,
                    recommendation=spec.get("recommendation", "yes"),
                    summary=spec.get("summary", "Good."),
                    lint_warnings=spec.get("lint_warnings", []),
                    created_at=start,
                    updated_at=start,
                    submitted_at=start + timedelta(hours=2),
                )
            )
        db.commit()
        booking_id = booking.id
    return {
        "job": job,
        "stage": stage_id,
        "ira": ira,
        "omar": omar,
        "application": application,
        "booking": booking_id,
        "invitation": invitation,
    }


def stage_of(application_id: int) -> str:
    from backend.app.models import Application

    with SessionLocal() as db:
        return db.get(Application, application_id).stage.value


def audit_actions(application_id: int) -> list[str]:
    from backend.app.models import AuditLog

    with SessionLocal() as db:
        return [
            e.action
            for e in db.query(AuditLog)
            .filter_by(entity_type="application", entity_id=application_id)
            .order_by(AuditLog.id)
        ]
