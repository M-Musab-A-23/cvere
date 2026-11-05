"""Stage 7: the decision on an interviewed candidate.

A recruiter or admin looks at the decision packet (agents/decision/packet.py) and records one of
three outcomes:

* reject and hold are final at once: reject -> stage "rejected", hold -> stage "on_hold" (and
  back to "interviewed" when the hold is released);
* offer needs a second person: the proposer's offer waits in "decision_pending" until an admin who
  is not the proposer approves it ("offered") or returns it with a note (back to "interviewed").

A decision that goes against what most interviewers recommended (an offer when most said no, a
rejection when most said yes) needs an explicit confirmation and a reason that says so; it is
flagged in the audit log and on the dashboard.

Stage moves are made only through `move`, which holds the one table of allowed moves; any other
move is refused with 409.
"""

import re
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.decision.packet import against_panel, build_packet

from . import auth
from .audit import record
from .config import settings
from .models import (
    Application,
    ApplicationStage,
    Assessment,
    BookingStatus,
    Decision,
    DecisionOutcome,
    DecisionStatus,
    DimensionScore,
    EvidenceRecord,
    InterviewBooking,
    InterviewKit,
    Scorecard,
    ScorecardStatus,
    User,
)
from .ranking_service import reference
from .routers.interview_plan import rubric_dimensions
from .scorecard_service import scorecard_out

MIN_REASON = 20
MIN_NOTE = 10
HOLD_ATTENTION_DAYS = 7
PANEL_WORDS = re.compile(r"\b(panel|interviewers?)\b", re.IGNORECASE)

Stage = ApplicationStage
# (from, to): the only stage moves of the decision flow. A withdrawn or expired offer and a
# returned offer go back to "interviewed", so that a new decision can be made.
MOVES = {
    (Stage.interviewed, Stage.decision_pending): "offer proposed",
    (Stage.decision_pending, Stage.offered): "offer approved",
    (Stage.decision_pending, Stage.interviewed): "offer returned",
    (Stage.interviewed, Stage.rejected): "rejected",
    (Stage.interviewed, Stage.on_hold): "put on hold",
    (Stage.on_hold, Stage.interviewed): "hold released",
    (Stage.offered, Stage.hired): "offer accepted",
    (Stage.offered, Stage.offer_declined): "offer declined",
    (Stage.offered, Stage.interviewed): "offer withdrawn or expired",
    (Stage.rejected, Stage.interviewed): "decision reopened after a review",
}


def now() -> datetime:
    return auth.now()


def move(
    db: Session, application: Application, to: ApplicationStage, actor, via: str, **detail
) -> None:
    """Change the stage by one of the allowed moves and audit it. Raises HTTPException 409."""
    before = application.stage
    if (before, to) not in MOVES:
        raise HTTPException(
            status_code=409,
            detail=f"Application {application.id} is '{before.value}'; it cannot move to "
            f"'{to.value}'",
        )
    application.stage = to
    record(
        db,
        actor,
        "stage_changed",
        "application",
        application.id,
        {"from_stage": before.value, "to_stage": to.value, "via": via, **detail},
    )


# ---------- the packet ----------
def submitted_cards(db: Session, application_id: int) -> list[dict]:
    """Submitted scorecards of the live interviews, oldest interview first, with the stage."""
    bookings = db.scalars(
        select(InterviewBooking)
        .where(
            InterviewBooking.application_id == application_id,
            InterviewBooking.status == BookingStatus.booked,
        )
        .order_by(InterviewBooking.starts_at, InterviewBooking.id)
    ).all()
    cards = []
    for booking in bookings:
        rows = db.scalars(
            select(Scorecard)
            .where(
                Scorecard.booking_id == booking.id,
                Scorecard.status == ScorecardStatus.submitted,
            )
            .order_by(Scorecard.id)
        ).all()
        cards += [{**scorecard_out(c), "stage": booking.stage.name} for c in rows]
    return cards


def _claims(db: Session, application: Application) -> list[dict]:
    flags = application.assessment.flags if application.assessment else []
    wanted = {
        f["claim_id"]: f["type"]
        for f in flags or []
        if f.get("type") in ("ownership_check", "contradicted_claim") and f.get("claim_id")
    }
    if not wanted:
        return []
    text = {
        e.claim_id: e.claim
        for e in db.scalars(
            select(EvidenceRecord).where(EvidenceRecord.application_id == application.id)
        ).all()
        if e.claim_id in wanted
    }
    return [{"claim_id": c, "type": t, "text": text.get(c, "")} for c, t in wanted.items()]


