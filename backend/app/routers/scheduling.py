"""Stage 5: interviewers' availability, and the recruiter's changes to booked interviews."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..access import is_staff, visible_job
from ..db import get_db
from ..models import InterviewBooking, InterviewSlot, InterviewStage, User
from ..scheduling_service import (
    DEFAULT_ZONE,
    booking_out,
    cancel,
    create_slots,
    delete_slot,
    ics,
    ics_filename,
    ics_sequence,
    in_zone,
    iso_utc,
    live_booking_of_slot,
    now,
    reschedule,
    zone,
)
from .interview_plan import stage_or_404

router = APIRouter(prefix="/api", tags=["scheduling"])


class SlotBody(BaseModel):
    stage_id: int
    # Without an offset these are read in `time_zone`.
    start: datetime
    end: datetime
    time_zone: str = DEFAULT_ZONE
    split: bool = False  # cut the window into back-to-back slots of the stage's length
    interviewer_id: int | None = None  # staff may publish for an interviewer on the stage


class ChangeBody(BaseModel):
    reason: str = Field(default="", max_length=1000)
    slot_id: int | None = None


def slot_row(db: Session, slot: InterviewSlot, display_zone: str) -> dict:
    booking = live_booking_of_slot(db, slot.id)
    return {
        "id": slot.id,
        "stage_id": slot.stage_id,
        "stage": slot.stage.name,
        "job_id": slot.stage.job_id,
        "job_title": slot.stage.job.title,
        "interviewer_id": slot.interviewer_id,
        "interviewer": slot.interviewer.full_name,
        "starts_at": iso_utc(slot.starts_at),
        "ends_at": iso_utc(slot.ends_at),
        "starts_local": in_zone(slot.starts_at, display_zone),
        "booking": booking_out(booking) if booking else None,
    }


@router.post("/interview-slots", status_code=201)
def publish_slots(body: SlotBody, user: User = Depends(auth.anyone), db: Session = Depends(get_db)):
    """An interviewer publishes their own availability for a stage they sit on; staff may
    publish it for any interviewer on the stage."""
    stage = stage_or_404(db, body.stage_id)
    visible_job(db, user, stage.job_id)
    interviewer_id = user.id
    if body.interviewer_id is not None and body.interviewer_id != user.id:
        if not is_staff(user):
            raise HTTPException(status_code=403, detail="You can publish only your own slots")
        interviewer_id = body.interviewer_id
    zone(body.time_zone)
    slots = create_slots(
        db, user, stage, interviewer_id, body.start, body.end, body.time_zone, body.split
    )
    db.commit()
    return [slot_row(db, s, body.time_zone) for s in slots]


@router.get("/interview-slots")
def list_slots(
    job_id: int | None = None,
    stage_id: int | None = None,
    include_past: bool = False,
    time_zone: str = DEFAULT_ZONE,
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    """Upcoming slots with their bookings. An interviewer gets their own; staff get everyone's
    (of a job or a stage, if given)."""
    zone(time_zone)
    query = select(InterviewSlot).join(InterviewStage).order_by(InterviewSlot.starts_at)
    if not is_staff(user):
        query = query.where(InterviewSlot.interviewer_id == user.id)
    if job_id is not None:
        visible_job(db, user, job_id)
        query = query.where(InterviewStage.job_id == job_id)
    if stage_id is not None:
        query = query.where(InterviewSlot.stage_id == stage_id)
    if not include_past:
        query = query.where(InterviewSlot.ends_at >= now())
    return {
        "time_zone": time_zone,
        "slots": [slot_row(db, s, time_zone) for s in db.scalars(query).all()],
    }


@router.delete("/interview-slots/{slot_id}", status_code=204)
def remove_slot(slot_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)):
    slot = db.get(InterviewSlot, slot_id)
    if slot is None or (not is_staff(user) and slot.interviewer_id != user.id):
        raise HTTPException(status_code=404, detail="Slot not found")
    delete_slot(db, slot, user)
    db.commit()
    return Response(status_code=204)


def _booking(db: Session, booking_id: int) -> InterviewBooking:
    booking = db.get(InterviewBooking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    return booking


@router.post("/interview-bookings/{booking_id}/cancel")
def staff_cancel(
    booking_id: int,
    body: ChangeBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    """Cancel at any time, with a reason."""
    booking = _booking(db, booking_id)
    cancel(db, booking, user, by_candidate=False, reason=body.reason)
    db.commit()
    return booking_out(booking)


@router.post("/interview-bookings/{booking_id}/reschedule")
def staff_reschedule(
    booking_id: int,
    body: ChangeBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    """Move the interview to another open slot of the stage at any time, with a reason."""
    if body.slot_id is None:
        raise HTTPException(status_code=422, detail="Choose the new slot")
    booking = _booking(db, booking_id)
    new = reschedule(db, booking, body.slot_id, user, by_candidate=False, reason=body.reason)
    db.commit()
    return booking_out(new)


@router.get("/interview-bookings/{booking_id}/ics")
def interviewer_ics(
    booking_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)
):
    """The interviewer's calendar file: the candidate appears only as a reference."""
    booking = _booking(db, booking_id)
    if not is_staff(user) and user.id not in booking.panel_ids:
        raise HTTPException(status_code=404, detail="Interview not found")
    if not booking.is_live:
        raise HTTPException(status_code=409, detail="This interview is no longer booked")
    return Response(
        ics(booking, "interviewer", ics_sequence(db, booking)),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{ics_filename(booking)}"'},
    )
