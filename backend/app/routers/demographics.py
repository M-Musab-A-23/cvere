"""The candidate's voluntary self-identification (M9), through their status link. Public on
purpose: the token is the credential. The answers are only ever read back here, by the
candidate, and in aggregate by the admin-only fairness report."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..fairness import self_id
from .public import application_by_token

public_router = APIRouter(
    prefix="/api/public/applications/status/{token}/demographics", tags=["public"]
)


class Answers(BaseModel):
    gender: Literal["woman", "man", "non_binary", "self_describe", "prefer_not"] = "prefer_not"
    age_band: Literal["under_25", "25_34", "35_44", "45_plus", "prefer_not"] = "prefer_not"
    disability: Literal["yes", "no", "prefer_not"] = "prefer_not"
    first_generation_graduate: Literal["yes", "no", "prefer_not"] = "prefer_not"


@public_router.get("")
def get_answers(token: str, db: Session = Depends(get_db)):
    application = application_by_token(db, token)
    return self_id.candidate_view(application, self_id.response_of(db, application.id))


@public_router.post("")
def save_answers(token: str, body: Answers = Answers(), db: Session = Depends(get_db)):
    application = application_by_token(db, token)
    row = self_id.save(db, application, body.model_dump())
    db.commit()
    return self_id.candidate_view(application, row)


@public_router.delete("")
def delete_answers(token: str, db: Session = Depends(get_db)):
    application = application_by_token(db, token)
    self_id.remove(db, application)
    db.commit()
    return self_id.candidate_view(application, None)
