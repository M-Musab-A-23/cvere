"""Stage 7: feedback for candidates rejected after the interviews (the recruiter's side)."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import auth
from ..db import get_db
from ..feedback_service import approve, edit, feedback_of, feedback_out, prepare, rejection_of
from ..models import Application, User

router = APIRouter(prefix="/api/applications/{application_id}/feedback", tags=["feedback"])


class FeedbackBody(BaseModel):
    strengths: list[str] = Field(max_length=4)
    development: list[str] = Field(max_length=4)


def _application(db: Session, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


def _feedback(db: Session, application_id: int):
    row = feedback_of(db, application_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No feedback has been prepared")
    return row


@router.get("", dependencies=[Depends(auth.staff)])
def get_feedback(application_id: int, db: Session = Depends(get_db)):
    application = _application(db, application_id)
    try:
        rejection_of(db, application)
        can_prepare = True
    except HTTPException:
        can_prepare = False
    return {"feedback": feedback_out(feedback_of(db, application_id)), "can_prepare": can_prepare}


@router.post("", status_code=201)
def prepare_feedback(
    application_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    row = prepare(db, _application(db, application_id), user)
    db.commit()
    return feedback_out(row)


@router.put("")
def edit_feedback(
    application_id: int,
    body: FeedbackBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    _application(db, application_id)
    row = edit(db, _feedback(db, application_id), user, body.strengths, body.development)
    db.commit()
    return feedback_out(row)


@router.post("/approve")
def approve_feedback(
    application_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    _application(db, application_id)
    row = approve(db, _feedback(db, application_id), user)
    db.commit()
    return feedback_out(row)
