"""Stage 6: interview scorecards and how they are shown beside the CV-based assessment.

One scorecard per interviewer per booked interview. Per dimension the stage covers: a level 1-5
read against the dimension's anchors, or "not assessed", plus notes; then an overall
recommendation and a summary. Drafts save as often as the interviewer likes; a submitted
scorecard is locked, and only an admin can unlock it, with a reason.

Independence: an interviewer sees nobody else's scorecard for an interview until their own is
submitted. Recruiters and admins see every submitted scorecard, never drafts.

Bias guard: on submission the notes and the summary are checked with the fairness lint's word
lists. A match is shown to the interviewer with a request to revise; they may still submit, and
the warning is kept on the scorecard and in the audit log.

Interview evidence is shown next to the CV-based assessment and never changes it or the ranking.
"""

from dataclasses import dataclass
from statistics import mean

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.rubric.lint import find_terms

from . import auth
from .audit import record
from .models import (
    RECOMMENDATIONS,
    BookingStatus,
    DimensionScore,
    InterviewBooking,
    Scorecard,
    ScorecardStatus,
    User,
)

MAX_NOTES = 2000
MAX_SUMMARY = 4000
MIN_REASON = 10
DISAGREEMENT = 2  # levels this far apart between interviewers are flagged


def now():
    return auth.now()


# ---------- reading ----------
def scorecards_of_booking(db: Session, booking_id: int) -> list[Scorecard]:
    return list(
        db.scalars(
            select(Scorecard).where(Scorecard.booking_id == booking_id).order_by(Scorecard.id)
        ).all()
    )


def submitted_by(db: Session, booking_id: int) -> set[int]:
    return {
        s.interviewer_id
        for s in scorecards_of_booking(db, booking_id)
        if s.status == ScorecardStatus.submitted
    }


def own_scorecard(db: Session, booking_id: int, user_id: int) -> Scorecard | None:
    return db.scalars(
        select(Scorecard).where(
            Scorecard.booking_id == booking_id, Scorecard.interviewer_id == user_id
        )
    ).first()


def may_read_others(db: Session, booking: InterviewBooking, user: User) -> bool:
    """Staff always; an interviewer once their own scorecard for the interview is submitted."""
    if user.role.value in ("admin", "recruiter"):
        return True
    own = own_scorecard(db, booking.id, user.id)
    return own is not None and own.status == ScorecardStatus.submitted


# ---------- writing ----------
def _check_panel(booking: InterviewBooking, user: User) -> None:
    if user.id not in (booking.panel_ids or []):
        raise HTTPException(
            status_code=403, detail="Only the interviewers on this interview fill in scorecards"
        )


def _clean_ratings(booking: InterviewBooking, ratings: dict) -> dict:
    keys = list(booking.stage.dimension_keys)
    unknown = [k for k in ratings if k not in keys]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Not dimensions of this interview stage: {', '.join(unknown)}",
        )
    out = {}
    for key in keys:
        raw = ratings.get(key) or {}
        level = raw.get("level")
        if level is not None and (not isinstance(level, int) or not 1 <= level <= 5):
            raise HTTPException(status_code=422, detail=f"'{key}': the level must be 1 to 5")
        not_assessed = bool(raw.get("not_assessed")) and level is None
        notes = str(raw.get("notes") or "")
        if len(notes) > MAX_NOTES:
            raise HTTPException(
                status_code=422, detail=f"'{key}': notes are limited to {MAX_NOTES} characters"
            )
        out[key] = {"level": level, "not_assessed": not_assessed, "notes": notes}
    return out


def save_draft(
    db: Session,
    booking: InterviewBooking,
    user: User,
    ratings: dict,
    recommendation: str | None,
    summary: str,
) -> Scorecard:
    """Create or update the interviewer's draft. Raises HTTPException. The caller commits."""
    _check_panel(booking, user)
    if booking.status != BookingStatus.booked:
        raise HTTPException(status_code=409, detail="This interview is no longer booked")
    if recommendation is not None and recommendation not in RECOMMENDATIONS:
        raise HTTPException(status_code=422, detail="Unknown recommendation")
    if len(summary or "") > MAX_SUMMARY:
        raise HTTPException(
            status_code=422, detail=f"The summary is limited to {MAX_SUMMARY} characters"
        )
    card = own_scorecard(db, booking.id, user.id)
    if card is not None and card.status == ScorecardStatus.submitted:
        raise HTTPException(status_code=409, detail="This scorecard is submitted and locked")
    moment = now()
    first = card is None
    if first:
        card = Scorecard(
            booking_id=booking.id,
            application_id=booking.application_id,
            stage_id=booking.stage_id,
            interviewer_id=user.id,
            status=ScorecardStatus.draft,
            lint_warnings=[],
            created_at=moment,
        )
        db.add(card)
    card.ratings = _clean_ratings(booking, ratings or {})
    card.recommendation = recommendation
    card.summary = summary or ""
    card.updated_at = moment
    db.flush()
    record(
        db,
        user,
        "scorecard_started" if first else "scorecard_draft_saved",
        "application",
        booking.application_id,
        {"scorecard_id": card.id, "booking_id": booking.id, "stage_id": booking.stage_id},
    )
    return card


def lint_scorecard(card: Scorecard, names: dict[str, str]) -> list[dict]:
    """Protected-attribute and pedigree terms in the notes and the summary."""
    found = []
    texts = [(names.get(k, k), r.get("notes") or "") for k, r in card.ratings.items()]
    texts.append(("Summary", card.summary or ""))
    for where, text in texts:
        for term, kind in find_terms(text):
            found.append({"where": where, "term": term, "kind": kind})
    return found


