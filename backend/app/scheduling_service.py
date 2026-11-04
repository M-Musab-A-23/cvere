"""Stage 5: interview slots, bookings and the calendar file.

Times are stored as naive UTC. Interviewers enter times in a named time zone (Asia/Karachi by
default) and see them there, with the zone named; the candidate's page shows them in the
browser's own zone.

Booking is atomic. The database allows one live booking per slot (`active_slot_id` is unique) and
one per candidate and stage (`active_key`); the check before the insert only gives a friendlier
message, and when two requests race for one slot the second insert fails on the constraint and
is answered with 409 "That slot was just taken".

Change windows: the candidate can reschedule once and cancel, each up to 12 hours before the
start. Recruiters can cancel or reschedule at any time with a written reason. Every change is
audited, and the application's stage follows the bookings (see `sync_stage`).
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import auth
from .audit import as_actor, record
from .models import (
    Application,
    ApplicationStage,
    BookingStatus,
    InterviewBooking,
    InterviewInvitation,
    InterviewSlot,
    InterviewStage,
    User,
)
from .ranking_service import reference

DEFAULT_ZONE = "Asia/Karachi"
HORIZON_DAYS = 14  # the candidate sees slots this far ahead
CHANGE_CUTOFF = timedelta(hours=12)  # candidate changes and the earliest bookable start
MAX_SLOT = timedelta(hours=8)
MAX_SPLIT = 40  # slots made from one window at most
CANDIDATE_RESCHEDULES = 1
MIN_REASON = 10
TAKEN = "That slot was just taken"
INTERVIEW_STAGES = (
    ApplicationStage.shortlisted,
    ApplicationStage.interview_scheduled,
    ApplicationStage.interviewed,
)


def now() -> datetime:
    return auth.now()


def zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_ZONE)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Unknown time zone '{name}'") from exc


def to_utc(value: datetime, time_zone: str | None) -> datetime:
    """A naive time is read in `time_zone`; an aware one keeps its offset. Returns naive UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=zone(time_zone))
    return value.astimezone(UTC).replace(tzinfo=None)


def iso_utc(value: datetime | None) -> str | None:
    return None if value is None else value.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")


def in_zone(value: datetime, time_zone: str = DEFAULT_ZONE) -> str:
    """'Tue 10 Nov 2026, 15:00 (Asia/Karachi, UTC+05:00)'"""
    local = value.replace(tzinfo=UTC).astimezone(zone(time_zone))
    offset = local.strftime("%z")
    return f"{local:%a %d %b %Y, %H:%M} ({time_zone}, UTC{offset[:3]}:{offset[3:]})"


# ---------- slots ----------
def create_slots(
    db: Session,
    user: User,
    stage: InterviewStage,
    interviewer_id: int,
    start: datetime,
    end: datetime,
    time_zone: str | None,
    split: bool = False,
) -> list[InterviewSlot]:
    """One slot from start to end, or with `split` as many back-to-back slots of the stage's
    duration as fit. Raises HTTPException. The caller commits."""
    if interviewer_id not in stage.interviewer_ids:
        raise HTTPException(
            status_code=422, detail="The interviewer does not sit on this interview stage"
        )
    starts, ends = to_utc(start, time_zone), to_utc(end, time_zone)
    length = timedelta(minutes=stage.duration_minutes)
    if ends <= starts:
        raise HTTPException(status_code=422, detail="The end must be after the start")
    if starts <= now():
        raise HTTPException(status_code=422, detail="A slot must start in the future")
    if ends - starts < length:
        raise HTTPException(
            status_code=422,
            detail=f"A slot must be at least the stage's {stage.duration_minutes} minutes",
        )
    if ends - starts > MAX_SLOT and not split:
        raise HTTPException(status_code=422, detail="A slot can be at most 8 hours long")
    windows = []
    if split:
        cursor = starts
        while cursor + length <= ends and len(windows) < MAX_SPLIT:
            windows.append((cursor, cursor + length))
            cursor += length
    else:
        windows.append((starts, ends))
    for a, b in windows:
        clash = db.scalars(
            select(InterviewSlot).where(
                InterviewSlot.interviewer_id == interviewer_id,
                InterviewSlot.starts_at < b,
                InterviewSlot.ends_at > a,
            )
        ).first()
        if clash is not None:
            raise HTTPException(
                status_code=409,
                detail="This overlaps another slot of the interviewer "
                f"({in_zone(clash.starts_at)})",
            )
    slots = [
        InterviewSlot(stage_id=stage.id, interviewer_id=interviewer_id, starts_at=a, ends_at=b)
        for a, b in windows
    ]
    db.add_all(slots)
    db.flush()
    record(
        db,
        user,
        "interview_slots_published",
        "job",
        stage.job_id,
        {
            "stage_id": stage.id,
            "interviewer_id": interviewer_id,
            "slot_ids": [s.id for s in slots],
            "first_start": iso_utc(slots[0].starts_at),
            "time_zone": time_zone or DEFAULT_ZONE,
        },
    )
    return slots