def _kit_questions(db: Session, application_id: int, cards: list[dict]) -> list[dict]:
    """The questions that targeted a claim, from the kit versions the interviewers used (or, if
    a scorecard names none, the latest kit of each stage)."""
    kits = {}
    used = {c["kit_id"] for c in cards if c.get("kit_id")}
    if not used:
        for kit in db.scalars(
            select(InterviewKit)
            .where(InterviewKit.application_id == application_id)
            .order_by(InterviewKit.version)
        ).all():
            kits[kit.stage_id] = kit
        chosen = list(kits.values())
    else:
        chosen = [k for k in (db.get(InterviewKit, i) for i in used) if k is not None]
    return [
        {"claim_id": q["claim_id"], "dimension_key": d["key"]}
        for kit in chosen
        for d in kit.dimensions
        for q in d.get("questions", [])
        if q.get("claim_id")
    ]


def gather_packet(db: Session, application: Application) -> dict:
    cards = submitted_cards(db, application.id)
    cv = {
        s.dimension: {"level": s.level, "confidence": s.confidence, "citations": len(s.citations)}
        for s in db.scalars(
            select(DimensionScore).where(DimensionScore.application_id == application.id)
        ).all()
    }
    assessment = db.scalars(
        select(Assessment).where(Assessment.application_id == application.id)
    ).first()
    packet = build_packet(
        rubric_dimensions(db, application.job_id),
        cv,
        cards,
        _claims(db, application),
        _kit_questions(db, application.id, cards),
        settings.decision_interview_weight,
        settings.decision_cv_weight,
    )
    packet["application_id"] = application.id
    packet["label"] = reference(application.id)
    packet["job_title"] = application.job.title
    packet["cv_fit"] = assessment.fit_adjusted if assessment else None
    packet["scorecards"] = len(cards)
    return packet


# ---------- decisions ----------
def decisions_of(db: Session, application_id: int) -> list[Decision]:
    return list(
        db.scalars(
            select(Decision)
            .where(Decision.application_id == application_id)
            .order_by(Decision.id.desc())
        ).all()
    )


def latest_decision(db: Session, application_id: int) -> Decision | None:
    rows = decisions_of(db, application_id)
    return rows[0] if rows else None


def decision_out(decision: Decision | None, packet: bool = False) -> dict | None:
    if decision is None:
        return None
    out = {
        "id": decision.id,
        "application_id": decision.application_id,
        "outcome": decision.outcome.value,
        "reason": decision.reason,
        "proposed_by": decision.proposed_by,
        "proposed_by_id": decision.proposed_by_id,
        "proposed_at": decision.proposed_at,
        "status": decision.status.value,
        "against_panel": decision.against_panel,
        "approved_by": decision.approved_by,
        "approved_at": decision.approved_at,
        "approval_note": decision.approval_note,
    }
    if packet:
        out["packet"] = decision.packet
    return out


