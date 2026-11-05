"""Stage 4: recruiter decisions on ranked candidates.

Stage moves: screened -> shortlisted | rejected, shortlisted -> screened (undo) and rejected ->
screened (undo_reject). Anything else is refused. Undoing a rejection always needs a written
reason, since it reopens a candidate the recruiter had closed. A decision that disagrees with
the suggestion (shortlisting someone who was not suggested, or rejecting someone who was) needs a
written reason of at least MIN_REASON characters. Every decision is stored with the snapshot the
recruiter was looking at and written to the audit log.
"""

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import Actor, as_actor, record
from .models import Application, ApplicationStage, ShortlistDecision, User
from .ranking_service import latest_snapshot

MIN_REASON = 10
DECISIONS = ("shortlist", "reject", "undo", "undo_reject")
ALWAYS_NEEDS_REASON = ("undo_reject",)

# decision -> (stage required, stage after, audit action)
TRANSITIONS = {
    "shortlist": (ApplicationStage.screened, ApplicationStage.shortlisted, "candidate_shortlisted"),
    "reject": (ApplicationStage.screened, ApplicationStage.rejected, "candidate_rejected"),
    "undo": (ApplicationStage.shortlisted, ApplicationStage.screened, "shortlist_undone"),
    "undo_reject": (ApplicationStage.rejected, ApplicationStage.screened, "rejection_undone"),
}


@dataclass
class Problem:
    status: int
    detail: str


def disagrees(decision: str, suggested: bool) -> bool:
    return (decision == "shortlist" and not suggested) or (decision == "reject" and suggested)


def check_decision(
    application: Application, decision: str, reason: str | None, suggested: bool
) -> Problem | None:
    """Why this decision cannot be made, or None if it can."""
    required, _, _ = TRANSITIONS[decision]
    if decision == "undo_reject" and application.decisions:
        return Problem(
            409,
            f"Application {application.id} was rejected after its interviews; "
            "that decision is changed through a review request, not undone here",
        )
    if application.stage != required:
        return Problem(
            409,
            f"Application {application.id} is '{application.stage.value}'; "
            f"it must be '{required.value}' to {decision}",
        )
    needs_reason = decision in ALWAYS_NEEDS_REASON or disagrees(decision, suggested)
    if needs_reason and len((reason or "").strip()) < MIN_REASON:
        what = {
            "shortlist": "shortlisting someone who was not suggested",
            "reject": "rejecting someone who was suggested",
            "undo_reject": "undoing a rejection",
        }[decision]
        return Problem(
            422,
            f"A reason of at least {MIN_REASON} characters is required for {what} "
            f"(application {application.id})",
        )
    return None


def apply_decision(
    db: Session,
    application: Application,
    decision: str,
    actor: Actor,
    reason: str | None,
    snapshot_id: int | None,
    suggested: bool,
) -> ShortlistDecision:
    """Move the stage, store the decision and audit it. The caller has checked it and commits."""
    _, after, action = TRANSITIONS[decision]
    before = application.stage
    application.stage = after
    reason = (reason or "").strip() or None
    row = ShortlistDecision(
        application_id=application.id,
        job_id=application.job_id,
        decision=decision,
        decided_by=actor.name,
        reason=reason,
        snapshot_id=snapshot_id,
        suggested=suggested,
    )
    db.add(row)
    record(
        db,
        actor,
        action,
        "application",
        application.id,
        {
            "snapshot_id": snapshot_id,
            "suggested": suggested,
            "reason": reason,
            "from_stage": before.value,
            "to_stage": after.value,
        },
    )
    return row


def decide_many(
    db: Session,
    job_id: int,
    application_ids: list[int],
    decision: str,
    actor: Actor | User,
    reason: str | None,
) -> list[ShortlistDecision]:
    """Decide on several applications of one job, all or none. Raises HTTPException."""
    ids = list(dict.fromkeys(application_ids))
    snapshot = latest_snapshot(db, job_id)
    suggested_ids = set(snapshot.suggested_ids) if snapshot else set()
    applications = {
        a.id: a
        for a in db.scalars(
            select(Application).where(Application.id.in_(ids), Application.job_id == job_id)
        ).all()
    }
    missing = [i for i in ids if i not in applications]
    if missing:
        raise HTTPException(
            status_code=404, detail=f"Not applications of this job: {', '.join(map(str, missing))}"
        )
    problems = [
        p
        for i in ids
        if (p := check_decision(applications[i], decision, reason, i in suggested_ids))
    ]
    if problems:
        status = 409 if any(p.status == 409 for p in problems) else 422
        raise HTTPException(status_code=status, detail="; ".join(p.detail for p in problems))
    return [
        apply_decision(
            db,
            applications[i],
            decision,
            as_actor(actor),
            reason,
            snapshot.id if snapshot else None,
            i in suggested_ids,
        )
        for i in ids
    ]