def live_booking_of_slot(db: Session, slot_id: int) -> InterviewBooking | None:
    return db.scalars(
        select(InterviewBooking).where(InterviewBooking.active_slot_id == slot_id)
    ).first()


def delete_slot(db: Session, slot: InterviewSlot, user: User) -> None:
    if live_booking_of_slot(db, slot.id) is not None:
        raise HTTPException(
            status_code=409, detail="This slot is booked; cancel the interview first"
        )
    if db.scalars(select(InterviewBooking).where(InterviewBooking.slot_id == slot.id)).first():
        raise HTTPException(
            status_code=409, detail="This slot has interview history and is kept for the record"
        )
    record(
        db,
        user,
        "interview_slot_removed",
        "job",
        slot.stage.job_id,
        {"slot_id": slot.id, "starts_at": iso_utc(slot.starts_at)},
    )
    db.delete(slot)


def open_slots(db: Session, stage_id: int) -> list[InterviewSlot]:
    """Slots of the stage a candidate can book: from 12 hours to 14 days ahead, not booked."""
    moment = now()
    slots = db.scalars(
        select(InterviewSlot)
        .where(
            InterviewSlot.stage_id == stage_id,
            InterviewSlot.starts_at >= moment + CHANGE_CUTOFF,
            InterviewSlot.starts_at <= moment + timedelta(days=HORIZON_DAYS),
        )
        .order_by(InterviewSlot.starts_at, InterviewSlot.id)
    ).all()
    taken = set(
        db.scalars(
            select(InterviewBooking.active_slot_id).where(
                InterviewBooking.active_slot_id.in_([s.id for s in slots])
            )
        ).all()
    )
    return [s for s in slots if s.id not in taken]


def slot_out(slot: InterviewSlot) -> dict:
    return {
        "id": slot.id,
        "stage_id": slot.stage_id,
        "starts_at": iso_utc(slot.starts_at),
        "ends_at": iso_utc(slot.ends_at),
    }


# ---------- bookings ----------
def live_bookings(db: Session, application_id: int) -> list[InterviewBooking]:
    return list(
        db.scalars(
            select(InterviewBooking)
            .where(
                InterviewBooking.application_id == application_id,
                InterviewBooking.status == BookingStatus.booked,
            )
            .order_by(InterviewBooking.starts_at)
        ).all()
    )


def live_booking(db: Session, application_id: int, stage_id: int) -> InterviewBooking | None:
    return db.scalars(
        select(InterviewBooking).where(
            InterviewBooking.application_id == application_id,
            InterviewBooking.stage_id == stage_id,
            InterviewBooking.status == BookingStatus.booked,
        )
    ).first()


def _pause_before_insert() -> None:
    """Does nothing. The booking race test replaces it to line two requests up."""


def _bookable_slot(db: Session, invitation: InterviewInvitation, slot_id: int) -> InterviewSlot:
    slot = db.get(InterviewSlot, slot_id)
    if slot is None or slot.stage_id != invitation.stage_id:
        raise HTTPException(status_code=404, detail="Slot not found")
    moment = now()
    if not moment + CHANGE_CUTOFF <= slot.starts_at <= moment + timedelta(days=HORIZON_DAYS):
        raise HTTPException(
            status_code=409, detail="That slot can no longer be booked; choose another"
        )
    if live_booking_of_slot(db, slot.id) is not None:
        raise HTTPException(status_code=409, detail=TAKEN)
    return slot


def _insert(db: Session, booking: InterviewBooking) -> None:
    """Add the live booking; the unique constraints decide a race."""
    _pause_before_insert()
    db.add(booking)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=TAKEN) from exc


def _new_booking(
    invitation: InterviewInvitation, slot: InterviewSlot, booked_by: str
) -> InterviewBooking:
    stage = invitation.stage
    return InterviewBooking(
        application_id=invitation.application_id,
        stage_id=stage.id,
        invitation_id=invitation.id,
        slot_id=slot.id,
        active_slot_id=slot.id,
        active_key=f"{invitation.application_id}:{stage.id}",
        status=BookingStatus.booked,
        panel_ids=sorted(stage.interviewer_ids),
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        booked_by=booked_by,
        created_at=now(),
    )


