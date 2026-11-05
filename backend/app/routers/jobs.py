"""Stage 1: job posting and its lifecycle (draft, open, closed)."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..access import is_staff, visible_job
from ..audit import record
from ..db import get_db
from ..models import Job, JobInterviewer, JobStatus, User
from ..schemas import JobCreate, JobOut
from .rubrics import current_rubric

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _get_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def _audit(db: Session, action: str, job: Job, user: User) -> None:
    record(db, user, action, "job", job.id)


@router.post("", response_model=JobOut, status_code=201)
def create_job(payload: JobCreate, user: User = Depends(auth.staff), db: Session = Depends(get_db)):
    job = Job(**payload.model_dump())
    db.add(job)
    db.flush()
    _audit(db, "job_created", job, user)
    db.commit()
    db.refresh(job)
    return job


@router.get("", response_model=list[JobOut])
def list_jobs(user: User = Depends(auth.anyone), db: Session = Depends(get_db)):
    """Every job for staff; for an interviewer, only the jobs they are assigned to."""
    query = select(Job).order_by(Job.created_at.desc(), Job.id.desc())
    if not is_staff(user):
        query = query.join(JobInterviewer).where(JobInterviewer.user_id == user.id)
    return db.scalars(query).all()


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)):
    return visible_job(db, user, job_id)


@router.put("/{job_id}", response_model=JobOut)
def update_job(
    job_id: int, payload: JobCreate, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    job = _get_job(db, job_id)
    if job.status != JobStatus.draft:
        raise HTTPException(status_code=409, detail="Only a draft job can be edited")
    for field, value in payload.model_dump().items():
        setattr(job, field, value)
    _audit(db, "job_updated", job, user)
    db.commit()
    db.refresh(job)
    return job


@router.post("/{job_id}/publish", response_model=JobOut)
def publish_job(job_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    if job.status != JobStatus.draft:
        raise HTTPException(
            status_code=409,
            detail=f"Only a draft job can be published; this job is {job.status.value}",
        )
    if current_rubric(db, job_id) is None:
        raise HTTPException(
            status_code=409, detail="Approve a scoring rubric before publishing this job"
        )
    job.status = JobStatus.open
    job.published_at = datetime.now(UTC).replace(tzinfo=None)
    _audit(db, "job_published", job, user)
    db.commit()
    db.refresh(job)
    return job


@router.post("/{job_id}/close", response_model=JobOut)
def close_job(job_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    if job.status != JobStatus.open:
        raise HTTPException(status_code=409, detail="Only an open job can be closed")
    job.status = JobStatus.closed
    job.closed_at = datetime.now(UTC).replace(tzinfo=None)
    _audit(db, "job_closed", job, user)
    db.commit()
    db.refresh(job)
    return job