def missing_for_submit(card: Scorecard) -> list[str]:
    problems = [
        key
        for key, r in card.ratings.items()
        if r.get("level") is None and not r.get("not_assessed")
    ]
    out = []
    if problems:
        out.append("Give a level or mark 'not assessed' for: " + ", ".join(problems))
    if card.recommendation not in RECOMMENDATIONS:
        out.append("Choose an overall recommendation")
    return out


@dataclass
class SubmitResult:
    submitted: bool
    warnings: list[dict]


def submit(
    db: Session,
    booking: InterviewBooking,
    user: User,
    names: dict[str, str],
    confirm: bool,
    kit_id: int | None,
    kit_version: int | None,
) -> SubmitResult:
    """Lock the draft. With lint warnings and no `confirm`, nothing is locked: the warnings are
    returned (and recorded) so the interviewer can revise. Raises HTTPException."""
    _check_panel(booking, user)
    card = own_scorecard(db, booking.id, user.id)
    if card is None:
        raise HTTPException(status_code=409, detail="Save the scorecard before submitting it")
    if card.status == ScorecardStatus.submitted:
        raise HTTPException(status_code=409, detail="This scorecard is already submitted")
    problems = missing_for_submit(card)
    if problems:
        raise HTTPException(status_code=422, detail="; ".join(problems))
    warnings = lint_scorecard(card, names)
    detail = {"scorecard_id": card.id, "booking_id": booking.id, "stage_id": booking.stage_id}
    if warnings and not confirm:
        record(
            db,
            user,
            "scorecard_lint_warning",
            "application",
            booking.application_id,
            {**detail, "warnings": warnings},
        )
        return SubmitResult(False, warnings)
    card.status = ScorecardStatus.submitted
    card.submitted_at = now()
    card.updated_at = card.submitted_at
    card.lint_warnings = warnings
    card.kit_id = kit_id
    card.kit_version = kit_version
    record(
        db,
        user,
        "scorecard_submitted",
        "application",
        booking.application_id,
        {
            **detail,
            "recommendation": card.recommendation,
            "kit_version": kit_version,
            "lint_warnings": warnings,
            "submitted_despite_warnings": bool(warnings),
        },
    )
    db.flush()
    return SubmitResult(True, warnings)


def unlock(db: Session, card: Scorecard, user: User, reason: str) -> Scorecard:
    text = (reason or "").strip()
    if len(text) < MIN_REASON:
        raise HTTPException(
            status_code=422, detail=f"A reason of at least {MIN_REASON} characters is required"
        )
    if card.status != ScorecardStatus.submitted:
        raise HTTPException(status_code=409, detail="Only a submitted scorecard can be unlocked")
    card.status = ScorecardStatus.draft
    card.unlocked_at = now()
    card.unlocked_by = user.full_name
    card.unlock_reason = text
    record(
        db,
        user,
        "scorecard_unlocked",
        "application",
        card.application_id,
        {"scorecard_id": card.id, "booking_id": card.booking_id, "reason": text},
    )
    db.flush()
    return card


def scorecard_out(card: Scorecard) -> dict:
    return {
        "id": card.id,
        "booking_id": card.booking_id,
        "stage_id": card.stage_id,
        "interviewer_id": card.interviewer_id,
        "interviewer": card.interviewer.full_name,
        "status": card.status.value,
        "ratings": card.ratings,
        "recommendation": card.recommendation,
        "summary": card.summary,
        "kit_id": card.kit_id,
        "kit_version": card.kit_version,
        "lint_warnings": card.lint_warnings,
        "updated_at": card.updated_at,
        "submitted_at": card.submitted_at,
        "unlocked_at": card.unlocked_at,
        "unlocked_by": card.unlocked_by,
        "unlock_reason": card.unlock_reason,
    }


# ---------- side by side ----------
def aggregate(dimensions: list[dict], cv: dict[str, dict], cards: list[dict]) -> list[dict]:
    """Per dimension: the CV-based level, each interviewer's level and the mean, the spread
    between interviewers and whether they disagree (levels 2 or more apart).

    `dimensions` are rubric dimensions ({"key", "name"}) in order, `cv` maps a key to the stored
    CV-based {"level", "confidence"}, and `cards` are submitted scorecards as `scorecard_out`
    gives them, with "stage" added. Pure: it changes nothing it is given."""
    out = []
    for dim in dimensions:
        key = dim["key"]
        given = []
        not_assessed = []
        for card in cards:
            rating = card["ratings"].get(key)
            if rating is None:
                continue
            entry = {
                "scorecard_id": card["id"],
                "interviewer": card["interviewer"],
                "stage": card.get("stage"),
                "level": rating.get("level"),
                "notes": rating.get("notes") or "",
            }
            if rating.get("level") is None:
                not_assessed.append(entry)
            else:
                given.append(entry)
        if not given and not not_assessed:
            continue
        levels = [g["level"] for g in given]
        spread = (max(levels) - min(levels)) if len(levels) >= 2 else 0
        cv_row = cv.get(key) or {}
        out.append(
            {
                "key": key,
                "name": dim.get("name", key),
                "cv_level": cv_row.get("level"),
                "cv_confidence": cv_row.get("confidence"),
                "interview": given,
                "not_assessed": not_assessed,
                "mean": round(mean(levels), 2) if levels else None,
                "spread": spread,
                "disagree": spread >= DISAGREEMENT,
            }
        )
    return out


def cv_levels(db: Session, application_id: int) -> dict[str, dict]:
    return {
        s.dimension: {"level": s.level, "confidence": s.confidence}
        for s in db.scalars(
            select(DimensionScore).where(DimensionScore.application_id == application_id)
        ).all()
    }