def book(db: Session, invitation: InterviewInvitation, slot_id: int, actor) -> InterviewBooking:
    """Book a slot for the invitation. Raises HTTPException (409 when the slot is taken). The
    caller commits."""
    application = invitation.application
    if application.stage not in INTERVIEW_STAGES:
        raise HTTPException(status_code=409, detail="This application is not in the interviews")
    if live_booking(db, application.id, invitation.stage_id) is not None:
        raise HTTPException(
            status_code=409, detail="This interview is already booked; reschedule it instead"
        )
    slot = _bookable_slot(db, invitation, slot_id)
    who = as_actor(actor)
    booking = _new_booking(invitation, slot, who.name)
    _insert(db, booking)
    record(
        db,
        who,
        "interview_booked",
        "application",
        application.id,
        _detail(booking, invitation.stage),
    )
    sync_stage(db, application, who)
    return booking


def _end(booking: InterviewBooking, status: BookingStatus, who: str, reason: str | None) -> None:
    booking.status = status
    booking.active_slot_id = None
    booking.active_key = None
    booking.ended_at = now()
    booking.ended_by = who
    booking.end_reason = reason


def _detail(booking: InterviewBooking, stage: InterviewStage, **extra) -> dict:
    return {
        "booking_id": booking.id,
        "stage_id": stage.id,
        "stage": stage.name,
        "slot_id": booking.slot_id,
        "starts_at": iso_utc(booking.starts_at),
        **extra,
    }


def check_candidate_window(booking: InterviewBooking) -> None:
    if booking.starts_at - now() < CHANGE_CUTOFF:
        raise HTTPException(
            status_code=409,
            detail="Changes are possible up to 12 hours before the interview. "
            "Please contact the recruiter.",
        )


def _reason(reason: str | None) -> str:
    text = (reason or "").strip()
    if len(text) < MIN_REASON:
        raise HTTPException(
            status_code=422, detail=f"A reason of at least {MIN_REASON} characters is required"
        )
    return text


def reschedule(
    db: Session,
    booking: InterviewBooking,
    slot_id: int,
    actor,
    by_candidate: bool,
    reason: str | None = None,
) -> InterviewBooking:
    """Move a live booking to another slot of the stage, in one transaction. The caller
    commits."""
    if not booking.is_live:
        raise HTTPException(status_code=409, detail="This interview is no longer booked")
    invitation = db.get(InterviewInvitation, booking.invitation_id)
    if by_candidate:
        check_candidate_window(booking)
        if invitation.candidate_reschedules >= CANDIDATE_RESCHEDULES:
            raise HTTPException(
                status_code=409,
                detail="You have already rescheduled this interview once. "
                "Please contact the recruiter.",
            )
    else:
        reason = _reason(reason)
    if slot_id == booking.slot_id:
        raise HTTPException(status_code=422, detail="Choose a different slot")
    slot = _bookable_slot(db, invitation, slot_id)
    who = as_actor(actor)
    old_slot, old_start = booking.slot_id, booking.starts_at
    _end(booking, BookingStatus.rescheduled, who.name, reason)
    db.flush()
    new = _new_booking(invitation, slot, who.name)
    _insert(db, new)
    booking.replaced_by_id = new.id
    if by_candidate:
        invitation.candidate_reschedules += 1
    record(
        db,
        who,
        "interview_rescheduled",
        "application",
        new.application_id,
        _detail(
            new,
            invitation.stage,
            from_booking_id=booking.id,
            from_slot_id=old_slot,
            from_starts_at=iso_utc(old_start),
            reason=reason,
            by_candidate=by_candidate,
        ),
    )
    return new


def cancel(
    db: Session, booking: InterviewBooking, actor, by_candidate: bool, reason: str | None = None
) -> None:
    if not booking.is_live:
        raise HTTPException(status_code=409, detail="This interview is no longer booked")
    if by_candidate:
        check_candidate_window(booking)
        reason = (reason or "").strip() or None
    else:
        reason = _reason(reason)
    who = as_actor(actor)
    _end(booking, BookingStatus.cancelled, who.name, reason)
    record(
        db,
        who,
        "interview_cancelled",
        "application",
        booking.application_id,
        _detail(booking, booking.stage, reason=reason, by_candidate=by_candidate),
    )
    db.flush()
    sync_stage(db, booking.application, who)


# ---------- stage ----------
def booking_complete(db: Session, booking: InterviewBooking) -> bool:
    """Every interviewer on the booking's panel has submitted a scorecard."""
    from .scorecard_service import submitted_by  # scorecards are built on bookings

    return bool(booking.panel_ids) and set(booking.panel_ids) <= submitted_by(db, booking.id)


