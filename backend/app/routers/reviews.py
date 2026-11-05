"""Stage 7: review requests. The candidate asks from their status page (public on purpose, the
token is the credential); staff list the open ones and resolve them."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import auth
from ..db import get_db
from ..models import Application, ReviewRequest, User
from ..ranking_service import reference
from ..review_service import (
    candidate_review,
    pending_reviews,
    request_review,
    resolve,
    review_of,
    review_out,
)
from .public import application_by_token

router = APIRouter(prefix="/api/review-requests", tags=["reviews"])
public_router = APIRouter(prefix="/api/public/applications/status/{token}/review", tags=["public"])


class RequestBody(BaseModel):
    message: str | None = Field(default=None, max_length=5000)


class ResolveBody(BaseModel):
    outcome: str
    response: str = Field(default="", max_length=4000)


def _row(db: Session, review_id: int) -> ReviewRequest:
    row = db.get(ReviewRequest, review_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Review request not found")
    return row


def with_context(db: Session, row: ReviewRequest) -> dict:
    application = db.get(Application, row.application_id)
    return {
        **review_out(row),
        "label": reference(application.id),
        "candidate": application.candidate.name,
        "job_id": application.job_id,
        "job_title": application.job.title,
        "stage": application.stage.value,
    }


@router.get("", dependencies=[Depends(auth.staff)])
def list_review_requests(status: str = "open", db: Session = Depends(get_db)):
    """Open review requests (oldest first), or all of them with status=all."""
    from sqlalchemy import select

    if status == "open":
        rows = pending_reviews(db)
    elif status == "all":
        rows = list(db.scalars(select(ReviewRequest).order_by(ReviewRequest.id)).all())
    else:
        raise HTTPException(status_code=422, detail="status is open or all")
    return [with_context(db, r) for r in rows]


@router.post("/{review_id}/resolve")
def resolve_review_request(
    review_id: int,
    body: ResolveBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    row = resolve(db, _row(db, review_id), user, body.outcome, body.response)
    db.commit()
    return with_context(db, row)


@public_router.post("", status_code=201)
def candidate_request_review(
    token: str, body: RequestBody = RequestBody(), db: Session = Depends(get_db)
):
    application = application_by_token(db, token)
    row = request_review(db, application, body.message)
    db.commit()
    return candidate_review(application, row)


def status_review(db: Session, application: Application) -> dict:
    return candidate_review(application, review_of(db, application.id))
