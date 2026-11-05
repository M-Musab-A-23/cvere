"""Candidate-facing endpoints: open jobs and application status. No internal data leaves here."""

import hashlib
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import (
    Application,
    ApplicationStage,
    InterviewInvitation,
    Job,
    JobStatus,
    Offer,
)
from .rubrics import current_rubric

router = APIRouter(prefix="/api/public", tags=["public"])

SUMMARY_CHARS = 200

# Internal stages are never shown to candidates; they see one of a few labels.
STAGE_LABELS = {
    ApplicationStage.applied: "Received",
    ApplicationStage.screened: "Under review",
    ApplicationStage.shortlisted: "Under review",
    ApplicationStage.interview_scheduled: "Interview",
    ApplicationStage.interviewed: "Interview",
    ApplicationStage.decided: "Decision made",
    ApplicationStage.rejected: "Decision made",
    ApplicationStage.decision_pending: "Under review",
    ApplicationStage.on_hold: "Under review",
    ApplicationStage.offered: "Offer made",
    ApplicationStage.hired: "Offer accepted",
    ApplicationStage.offer_declined: "Offer declined",
    ApplicationStage.withdrawn: "Withdrawn",
}


def stage_label(application: Application) -> str:
    """A shortlisted candidate who has been invited to an interview sees "Interview" too."""
    if application.stage == ApplicationStage.shortlisted and application.invitations:
        return "Interview"
    return STAGE_LABELS[application.stage]


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def is_accepting(job: Job) -> bool:
    return job.status == JobStatus.open and (job.closes_at is None or job.closes_at >= date.today())


def _card(job: Job) -> dict:
    return {
        "id": job.id,
        "title": job.title,
        "department": job.department,
        "location": job.location,
        "employment_type": job.employment_type,
        "closes_at": job.closes_at,
    }


def _open_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None or not is_accepting(job):
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/jobs")
def list_open_jobs(db: Session = Depends(get_db)):
    jobs = db.scalars(
        select(Job)
        .where(Job.status == JobStatus.open)
        .order_by(Job.published_at.desc(), Job.id.desc())
    ).all()
    return [
        {**_card(job), "summary": job.description[:SUMMARY_CHARS]}
        for job in jobs
        if is_accepting(job)
    ]


@router.get("/jobs/{job_id}")
def get_open_job(job_id: int, db: Session = Depends(get_db)):
    job = _open_job(db, job_id)
    rubric = current_rubric(db, job_id)
    criteria = [
        {"name": d["name"], "description": d["description"], "must_have": d["must_have"]}
        for d in (rubric.dimensions if rubric else [])
    ]
    return {
        **_card(job),
        "description": job.description,
        "published_at": job.published_at,
        "assessment_criteria": criteria,
        # the consent text on the apply form says how long the data is kept
        "retention_days": settings.retention_days_after_close,
    }


def application_by_token(db: Session, token: str) -> Application:
    """The application a status link belongs to: the link given when applying, or the link in
    the latest message of an interview invitation or of an offer."""
    digest = hash_token(token)
    application = db.scalars(
        select(Application).where(Application.status_token_hash == digest)
    ).first()
    if application is None:
        invitation = db.scalars(
            select(InterviewInvitation).where(InterviewInvitation.token_hash == digest)
        ).first()
        application = invitation.application if invitation else None
    if application is None:
        offer = db.scalars(select(Offer).where(Offer.token_hash == digest)).first()
        application = db.get(Application, offer.application_id) if offer else None
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


@router.get("/applications/status/{token}")
def application_status(token: str, db: Session = Depends(get_db)):
    from ..feedback_service import candidate_feedback, feedback_of
    from ..offer_service import offer_of
    from ..retention_service import candidate_notice
    from .offers import candidate_offer
    from .public_interviews import interviews_out
    from .reviews import status_review

    application = application_by_token(db, token)
    offer = offer_of(db, application.id)
    db.commit()  # an offer past its deadline has just expired
    return {
        "job_title": application.job.title,
        "submitted_at": application.created_at,
        "stage_label": stage_label(application),
        "interviews": interviews_out(db, application),
        "offer": candidate_offer(offer, token),
        "feedback": candidate_feedback(feedback_of(db, application.id)),
        "review": status_review(db, application),
        "retention": candidate_notice(application),
    }
