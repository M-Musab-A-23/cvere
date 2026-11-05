"""The persistent job queue: enqueueing, claiming, and what the API shows about it.

Everything slow runs as a job in the `queue_jobs` table, taken by the workers in `worker.py`.

Priority (higher runs first, oldest first among equals): rubric and rank 30, interview_kit 25,
parse 20, verify and assess 10. A candidate's CV is acknowledged (parsed) before the slow checks
and the assessment of earlier candidates, and a recruiter waiting on a rubric or an interview kit
is not stuck behind a batch of CVs.

Two lanes, each served by one worker thread. The model lane (parse, rubric, assess,
interview_kit) is the only one that calls the model, so model calls happen strictly one at a
time. The other lane (verify, rank) never touches the model and runs beside it.

The queue position of a queued job is its place among the queued jobs of its lane: 1 is next.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .models import QueueJob, QueueKind, QueueStatus

PRIORITY = {
    QueueKind.rubric: 30,
    QueueKind.rank: 30,
    QueueKind.interview_kit: 25,
    QueueKind.parse: 20,
    QueueKind.verify: 10,
    QueueKind.assess: 10,
    QueueKind.expire_offers: 5,
    QueueKind.retention_sweep: 5,
}
MODEL_LANE = (QueueKind.parse, QueueKind.rubric, QueueKind.assess, QueueKind.interview_kit)
OTHER_LANE = (QueueKind.verify, QueueKind.rank, QueueKind.expire_offers, QueueKind.retention_sweep)
ACTIVE = (QueueStatus.queued, QueueStatus.running)
DEFAULT_MAX_ATTEMPTS = 2
INTERRUPTED = "Interrupted by server restart"


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def enqueue(
    db: Session,
    kind: QueueKind | str,
    target_id: int,
    payload: dict | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    now: datetime | None = None,
) -> QueueJob:
    """Add a job, or return the one already queued or running for the same (kind, target).

    The caller commits, and then wakes the workers (`worker.wake_workers()`)."""
    kind = QueueKind(kind)
    existing = db.scalars(
        select(QueueJob)
        .where(QueueJob.kind == kind, QueueJob.target_id == target_id, QueueJob.status.in_(ACTIVE))
        .order_by(QueueJob.id)
    ).first()
    if existing is not None:
        return existing
    job = QueueJob(
        kind=kind,
        target_id=target_id,
        status=QueueStatus.queued,
        priority=PRIORITY[kind],
        attempts=0,
        max_attempts=max_attempts,
        payload=payload or {},
        created_at=now or utcnow(),
    )
    db.add(job)
    db.flush()
    return job


DAILY = timedelta(hours=24)


def schedule_daily(
    db: Session, kind: QueueKind, now: datetime | None = None, every: timedelta = DAILY
) -> QueueJob | None:
    """Add the job of a daily kind (target 0) unless one is waiting or one finished within the
    last `every`. Returns the new job, or None. The caller commits and wakes the workers."""
    now = now or utcnow()
    active = db.scalar(
        select(func.count()).where(QueueJob.kind == kind, QueueJob.status.in_(ACTIVE))
    )
    if active:
        return None
    last = db.scalar(
        select(func.max(QueueJob.created_at)).where(
            QueueJob.kind == kind, QueueJob.status.in_((QueueStatus.done, QueueStatus.failed))
        )
    )
    if last is not None and now - last < every:
        return None
    return enqueue(db, kind, 0, now=now)


def claim_next(
    db: Session, kinds: tuple[QueueKind, ...], now: datetime | None = None
) -> QueueJob | None:
    """Take the queued job with the highest priority (oldest first) among `kinds` and mark it
    running. Returns None if there is none. The caller commits."""
    candidate = db.scalars(
        select(QueueJob)
        .where(QueueJob.status == QueueStatus.queued, QueueJob.kind.in_(kinds))
        .order_by(QueueJob.priority.desc(), QueueJob.id)
        .limit(1)
    ).first()
    if candidate is None:
        return None
    # Only one worker can win this row, even if two processes look at it at once.
    taken = db.execute(
        update(QueueJob)
        .where(QueueJob.id == candidate.id, QueueJob.status == QueueStatus.queued)
        .values(
            status=QueueStatus.running,
            attempts=QueueJob.attempts + 1,
            started_at=now or utcnow(),
            finished_at=None,
        )
    )
    if taken.rowcount != 1:
        return None
    db.refresh(candidate)
    return candidate


def mark_done(job: QueueJob, now: datetime | None = None) -> None:
    job.status = QueueStatus.done
    job.finished_at = now or utcnow()


def mark_cancelled(job: QueueJob, reason: str, now: datetime | None = None) -> None:
    job.status = QueueStatus.cancelled
    job.last_error = reason
    job.finished_at = now or utcnow()


def fail_or_retry(job: QueueJob, error: str, now: datetime | None = None) -> bool:
    """A failed attempt: back to the queue if attempts are left (True), else failed (False)."""
    job.last_error = error
    if job.attempts < job.max_attempts:
        job.status = QueueStatus.queued
        job.started_at = None
        return True
    job.status = QueueStatus.failed
    job.finished_at = now or utcnow()
    return False


def positions(db: Session) -> dict[int, int]:
    """Queue position (1 = next) of every queued job, within its lane."""
    queued = db.scalars(
        select(QueueJob)
        .where(QueueJob.status == QueueStatus.queued)
        .order_by(QueueJob.priority.desc(), QueueJob.id)
    ).all()
    counters = {"model": 0, "other": 0}
    result = {}
    for job in queued:
        lane = "model" if job.kind in MODEL_LANE else "other"
        counters[lane] += 1
        result[job.id] = counters[lane]
    return result


def job_info(job: QueueJob, queue_positions: dict[int, int]) -> dict:
    return {
        "id": job.id,
        "kind": job.kind.value,
        "status": job.status.value,
        "queue_position": queue_positions.get(job.id),
        "attempts": job.attempts,
    }


def current_jobs(
    db: Session, kinds: tuple[QueueKind, ...], target_ids: list[int]
) -> dict[int, dict]:
    """For each target the job to show: the running one, else the queued one that comes first."""
    if not target_ids:
        return {}
    jobs = db.scalars(
        select(QueueJob)
        .where(
            QueueJob.kind.in_(kinds),
            QueueJob.status.in_(ACTIVE),
            QueueJob.target_id.in_(target_ids),
        )
        .order_by(QueueJob.id)
    ).all()
    if not jobs:
        return {}
    where = positions(db)

    def key(job: QueueJob):
        return (job.status != QueueStatus.running, where.get(job.id, 0), job.id)

    chosen: dict[int, QueueJob] = {}
    for job in jobs:
        best = chosen.get(job.target_id)
        if best is None or key(job) < key(best):
            chosen[job.target_id] = job
    return {target: job_info(job, where) for target, job in chosen.items()}


def stats(db: Session, now: datetime | None = None) -> dict:
    """Counts by status and by kind, the running jobs with their elapsed time, and a summary of
    the model lane for the recruiter header."""
    now = now or utcnow()
    rows = db.execute(
        select(QueueJob.kind, QueueJob.status, func.count()).group_by(
            QueueJob.kind, QueueJob.status
        )
    ).all()
    by_status = {s.value: 0 for s in QueueStatus}
    by_kind = {k.value: {s.value: 0 for s in QueueStatus} for k in QueueKind}
    for kind, status, count in rows:
        by_status[status.value] += count
        by_kind[kind.value][status.value] = count
    running_jobs = db.scalars(
        select(QueueJob).where(QueueJob.status == QueueStatus.running).order_by(QueueJob.id)
    ).all()
    running = [
        {
            "id": job.id,
            "kind": job.kind.value,
            "target_id": job.target_id,
            "lane": "model" if job.kind in MODEL_LANE else "other",
            "attempt": job.attempts,
            "started_at": job.started_at,
            "elapsed_seconds": (
                max(0.0, (now - job.started_at).total_seconds()) if job.started_at else 0.0
            ),
        }
        for job in running_jobs
    ]
    model_queued = db.scalar(
        select(func.count()).where(
            QueueJob.status == QueueStatus.queued, QueueJob.kind.in_(MODEL_LANE)
        )
    )
    model_running = next((r for r in running if r["lane"] == "model"), None)
    return {
        "counts": by_status,
        "by_kind": by_kind,
        "running": running,
        "model": {
            "busy": model_running is not None,
            "queued": model_queued,
            "running": model_running,
        },
    }
