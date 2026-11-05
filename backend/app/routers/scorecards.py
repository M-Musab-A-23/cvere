"""Stage 6: the interview page, scorecards, the interviewer's list and the results beside the
CV-based assessment."""

from datetime import UTC

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..access import is_staff
from ..db import get_db
from ..interview_service import kit_is_stale, kit_out, latest_kit
from ..models import (
    Application,
    BookingStatus,
    InterviewBooking,
    InterviewKit,
    InterviewStage,
    KitStatus,
    Scorecard,
    ScorecardStatus,
    User,
)
from ..ranking_service import reference
from ..scheduling_service import DEFAULT_ZONE, booking_out, in_zone, now, sync_stage, zone
from ..scorecard_service import (
    aggregate,
    cv_levels,
    may_read_others,
    own_scorecard,
    save_draft,
    scorecard_out,
    scorecards_of_booking,
    submit,
    unlock,
)
from .interview_plan import rubric_dimensions

router = APIRouter(prefix="/api", tags=["scorecards"])


class ScorecardBody(BaseModel):
    ratings: dict[str, dict] = Field(default_factory=dict)
    recommendation: str | None = None
    summary: str = ""


class SubmitBody(BaseModel):
    confirm: bool = False  # submit even though the bias guard found terms to revise
    kit_id: int | None = None


class UnlockBody(BaseModel):
    reason: str = Field(default="", max_length=1000)


def _booking_for(db: Session, booking_id: int, user: User) -> InterviewBooking:
    """The booking, if the user is on its panel or is staff; 404 otherwise."""
    booking = db.get(InterviewBooking, booking_id)
    if booking is None or (not is_staff(user) and user.id not in (booking.panel_ids or [])):
        raise HTTPException(status_code=404, detail="Interview not found")
    return booking


def _stage_dimensions(db: Session, stage: InterviewStage) -> list[dict]:
    dims = {d["key"]: d for d in rubric_dimensions(db, stage.job_id)}
    return [
        {
            "key": key,
            "name": dims[key]["name"],
            "description": dims[key].get("description", ""),
            "anchors": dims[key].get("anchors", []),
        }
        for key in stage.dimension_keys
        if key in dims
    ]


def _names(db: Session, stage: InterviewStage) -> dict[str, str]:
    return {d["key"]: d["name"] for d in _stage_dimensions(db, stage)}


