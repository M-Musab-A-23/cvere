"""Stage 5: invitations to interview stages and the interview kits."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import auth, queue_service
from ..access import is_staff, visible_application
from ..audit import record
from ..config import settings
from ..db import get_db
from ..interview_service import (
    edit_kit,
    invitation_for,
    invitation_message,
    invite,
    kit_is_stale,
    kit_out,
    latest_kit,
    new_link_token,
    start_kit,
)
from ..models import (
    Application,
    InterviewInvitation,
    InterviewKit,
    InterviewStage,
    KitStatus,
    QueueKind,
    User,
)
from ..ranking_service import reference
from ..worker import wake_workers
from .interview_plan import job_stages, stage_or_404

router = APIRouter(prefix="/api", tags=["interviews"])


class InviteBody(BaseModel):
    stage_id: int


class KitEditBody(BaseModel):
    dimensions: list[dict] = Field(min_length=1)


def status_link(token: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/status/{token}"


def _kit_job(db: Session, kit_ids: list[int]) -> dict[int, dict]:
    return queue_service.current_jobs(db, (QueueKind.interview_kit,), kit_ids)


def kit_with_job(db: Session, kit: InterviewKit | None) -> dict | None:
    if kit is None:
        return None
    job = _kit_job(db, [kit.id]).get(kit.id)
    return kit_out(
        kit,
        {
            "job_status": job["status"] if job else None,
            "queue_position": job["queue_position"] if job else None,
        },
        kit_is_stale(db, kit),
    )


def sits_on(user: User, stage: InterviewStage) -> bool:
    return user.id in stage.interviewer_ids


def check_kit_access(user: User, stage: InterviewStage) -> None:
    """Staff, or an interviewer who sits on the stage."""
    if not is_staff(user) and not sits_on(user, stage):
        raise HTTPException(status_code=404, detail="Interview kit not found")


def invitation_out(invitation: InterviewInvitation) -> dict:
    return {
        "id": invitation.id,
        "application_id": invitation.application_id,
        "stage_id": invitation.stage_id,
        "invited_by": invitation.invited_by,
        "created_at": invitation.created_at,
        "candidate_reschedules": invitation.candidate_reschedules,
    }


def _message_out(db: Session, invitation: InterviewInvitation, token: str) -> dict:
    stage = db.get(InterviewStage, invitation.stage_id)
    application = db.get(Application, invitation.application_id)
    link = status_link(token)
    return {
        "invitation": invitation_out(invitation),
        "link": link,
        "message": invitation_message(application.job.title, stage, link),
    }


@router.post("/applications/{application_id}/interview-invitations", status_code=201)
def invite_candidate(
    application_id: int,
    body: InviteBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    """Invite a shortlisted candidate to a stage and start their interview kit. The answer holds
    the invitation message with a status link, shown once; ask for a new message to get another."""
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    stage = stage_or_404(db, body.stage_id)
    invitation, kit, token = invite(db, application, stage, user)
    db.commit()
    wake_workers()
    return {**_message_out(db, invitation, token), "kit": kit_with_job(db, kit)}


@router.post("/interview-invitations/{invitation_id}/message")
def new_invitation_message(
    invitation_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    """A new copy of the invitation message. Its link replaces the link of the previous message
    (only the hash is stored, so the old one cannot be shown again)."""
    invitation = db.get(InterviewInvitation, invitation_id)
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    token = new_link_token(invitation)
    record(
        db,
        user,
        "interview_invitation_message",
        "application",
        invitation.application_id,
        {"invitation_id": invitation.id},
    )
    db.commit()
    return _message_out(db, invitation, token)


@router.get("/applications/{application_id}/interviews")
def application_interviews(
    application_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)
):
    """The job's interview stages with this candidate's invitation and current kit. An
    interviewer gets only the stages they sit on."""
    application = visible_application(db, user, application_id)
    stages = [s for s in job_stages(db, application.job_id) if is_staff(user) or sits_on(user, s)]
    out = []
    for stage in stages:
        invitation = invitation_for(db, application.id, stage.id)
        out.append(
            {
                "stage": {
                    "id": stage.id,
                    "name": stage.name,
                    "position": stage.position,
                    "duration_minutes": stage.duration_minutes,
                    "dimension_keys": list(stage.dimension_keys),
                    "interviewers": [
                        {"id": link.user.id, "full_name": link.user.full_name}
                        for link in stage.interviewer_links
                    ],
                },
                "invitation": invitation_out(invitation) if invitation else None,
                "kit": kit_with_job(db, latest_kit(db, application.id, stage.id)),
            }
        )
    return {
        "application_id": application.id,
        "label": reference(application.id),
        "stage": application.stage.value,
        "stages": out,
    }


@router.get("/interview-kits/{kit_id}")
def get_kit(kit_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)):
    kit = db.get(InterviewKit, kit_id)
    if kit is None:
        raise HTTPException(status_code=404, detail="Interview kit not found")
    visible_application(db, user, kit.application_id)
    check_kit_access(user, db.get(InterviewStage, kit.stage_id))
    latest = latest_kit(db, kit.application_id, kit.stage_id)
    return {**kit_with_job(db, kit), "latest_version": latest.version}


@router.post("/applications/{application_id}/interview-kits/{stage_id}/regenerate", status_code=202)
def regenerate_kit(
    application_id: int,
    stage_id: int,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    stage = stage_or_404(db, stage_id)
    if invitation_for(db, application_id, stage_id) is None:
        raise HTTPException(status_code=409, detail="The candidate is not invited to this stage")
    current = latest_kit(db, application_id, stage_id)
    if current is not None and current.status == KitStatus.generating:
        raise HTTPException(status_code=409, detail="This kit is already being generated")
    kit = start_kit(db, application, stage, user, "regenerate")
    db.commit()
    wake_workers()
    return kit_with_job(db, kit)


@router.put("/interview-kits/{kit_id}")
def save_kit_edit(
    kit_id: int,
    body: KitEditBody,
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    """Save edited questions as a new version. Only the latest, finished version can be edited."""
    kit = db.get(InterviewKit, kit_id)
    if kit is None:
        raise HTTPException(status_code=404, detail="Interview kit not found")
    visible_application(db, user, kit.application_id)
    check_kit_access(user, db.get(InterviewStage, kit.stage_id))
    latest = latest_kit(db, kit.application_id, kit.stage_id)
    if latest.id != kit.id or kit.status != KitStatus.ready:
        raise HTTPException(
            status_code=409, detail="Only the latest finished version of the kit can be edited"
        )
    new = edit_kit(db, kit, body.dimensions, user)
    db.commit()
    return kit_with_job(db, new)
