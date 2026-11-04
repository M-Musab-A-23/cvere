"""Stage 5 set-up: which interviewers work on a job. Recruiters and admins assign them."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..audit import record
from ..db import get_db
from ..models import (
    InterviewStage,
    InterviewStageInterviewer,
    Job,
    JobInterviewer,
    User,
    UserRole,
)

router = APIRouter(prefix="/api/jobs", tags=["interviewers"])


class AssignBody(BaseModel):
    user_id: int


def _job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def _person(user: User) -> dict:
    return {"id": user.id, "full_name": user.full_name, "email": user.email}


def interviewers_out(db: Session, job: Job) -> dict:
    assigned = sorted((link.user for link in job.interviewer_links), key=lambda u: u.full_name)
    taken = {u.id for u in assigned}
    available = db.scalars(
        select(User)
        .where(User.role == UserRole.interviewer, User.is_active.is_(True))
        .order_by(User.full_name)
    ).all()
    return {
        "assigned": [{**_person(u), "is_active": u.is_active} for u in assigned],
        "available": [_person(u) for u in available if u.id not in taken],
    }


@router.get("/{job_id}/interviewers", dependencies=[Depends(auth.staff)])
def list_interviewers(job_id: int, db: Session = Depends(get_db)):
    """The interviewers assigned to the job, and the active interviewers who could be."""
    return interviewers_out(db, _job(db, job_id))


@router.post("/{job_id}/interviewers", status_code=201)
def assign_interviewer(
    job_id: int, body: AssignBody, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    job = _job(db, job_id)
    person = db.get(User, body.user_id)
    if person is None or person.role != UserRole.interviewer or not person.is_active:
        raise HTTPException(status_code=422, detail="Only an active interviewer can be assigned")
    if person.id in job.interviewer_ids:
        raise HTTPException(status_code=409, detail="This interviewer is already assigned")
    db.add(JobInterviewer(job_id=job.id, user_id=person.id, assigned_by=user.full_name))
    record(
        db,
        user,
        "interviewer_assigned",
        "job",
        job.id,
        {"user_id": person.id, "interviewer": person.full_name},
    )
    db.commit()
    db.refresh(job)
    return interviewers_out(db, job)


@router.delete("/{job_id}/interviewers/{user_id}")
def remove_interviewer(
    job_id: int, user_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    job = _job(db, job_id)
    link = next((link for link in job.interviewer_links if link.user_id == user_id), None)
    if link is None:
        raise HTTPException(status_code=404, detail="This interviewer is not assigned to the job")
    name = link.user.full_name
    stages = db.scalars(
        select(InterviewStage.name)
        .join(InterviewStageInterviewer)
        .where(InterviewStage.job_id == job.id, InterviewStageInterviewer.user_id == user_id)
    ).all()
    if stages:
        raise HTTPException(
            status_code=409,
            detail=f"{name} sits on the interview stage(s) {', '.join(stages)}; "
            "take them off those stages first",
        )
    job.interviewer_links.remove(link)
    record(
        db, user, "interviewer_removed", "job", job.id, {"user_id": user_id, "interviewer": name}
    )
    db.commit()
    db.refresh(job)
    return interviewers_out(db, job)
