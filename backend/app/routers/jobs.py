"""Stage 1: job posting and its lifecycle (draft, open, closed)."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..db import get_db
from ..models import AuditLog, Job, JobStatus
from ..schemas import JobCreate, JobOut
from .rubrics import current_rubric

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _get_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def _audit(db: Session, action: str, job: Job) -> None:
    db.add(AuditLog(actor="recruiter", action=action, entity_type="job", entity_id=job.id))


@router.post("", response_model=JobOut, status_code=201, dependencies=[Depends(auth.staff)])
def create_job(payload: JobCreate, db: Session = Depends(get_db)):
    job = Job(**payload.model_dump())
    db.add(job)
    db.flush()
    _audit(db, "job_created", job)
    db.commit()
    db.refresh(job)
    return job


@router.get("", response_model=list[JobOut], dependencies=[Depends(auth.anyone)])
def list_jobs(db: Session = Depends(get_db)):
    return db.scalars(select(Job).order_by(Job.created_at.desc(), Job.id.desc())).all()


@router.get("/{job_id}", response_model=JobOut, dependencies=[Depends(auth.anyone)])
def get_job(job_id: int, db: Session = Depends(get_db)):
    return _get_job(db, job_id)


@router.put("/{job_id}", response_model=JobOut, dependencies=[Depends(auth.staff)])
def update_job(job_id: int, payload: JobCreate, db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    if job.status != JobStatus.draft:
        raise HTTPException(status_code=409, detail="Only a draft job can be edited")
    for field, value in payload.model_dump().items():
        setattr(job, field, value)
    _audit(db, "job_updated", job)
    db.commit()
    db.refresh(job)
    return job


@router.post("/{job_id}/publish", response_model=JobOut, dependencies=[Depends(auth.staff)])
def publish_job(job_id: int, db: Session = Depends(get_db)):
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
    _audit(db, "job_published", job)
    db.commit()
    db.refresh(job)
    return job


@router.post("/{job_id}/close", response_model=JobOut, dependencies=[Depends(auth.staff)])
def close_job(job_id: int, db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    if job.status != JobStatus.open:
        raise HTTPException(status_code=409, detail="Only an open job can be closed")
    job.status = JobStatus.closed
    _audit(db, "job_closed", job)
    db.commit()
    db.refresh(job)
    return job