@router.get("/interview-bookings/{booking_id}")
def interview_page(
    booking_id: int,
    time_zone: str = DEFAULT_ZONE,
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    """Everything the interview page shows: the candidate's reference (never the identity), the
    stage, the kit, the anchors and the user's own scorecard."""
    zone(time_zone)
    booking = _booking_for(db, booking_id, user)
    stage = booking.stage
    kit = latest_kit(db, booking.application_id, stage.id)
    mine = own_scorecard(db, booking.id, user.id)
    on_panel = user.id in (booking.panel_ids or [])
    return {
        "booking": booking_out(booking),
        "starts_local": in_zone(booking.starts_at, time_zone),
        "time_zone": time_zone,
        "label": reference(booking.application_id),
        "job_title": booking.application.job.title,
        "stage": {
            "id": stage.id,
            "name": stage.name,
            "duration_minutes": stage.duration_minutes,
        },
        "dimensions": _stage_dimensions(db, stage),
        "kit": kit_out(kit, None, kit_is_stale(db, kit))
        if kit and kit.status == KitStatus.ready
        else None,
        "kit_status": kit.status.value if kit else None,
        "on_panel": on_panel,
        "scorecard": scorecard_out(mine) if mine else None,
        "others_visible": may_read_others(db, booking, user),
    }


@router.put("/interview-bookings/{booking_id}/scorecard")
def save_scorecard(
    booking_id: int,
    body: ScorecardBody,
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    """Save the draft (the page autosaves). Locked once submitted."""
    booking = _booking_for(db, booking_id, user)
    card = save_draft(db, booking, user, body.ratings, body.recommendation, body.summary)
    db.commit()
    return scorecard_out(card)


@router.post("/interview-bookings/{booking_id}/scorecard/submit")
def submit_scorecard(
    booking_id: int,
    body: SubmitBody = SubmitBody(),
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    booking = _booking_for(db, booking_id, user)
    kit = latest_kit(db, booking.application_id, booking.stage_id)
    kit_id = body.kit_id or (kit.id if kit else None)
    kit_version = None
    if kit_id is not None:
        used = db.get(InterviewKit, kit_id)
        if used is None or used.application_id != booking.application_id:
            raise HTTPException(status_code=422, detail="Not a kit of this interview")
        kit_version = used.version
    result = submit(
        db,
        booking,
        user,
        _names(db, booking.stage),
        body.confirm,
        kit_id,
        kit_version,
    )
    if result.submitted:
        sync_stage(db, booking.application, user)
    db.commit()
    card = own_scorecard(db, booking.id, user.id)
    return {
        "submitted": result.submitted,
        "warnings": result.warnings,
        "message": (
            "Your notes or summary mention "
            + ", ".join(sorted({w["term"] for w in result.warnings}))
            + ". Interview evidence must be about the job. Please revise, or submit anyway; "
            "the warning is recorded."
        )
        if result.warnings
        else None,
        "scorecard": scorecard_out(card),
    }


@router.get("/interview-bookings/{booking_id}/scorecards")
def booking_scorecards(
    booking_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)
):
    """The submitted scorecards of this interview. An interviewer must submit their own first."""
    booking = _booking_for(db, booking_id, user)
    if not may_read_others(db, booking, user):
        raise HTTPException(
            status_code=403,
            detail="Submit your own scorecard first; the others stay hidden until then",
        )
    return [
        scorecard_out(c)
        for c in scorecards_of_booking(db, booking.id)
        if c.status == ScorecardStatus.submitted
    ]


@router.post("/scorecards/{scorecard_id}/unlock")
def unlock_scorecard(
    scorecard_id: int,
    body: UnlockBody,
    user: User = Depends(auth.admin_only),
    db: Session = Depends(get_db),
):
    card = db.get(Scorecard, scorecard_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Scorecard not found")
    unlock(db, card, user, body.reason)
    sync_stage(db, db.get(Application, card.application_id), user)
    db.commit()
    return scorecard_out(card)


@router.get("/applications/{application_id}/interview-results", dependencies=[Depends(auth.staff)])
def interview_results(application_id: int, db: Session = Depends(get_db)):
    """Per dimension, the CV-based level beside each interviewer's level and the mean, the spread
    and the disagreement flag; and each scorecard's recommendation. Nothing here changes the
    assessment or the ranking."""
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    bookings = db.scalars(
        select(InterviewBooking)
        .where(
            InterviewBooking.application_id == application_id,
            InterviewBooking.status == BookingStatus.booked,
        )
        .order_by(InterviewBooking.starts_at)
    ).all()
    cards, pending = [], []
    for booking in bookings:
        done = {}
        for card in scorecards_of_booking(db, booking.id):
            if card.status == ScorecardStatus.submitted:
                cards.append({**scorecard_out(card), "stage": booking.stage.name})
                done[card.interviewer_id] = True
        for person in booking.panel_ids or []:
            if person not in done:
                waiting = db.get(User, person)
                pending.append(
                    {
                        "booking_id": booking.id,
                        "stage": booking.stage.name,
                        "interviewer": waiting.full_name if waiting else str(person),
                    }
                )
    dimensions = rubric_dimensions(db, application.job_id)
    return {
        "application_id": application_id,
        "stage": application.stage.value,
        "bookings": [booking_out(b) for b in bookings],
        "dimensions": aggregate(dimensions, cv_levels(db, application_id), cards),
        "recommendations": [
            {
                "scorecard_id": c["id"],
                "interviewer": c["interviewer"],
                "stage": c["stage"],
                "recommendation": c["recommendation"],
                "summary": c["summary"],
                "lint_warnings": c["lint_warnings"],
                "kit_version": c["kit_version"],
                "submitted_at": c["submitted_at"],
            }
            for c in cards
        ],
        "pending": pending,
        "note": "Interview levels are shown beside the CV-based assessment and are not merged "
        "into it; the ranking is unchanged.",
    }


@router.get("/my-interviews")
def my_interviews(
    time_zone: str = DEFAULT_ZONE,
    user: User = Depends(auth.anyone),
    db: Session = Depends(get_db),
):
    """The interviews the user sits on: today's first, then the upcoming ones, then the past."""
    tz = zone(time_zone)
    moment = now()
    live = db.scalars(
        select(InterviewBooking)
        .where(InterviewBooking.status == BookingStatus.booked)
        .order_by(InterviewBooking.starts_at)
    ).all()
    mine = [b for b in live if user.id in (b.panel_ids or [])]
    today = moment.replace(tzinfo=UTC).astimezone(tz).date()

    def row(b: InterviewBooking) -> dict:
        card = own_scorecard(db, b.id, user.id)
        kit = latest_kit(db, b.application_id, b.stage_id)
        return {
            **booking_out(b),
            "job_title": b.application.job.title,
            "starts_local": in_zone(b.starts_at, time_zone),
            "kit_ready": bool(kit and kit.status == KitStatus.ready),
            "scorecard_status": card.status.value if card else None,
        }

    def on_day(b: InterviewBooking) -> bool:
        return b.starts_at.replace(tzinfo=UTC).astimezone(tz).date() == today

    return {
        "time_zone": time_zone,
        "today": [row(b) for b in mine if on_day(b)],
        "upcoming": [row(b) for b in mine if not on_day(b) and b.ends_at > moment],
        "past": [row(b) for b in reversed(mine) if not on_day(b) and b.ends_at <= moment],
    }
