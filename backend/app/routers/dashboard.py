"""The recruiter dashboard: open jobs, what needs attention, and the queue."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import auth
from ..db import get_db
from ..models import (
    Application,
    ApplicationStage,
    Assessment,
    AssessmentStatus,
    InterviewKit,
    Job,
    JobStatus,
    Profile,
    QueueJob,
    QueueKind,
    QueueStatus,
    Rubric,
    RubricStatus,
)
from ..queue_service import stats
from ..ranking_service import latest_snapshot, reference

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"], dependencies=[Depends(auth.staff)])

# Flags that mean "look at this candidate before deciding".
ATTENTION_FLAGS = ("must_have_gap", "ownership_check", "contradicted_claim")
LATER_STAGES = (
    ApplicationStage.interview_scheduled,
    ApplicationStage.interviewed,
    ApplicationStage.decided,
)
FAILED_LIMIT = 20


def _today():
    return datetime.now(UTC).date()


def _stage_counts(db: Session, job_ids: list[int]) -> dict[int, dict]:
    counts = {
        job_id: {"applied": 0, "screened": 0, "shortlisted": 0, "rejected": 0, "later": 0}
        for job_id in job_ids
    }
    rows = db.execute(
        select(Application.job_id, Application.stage, func.count())
        .where(Application.job_id.in_(job_ids))
        .group_by(Application.job_id, Application.stage)
    ).all()
    for job_id, stage, count in rows:
        key = "later" if stage in LATER_STAGES else stage.value
        counts[job_id][key] += count
    return counts


def _undecided_suggestions(db: Session, job_id: int) -> int:
    """Candidates the latest ranking suggests that are still waiting for a decision."""
    snapshot = latest_snapshot(db, job_id)
    if snapshot is None or not snapshot.suggested_ids:
        return 0
    return (
        db.scalar(
            select(func.count()).where(
                Application.id.in_(snapshot.suggested_ids),
                Application.job_id == job_id,
                Application.stage == ApplicationStage.screened,
            )
        )
        or 0
    )


def _job_cards(db: Session) -> list[dict]:
    jobs = db.scalars(
        select(Job)
        .where(Job.status == JobStatus.open)
        .order_by(Job.closes_at.is_(None), Job.closes_at, Job.id)
    ).all()
    counts = _stage_counts(db, [j.id for j in jobs]) if jobs else {}
    today = _today()
    return [
        {
            "id": job.id,
            "title": job.title,
            "department": job.department,
            "closes_at": job.closes_at,
            "days_until_closing": (job.closes_at - today).days if job.closes_at else None,
            "counts": counts[job.id],
            "total": sum(counts[job.id].values()),
            "suggested_undecided": _undecided_suggestions(db, job.id),
        }
        for job in jobs
    ]


def _rubrics_awaiting_approval(db: Session) -> list[dict]:
    rows = db.execute(
        select(Rubric.id, Rubric.version, Job.id, Job.title)
        .join(Job, Job.id == Rubric.job_id)
        .where(Rubric.status == RubricStatus.draft, Job.status != JobStatus.closed)
        .order_by(Rubric.id)
    ).all()
    return [{"rubric_id": r, "version": v, "job_id": j, "job_title": t} for r, v, j, t in rows]


def _flagged_undecided(db: Session) -> list[dict]:
    rows = db.execute(
        select(Application.id, Job.id, Job.title, Assessment.flags)
        .join(Job, Job.id == Application.job_id)
        .join(Assessment, Assessment.application_id == Application.id)
        .where(
            Job.status == JobStatus.open,
            Application.stage == ApplicationStage.screened,
            Assessment.status == AssessmentStatus.done,
        )
        .order_by(Application.id)
    ).all()
    result = []
    for application_id, job_id, title, flags in rows:
        types = sorted({f.get("type") for f in flags or [] if f.get("type") in ATTENTION_FLAGS})
        if types:
            result.append(
                {
                    "application_id": application_id,
                    "label": reference(application_id),
                    "job_id": job_id,
                    "job_title": title,
                    "flags": types,
                }
            )
    return result


def _parse_failed(db: Session) -> list[dict]:
    rows = db.execute(
        select(Application.id, Job.id, Job.title)
        .join(Job, Job.id == Application.job_id)
        .join(Profile, Profile.application_id == Application.id)
        .where(
            Job.status != JobStatus.closed,
            Profile.data["parse_status"].as_string() == "failed",
        )
        .order_by(Application.id)
    ).all()
    return [
        {
            "application_id": a,
            "label": reference(a),
            "job_id": j,
            "job_title": t,
        }
        for a, j, t in rows
    ]


def _failed_jobs(db: Session) -> list[dict]:
    """Jobs that failed for good and have not been run again since."""
    failed = db.scalars(
        select(QueueJob)
        .where(QueueJob.status == QueueStatus.failed)
        .order_by(QueueJob.id.desc())
        .limit(FAILED_LIMIT * 3)
    ).all()
    result = []
    for job in failed:
        newer = db.scalar(
            select(func.count()).where(
                QueueJob.kind == job.kind, QueueJob.target_id == job.target_id, QueueJob.id > job.id
            )
        )
        if newer:
            continue
        application_id = job_id = None
        if job.kind in (QueueKind.parse, QueueKind.verify, QueueKind.assess):
            application_id = job.target_id
            application = db.get(Application, job.target_id)
            job_id = application.job_id if application else None
        elif job.kind == QueueKind.rubric:
            rubric = db.get(Rubric, job.target_id)
            job_id = rubric.job_id if rubric else None
        elif job.kind == QueueKind.interview_kit:
            kit = db.get(InterviewKit, job.target_id)
            application_id = kit.application_id if kit else None
            application = db.get(Application, application_id) if application_id else None
            job_id = application.job_id if application else None
        else:
            job_id = job.target_id
        result.append(
            {
                "id": job.id,
                "kind": job.kind.value,
                "target_id": job.target_id,
                "application_id": application_id,
                "job_id": job_id,
                "error": job.last_error,
                "failed_at": job.finished_at,
                "attempts": job.attempts,
            }
        )
        if len(result) == FAILED_LIMIT:
            break
    return result


@router.get("")
def get_dashboard(db: Session = Depends(get_db)):
    return {
        "jobs": _job_cards(db),
        "attention": {
            "rubrics": _rubrics_awaiting_approval(db),
            "flagged": _flagged_undecided(db),
            "failed_jobs": _failed_jobs(db),
            "parse_failed": _parse_failed(db),
        },
        "queue": stats(db),
    }