def propose(
    db: Session,
    application: Application,
    user: User,
    outcome: str,
    reason: str,
    confirm_against_panel: bool,
) -> Decision:
    """Record a decision on an interviewed candidate. Raises HTTPException. The caller commits."""
    if outcome not in {o.value for o in DecisionOutcome}:
        raise HTTPException(status_code=422, detail="The outcome is offer, reject or hold")
    kind = DecisionOutcome(outcome)
    target = {
        DecisionOutcome.offer: Stage.decision_pending,
        DecisionOutcome.reject: Stage.rejected,
        DecisionOutcome.hold: Stage.on_hold,
    }[kind]
    if application.stage != Stage.interviewed:
        raise HTTPException(
            status_code=409,
            detail=f"Application {application.id} is '{application.stage.value}'; "
            "a decision can be made only once it is 'interviewed'",
        )
    text = (reason or "").strip()
    if len(text) < MIN_REASON:
        raise HTTPException(
            status_code=422,
            detail=f"A reason of at least {MIN_REASON} characters is required",
        )
    packet = gather_packet(db, application)
    majority = packet["panel_majority"]
    against = against_panel(outcome, majority)
    if against:
        if not confirm_against_panel:
            raise HTTPException(
                status_code=409,
                detail="This decision goes against what most interviewers recommended "
                f"(most said {'no' if majority == 'no' else 'yes'}). Confirm it to continue.",
            )
        if not PANEL_WORDS.search(text):
            raise HTTPException(
                status_code=422,
                detail="The reason must say that this decision goes against the panel's "
                "recommendation (mention the panel or the interviewers)",
            )
    moment = now()
    final = kind != DecisionOutcome.offer
    decision = Decision(
        application_id=application.id,
        outcome=kind,
        reason=text,
        proposed_by=user.full_name,
        proposed_by_id=user.id,
        proposed_at=moment,
        packet=packet,
        status=DecisionStatus.final if final else DecisionStatus.proposed,
        against_panel=against,
    )
    db.add(decision)
    db.flush()
    detail = {
        "decision_id": decision.id,
        "outcome": outcome,
        "reason": text,
        "against_panel": against,
        "panel_majority": majority,
        "combined_fit": packet["combined_fit"],
    }
    record(
        db,
        user,
        "decision_proposed" if not final else "decision_made",
        "application",
        application.id,
        detail,
    )
    if against:
        record(db, user, "decision_against_panel", "application", application.id, detail)
    move(db, application, target, user, f"decision {outcome}", decision_id=decision.id)
    return decision


def _pending(db: Session, decision: Decision) -> Application:
    application = db.get(Application, decision.application_id)
    if (
        decision.outcome != DecisionOutcome.offer
        or decision.status != DecisionStatus.proposed
        or application.stage != Stage.decision_pending
    ):
        raise HTTPException(status_code=409, detail="This offer is not waiting for approval")
    return application


def approve(db: Session, decision: Decision, user: User, note: str | None) -> Decision:
    """An admin other than the proposer approves the offer. Raises HTTPException."""
    application = _pending(db, decision)
    if user.role.value != "admin":
        raise HTTPException(status_code=403, detail="Only an admin approves an offer")
    if user.id == decision.proposed_by_id:
        raise HTTPException(
            status_code=403,
            detail="You proposed this offer; another admin has to approve it",
        )
    decision.status = DecisionStatus.approved
    decision.approved_by = user.full_name
    decision.approved_by_id = user.id
    decision.approved_at = now()
    decision.approval_note = (note or "").strip() or None
    record(
        db,
        user,
        "offer_approved",
        "application",
        application.id,
        {
            "decision_id": decision.id,
            "note": decision.approval_note,
            "against_panel": decision.against_panel,
        },
    )
    move(db, application, Stage.offered, user, "offer approved", decision_id=decision.id)
    return decision


def return_offer(db: Session, decision: Decision, user: User, note: str) -> Decision:
    application = _pending(db, decision)
    if user.role.value != "admin":
        raise HTTPException(status_code=403, detail="Only an admin returns an offer")
    if user.id == decision.proposed_by_id:
        raise HTTPException(
            status_code=403, detail="You proposed this offer; another admin has to review it"
        )
    text = (note or "").strip()
    if len(text) < MIN_NOTE:
        raise HTTPException(
            status_code=422, detail=f"A note of at least {MIN_NOTE} characters is required"
        )
    decision.status = DecisionStatus.returned
    decision.approved_by = user.full_name
    decision.approved_by_id = user.id
    decision.approved_at = now()
    decision.approval_note = text
    record(
        db,
        user,
        "offer_returned",
        "application",
        application.id,
        {"decision_id": decision.id, "note": text},
    )
    move(db, application, Stage.interviewed, user, "offer returned", decision_id=decision.id)
    return decision


def release_hold(db: Session, application: Application, user: User, note: str | None) -> None:
    if application.stage != Stage.on_hold:
        raise HTTPException(status_code=409, detail=f"Application {application.id} is not on hold")
    record(
        db,
        user,
        "hold_released",
        "application",
        application.id,
        {"note": (note or "").strip() or None},
    )
    move(db, application, Stage.interviewed, user, "hold released")


def pending_offers(db: Session) -> list[Decision]:
    return list(
        db.scalars(
            select(Decision)
            .where(
                Decision.outcome == DecisionOutcome.offer,
                Decision.status == DecisionStatus.proposed,
            )
            .order_by(Decision.id)
        ).all()
    )
