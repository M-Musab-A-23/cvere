"""Stage 7: the candidate's request for a human review of a decision.

After a decision that is final for them (the application is "rejected") the candidate can ask for
a person to look at it again, once per application, with an optional message. The request waits in
"Needs attention" for staff. Resolving it needs a response (shown to the candidate) and an
outcome: "upheld" leaves the decision as it is; "changed" reopens the application, to
"interviewed" for a rejection after the interviews, to "screened" for one at shortlisting, so that
a new decision is made through the normal flow.
"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import auth
from .audit import CANDIDATE, record
from .decision_service import move
from .models import (
    Application,
    ApplicationStage,
    ReviewOutcome,
    ReviewRequest,
    ReviewStatus,
    User,
)

MAX_MESSAGE = 1000
MIN_RESPONSE = 20


def now():
    return auth.now()


def review_of(db: Session, application_id: int) -> ReviewRequest | None:
    return db.scalars(
        select(ReviewRequest).where(ReviewRequest.application_id == application_id)
    ).first()


def can_request(application: Application, existing: ReviewRequest | None) -> bool:
    return existing is None and application.stage == ApplicationStage.rejected


def request_review(db: Session, application: Application, message: str | None) -> ReviewRequest:
    """The candidate asks. Raises HTTPException. The caller commits."""
    text = (message or "").strip()
    if len(text) > MAX_MESSAGE:
        raise HTTPException(
            status_code=422, detail=f"Your message can be up to {MAX_MESSAGE} characters"
        )
    if application.stage != ApplicationStage.rejected:
        raise HTTPException(
            status_code=409, detail="There is no decision on this application to review"
        )
    if review_of(db, application.id) is not None:
        raise HTTPException(
            status_code=409, detail="A review of this application has already been requested"
        )
    row = ReviewRequest(
        application_id=application.id,
        message=text or None,
        status=ReviewStatus.open,
        created_at=now(),
    )
    db.add(row)
    db.flush()
    record(
        db,
        CANDIDATE,
        "review_requested",
        "application",
        application.id,
        {"review_id": row.id, "has_message": bool(text)},
    )
    return row


def resolve(
    db: Session, row: ReviewRequest, user: User, outcome: str, response: str
) -> ReviewRequest:
    if row.status != ReviewStatus.open:
        raise HTTPException(status_code=409, detail="This review request is already resolved")
    if outcome not in {o.value for o in ReviewOutcome}:
        raise HTTPException(status_code=422, detail="The outcome is upheld or changed")
    text = (response or "").strip()
    if len(text) < MIN_RESPONSE:
        raise HTTPException(
            status_code=422,
            detail=f"A response of at least {MIN_RESPONSE} characters is required; "
            "the candidate will read it",
        )
    application = db.get(Application, row.application_id)
    row.status = ReviewStatus.resolved
    row.outcome = ReviewOutcome(outcome)
    row.response = text
    row.resolved_by = user.full_name
    row.resolved_by_id = user.id
    row.resolved_at = now()
    record(
        db,
        user,
        "review_resolved",
        "application",
        application.id,
        {"review_id": row.id, "outcome": outcome},
    )
    if row.outcome == ReviewOutcome.changed:
        reopen(db, application, user, row)
    return row


def reopen(db: Session, application: Application, user: User, row: ReviewRequest) -> None:
    if application.stage != ApplicationStage.rejected:
        return  # the application has moved on since; nothing to reopen
    if application.decisions:
        move(
            db,
            application,
            ApplicationStage.interviewed,
            user,
            "review changed the decision",
            review_id=row.id,
        )
        return
    application.stage = ApplicationStage.screened
    record(
        db,
        user,
        "stage_changed",
        "application",
        application.id,
        {
            "from_stage": "rejected",
            "to_stage": "screened",
            "via": "review changed the decision",
            "review_id": row.id,
        },
    )


def pending_reviews(db: Session) -> list[ReviewRequest]:
    return list(
        db.scalars(
            select(ReviewRequest)
            .where(ReviewRequest.status == ReviewStatus.open)
            .order_by(ReviewRequest.id)
        ).all()
    )


def review_out(row: ReviewRequest | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row.id,
        "application_id": row.application_id,
        "message": row.message,
        "status": row.status.value,
        "created_at": row.created_at,
        "resolved_by": row.resolved_by,
        "resolved_at": row.resolved_at,
        "outcome": row.outcome.value if row.outcome else None,
        "response": row.response,
    }


def candidate_review(application: Application, row: ReviewRequest | None) -> dict:
    """What the status page shows: whether to offer the request, and the request and answer."""
    return {
        "can_request": can_request(application, row),
        "max_message": MAX_MESSAGE,
        "requested_at": row.created_at if row else None,
        "status": row.status.value if row else None,
        "outcome": row.outcome.value if row and row.outcome else None,
        "response": row.response if row and row.status == ReviewStatus.resolved else None,
    }