def target_stage(db: Session, application: Application) -> ApplicationStage:
    live = live_bookings(db, application.id)
    if not live:
        return ApplicationStage.shortlisted
    invited = {i.stage_id for i in application.invitations}
    booked = {b.stage_id for b in live}
    if invited <= booked and all(booking_complete(db, b) for b in live):
        return ApplicationStage.interviewed
    return ApplicationStage.interview_scheduled


def sync_stage(db: Session, application: Application, actor="system") -> None:
    """shortlisted -> interview_scheduled at the first booking -> interviewed once every
    scorecard of every invited stage is in; cancelling every booking goes back to shortlisted."""
    if application.stage not in INTERVIEW_STAGES:
        return
    target = target_stage(db, application)
    if target == application.stage:
        return
    before = application.stage
    application.stage = target
    record(
        db,
        actor,
        "stage_changed",
        "application",
        application.id,
        {"from_stage": before.value, "to_stage": target.value, "via": "interviews"},
    )


# ---------- out ----------
def booking_out(booking: InterviewBooking, for_candidate: bool = False) -> dict:
    stage = booking.stage
    out = {
        "id": booking.id,
        "application_id": booking.application_id,
        "stage_id": stage.id,
        "stage": stage.name,
        "duration_minutes": stage.duration_minutes,
        "status": booking.status.value,
        "starts_at": iso_utc(booking.starts_at),
        "ends_at": iso_utc(booking.ends_at),
    }
    if for_candidate:
        out["can_change"] = booking.is_live and booking.starts_at - now() >= CHANGE_CUTOFF
        return out
    return {
        **out,
        "label": reference(booking.application_id),
        "panel_ids": booking.panel_ids,
        "slot_id": booking.slot_id,
        "booked_by": booking.booked_by,
        "created_at": iso_utc(booking.created_at),
        "ended_at": iso_utc(booking.ended_at),
        "ended_by": booking.ended_by,
        "end_reason": booking.end_reason,
        "starts_local": in_zone(booking.starts_at),
    }


# ---------- calendar file ----------
def _ics_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> list[str]:
    """RFC 5545 3.1: lines of at most 75 octets, continued with a leading space."""
    out, current = [], ""
    for char in line:
        limit = 75 if not out else 74
        if len((current + char).encode("utf-8")) > limit:
            out.append(current)
            current = char
        else:
            current += char
    out.append(current)
    return [out[0], *(" " + part for part in out[1:])]


def _stamp(value: datetime) -> str:
    return value.strftime("%Y%m%dT%H%M%SZ")


def ics(booking: InterviewBooking, audience: str, sequence: int = 0) -> str:
    """The interview as an iCalendar file. The interviewer copy names the candidate only by
    reference; neither copy has the candidate's name or contact details."""
    stage = booking.stage
    job_title = booking.application.job.title
    summary = f"Interview: {job_title} ({stage.name})"
    if audience == "interviewer":
        description = (
            f"Candidate {reference(booking.application_id)}. Stage: {stage.name}, "
            f"{stage.duration_minutes} minutes. The interview kit and the scorecard are in "
            f"CVere under My interviews."
        )
    else:
        description = (
            f"Your {stage.duration_minutes}-minute interview ({stage.name}) for {job_title}. "
            "You can reschedule once, or cancel, up to 12 hours before the start on your "
            "application status page."
        )
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//CVere//Interviews//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:cvere-interview-{booking.invitation_id}@cvere",
        f"DTSTAMP:{_stamp(now())}",
        f"DTSTART:{_stamp(booking.starts_at)}",
        f"DTEND:{_stamp(booking.ends_at)}",
        f"SEQUENCE:{sequence}",
        f"SUMMARY:{_ics_text(summary)}",
        f"DESCRIPTION:{_ics_text(description)}",
        "STATUS:CONFIRMED",
        "TRANSP:OPAQUE",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    folded = [part for line in lines for part in _fold(line)]
    return "\r\n".join(folded) + "\r\n"


def ics_sequence(db: Session, booking: InterviewBooking) -> int:
    """How many times the interview of this invitation was booked before this booking."""
    return len(
        db.scalars(
            select(InterviewBooking.id).where(
                InterviewBooking.invitation_id == booking.invitation_id,
                InterviewBooking.id < booking.id,
            )
        ).all()
    )


def ics_filename(booking: InterviewBooking) -> str:
    return f"interview-{reference(booking.application_id)}-{booking.stage_id}.ics"
