"""The background job queue, for the recruiter's header."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import auth, queue_service
from ..audit import record
from ..db import get_db
from ..handlers import HANDLERS
from ..models import QueueJob, QueueStatus, User
from ..worker import JobContext, JobRunner, wake_workers

router = APIRouter(prefix="/api/jobs", tags=["queue"])


@router.get("/queue", dependencies=[Depends(auth.anyone)])
def get_queue(db: Session = Depends(get_db)):
    """Jobs by status and by kind, the running jobs with the seconds they have been running, and
    a summary of the model worker (`model.busy`, `model.queued`, `model.running`)."""
    return queue_service.stats(db)


@router.post("/queue/{job_id}/retry", status_code=202)
def retry_job(job_id: int, admin: User = Depends(auth.admin_only), db: Session = Depends(get_db)):
    """Run a job that failed for good again, from the start. Admins only."""
    job = db.get(QueueJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != QueueStatus.failed:
        raise HTTPException(status_code=409, detail="Only a failed job can be retried")
    active = db.scalar(
        select(func.count()).where(
            QueueJob.kind == job.kind,
            QueueJob.target_id == job.target_id,
            QueueJob.status.in_(queue_service.ACTIVE),
        )
    )
    if active:
        raise HTTPException(status_code=409, detail="This work is already queued or running")
    context = JobContext(
        job.id, job.kind, job.target_id, 0, job.max_attempts, dict(job.payload or {})
    )
    job.status = QueueStatus.queued
    job.attempts = 0
    job.last_error = None
    job.started_at = None
    job.finished_at = None
    record(
        db,
        admin,
        "job_retried",
        "queue_job",
        job.id,
        {"kind": job.kind.value, "target_id": job.target_id},
    )
    db.commit()
    JobRunner._call(HANDLERS[job.kind].reset, context)  # put the target back to "pending"
    wake_workers()
    return {"id": job.id, "status": "queued"}
