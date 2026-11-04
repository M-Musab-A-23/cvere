"""The candidate's side of scheduling, reached through their status link. Public on purpose: the
token in the link is the credential, and nothing internal leaves here (no kit, no interviewer,
no assessment)."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..audit import CANDIDATE
from ..db import get_db
from ..models import Application, InterviewBooking, InterviewInvitation
from ..scheduling_service import (
    CANDIDATE_RESCHEDULES,
    HORIZON_DAYS,
    INTERVIEW_STAGES,
    book,
    booking_out,
    cancel,
    ics,
    ics_filename,
    ics_sequence,
    live_booking,
    open_slots,
    reschedule,
    slot_out,
)
from .public import application_by_token

router = APIRouter(prefix="/api/public/applications/status/{token}", tags=["public"])


class BookBody(BaseModel):
    invitation_id: int
    slot_id: int


class SlotBody(BaseModel):
    slot_id: int


def interviews_out(db: Session, application: Application) -> list[dict]:
    """What the status page shows of each invitation: the stage, the booking if any, and what
    the candidate may still do."""
    if application.stage not in INTERVIEW_STAGES:
        return []
    out = []
    for invitation in application.invitations:
        stage = invitation.stage
        booking = live_booking(db, application.id, stage.id)
        out.append(
            {
                "invitation_id": invitation.id,
                "stage": stage.name,
                "duration_minutes": stage.duration_minutes,
                "booking": booking_out(booking, for_candidate=True) if booking else None,
                "reschedules_left": max(
                    0, CANDIDATE_RESCHEDULES - invitation.candidate_reschedules
                ),
            }
        )
    return out


def distinct_times(slots):
    """Interviewers of one stage often publish the same time. The whole panel sits on the
    interview, so the candidate is offered each time once; the next candidate gets the next
    slot of that time once this one is booked."""
    seen, out = set(), []
    for slot in slots:
        key = (slot.starts_at, slot.ends_at)
        if key not in seen:
            seen.add(key)
            out.append(slot)
    return out


def _invitation(application: Application, invitation_id: int) -> InterviewInvitation:
    invitation = next((i for i in application.invitations if i.id == invitation_id), None)
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    return invitation


def _booking(db: Session, application: Application, booking_id: int) -> InterviewBooking:
    booking = db.get(InterviewBooking, booking_id)
    if booking is None or booking.application_id != application.id:
        raise HTTPException(status_code=404, detail="Interview not found")
    return booking


@router.get("/slots")
def candidate_slots(token: str, invitation_id: int, db: Session = Depends(get_db)):
    """Open slots of the invited stage, from 12 hours to 14 days ahead, in UTC. The page shows
    them in the browser's time zone."""
    application = application_by_token(db, token)
    if application.stage not in INTERVIEW_STAGES:
        raise HTTPException(status_code=404, detail="Invitation not found")
    invitation = _invitation(application, invitation_id)
    return {
        "invitation_id": invitation.id,
        "stage": invitation.stage.name,
        "duration_minutes": invitation.stage.duration_minutes,
        "horizon_days": HORIZON_DAYS,
        "slots": [slot_out(s) for s in distinct_times(open_slots(db, invitation.stage_id))],
    }


@router.post("/bookings", status_code=201)
def candidate_book(token: str, body: BookBody, db: Session = Depends(get_db)):
    application = application_by_token(db, token)
    invitation = _invitation(application, body.invitation_id)
    booking = book(db, invitation, body.slot_id, CANDIDATE)
    db.commit()
    return booking_out(booking, for_candidate=True)


@router.post("/bookings/{booking_id}/reschedule")
def candidate_reschedule(
    token: str, booking_id: int, body: SlotBody, db: Session = Depends(get_db)
):
    application = application_by_token(db, token)
    booking = _booking(db, application, booking_id)
    new = reschedule(db, booking, body.slot_id, CANDIDATE, by_candidate=True)
    db.commit()
    return booking_out(new, for_candidate=True)


@router.post("/bookings/{booking_id}/cancel")
def candidate_cancel(token: str, booking_id: int, db: Session = Depends(get_db)):
    application = application_by_token(db, token)
    booking = _booking(db, application, booking_id)
    cancel(db, booking, CANDIDATE, by_candidate=True)
    db.commit()
    return booking_out(booking, for_candidate=True)


@router.get("/bookings/{booking_id}/ics")
def candidate_ics(token: str, booking_id: int, db: Session = Depends(get_db)):
    application = application_by_token(db, token)
    booking = _booking(db, application, booking_id)
    if not booking.is_live:
        raise HTTPException(status_code=409, detail="This interview is no longer booked")
    return Response(
        ics(booking, "candidate", ics_sequence(db, booking)),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{ics_filename(booking)}"'},
    )
