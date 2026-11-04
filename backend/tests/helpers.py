"""Shared test helpers."""

from datetime import UTC, datetime

from agents.rubric.fallback import fallback_rubric
from backend.app.db import SessionLocal
from backend.app.models import QueueJob, QueueKind, QueueStatus, Rubric, RubricSource, RubricStatus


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
