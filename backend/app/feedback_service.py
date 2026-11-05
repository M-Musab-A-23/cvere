"""Stage 7: feedback for a candidate rejected after the interviews.

When a rejection is final the recruiter prepares feedback: two strengths and two development
areas made from the decision's packet (agents/decision/feedback.py). The recruiter edits it and
approves it; only an approved feedback is shown on the status page, and an edit sends it back to
draft. Every step is in the audit log.
"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.decision.feedback import MAX_ITEM_CHARS, generate, lint_feedback

from . import auth
from .audit import record
from .models import (
    Application,
    ApplicationStage,
    CandidateFeedback,
    Decision,
    DecisionOutcome,
    DecisionStatus,
    FeedbackStatus,
    User,
)
from .routers.interview_plan import rubric_dimensions


def now():
    return auth.now()


def rejection_of(db: Session, application: Application) -> Decision:
    """The final rejection after the interviews, or 409."""
    decision = db.scalars(
        select(Decision)
        .where(
            Decision.application_id == application.id,
            Decision.outcome == DecisionOutcome.reject,
            Decision.status == DecisionStatus.final,
        )
        .order_by(Decision.id.desc())
    ).first()
    if application.stage != ApplicationStage.rejected or decision is None:
        raise HTTPException(
            status_code=409,
            detail="Feedback can be prepared once a rejection after the interviews is final",
        )
    return decision


def feedback_of(db: Session, application_id: int) -> CandidateFeedback | None:
    return db.scalars(
        select(CandidateFeedback).where(CandidateFeedback.application_id == application_id)
    ).first()


def _interviewers(decision: Decision) -> tuple[str, ...]:
    names = {
        i["interviewer"]
        for row in (decision.packet or {}).get("dimensions", [])
        for i in row.get("interview", []) + row.get("not_assessed", [])
    }
    return tuple(sorted(names))


def prepare(db: Session, application: Application, user: User) -> CandidateFeedback:
    """Generate (or regenerate) the draft. Raises HTTPException. The caller commits."""
    decision = rejection_of(db, application)
    parts = generate(
        decision.packet or {}, rubric_dimensions(db, application.job_id), _interviewers(decision)
    )
    if not parts["strengths"] and not parts["development"]:
        raise HTTPException(
            status_code=409, detail="The packet has no scored dimension to build feedback from"
        )
    row = feedback_of(db, application.id)
    if row is None:
        row = CandidateFeedback(application_id=application.id, decision_id=decision.id)
        db.add(row)
    row.decision_id = decision.id
    row.strengths = parts["strengths"]
    row.development = parts["development"]
    row.status = FeedbackStatus.draft
    row.edited = False
    row.prepared_by = user.full_name
    row.prepared_at = now()
    row.approved_by = None
    row.approved_at = None
    db.flush()
    record(
        db,
        user,
        "feedback_prepared",
        "application",
        application.id,
        {"feedback_id": row.id, "decision_id": decision.id},
    )
    return row


def _clean(items: list, existing: list, names: tuple[str, ...], what: str) -> list[dict]:
    """The edited texts, one per existing item (the dimension stays as it was)."""
    if len(items) != len(existing):
        raise HTTPException(
            status_code=422, detail=f"Keep the same number of {what} (you cannot add or remove)"
        )
    out = []
    for text, old in zip(items, existing, strict=True):
        text = " ".join(str(text or "").split())
        if not text:
            raise HTTPException(status_code=422, detail=f"A {what[:-1]} cannot be empty")
        if len(text) > MAX_ITEM_CHARS:
            raise HTTPException(
                status_code=422, detail=f"Keep each point under {MAX_ITEM_CHARS} characters"
            )
        problems = lint_feedback(text, names)
        if problems:
            raise HTTPException(
                status_code=422,
                detail="This feedback cannot be shown to a candidate: " + ", ".join(problems),
            )
        out.append({**old, "text": text})
    return out


def edit(
    db: Session, row: CandidateFeedback, user: User, strengths: list, development: list
) -> CandidateFeedback:
    decision = db.get(Decision, row.decision_id)
    names = _interviewers(decision)
    row.strengths = _clean(strengths, row.strengths, names, "strengths")
    row.development = _clean(development, row.development, names, "development areas")
    row.status = FeedbackStatus.draft  # it has to be approved again
    row.edited = True
    row.approved_by = None
    row.approved_at = None
    record(db, user, "feedback_edited", "application", row.application_id, {"feedback_id": row.id})
    return row


def approve(db: Session, row: CandidateFeedback, user: User) -> CandidateFeedback:
    if row.status == FeedbackStatus.approved:
        raise HTTPException(status_code=409, detail="This feedback is already approved")
    decision = db.get(Decision, row.decision_id)
    names = _interviewers(decision)
    for item in [*row.strengths, *row.development]:
        problems = lint_feedback(item["text"], names)
        if problems:
            raise HTTPException(
                status_code=422,
                detail="This feedback cannot be shown to a candidate: " + ", ".join(problems),
            )
    row.status = FeedbackStatus.approved
    row.approved_by = user.full_name
    row.approved_at = now()
    record(
        db, user, "feedback_approved", "application", row.application_id, {"feedback_id": row.id}
    )
    return row


def feedback_out(row: CandidateFeedback | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row.id,
        "application_id": row.application_id,
        "strengths": row.strengths,
        "development": row.development,
        "status": row.status.value,
        "edited": row.edited,
        "prepared_by": row.prepared_by,
        "prepared_at": row.prepared_at,
        "approved_by": row.approved_by,
        "approved_at": row.approved_at,
    }


def candidate_feedback(row: CandidateFeedback | None) -> dict | None:
    """What the status page shows: the approved texts only."""
    if row is None or row.status != FeedbackStatus.approved:
        return None
    return {
        "strengths": [i["text"] for i in row.strengths],
        "development": [i["text"] for i in row.development],
    }
