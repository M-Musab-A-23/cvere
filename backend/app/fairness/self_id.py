"""The candidate's voluntary self-identification, through their status link.

Answers are optional and "prefer_not" is the default for every question. They can be changed
until the application has a final outcome, and removed at any time. Nothing is written to the
audit log: an entry would sit in the candidate's timeline, which recruiters read, and would tell
them who answered.
"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..models import (
    AgeBand,
    Application,
    ApplicationStage,
    DemographicResponse,
    DisabilityAnswer,
    FirstGenerationAnswer,
    Gender,
)

QUESTIONS = {
    "gender": Gender,
    "age_band": AgeBand,
    "disability": DisabilityAnswer,
    "first_generation_graduate": FirstGenerationAnswer,
}
# Once the application has one of these outcomes the answers can be removed but not changed, so
# that the report of a decided step does not move afterwards.
FINAL_STAGES = (
    ApplicationStage.rejected,
    ApplicationStage.decided,
    ApplicationStage.offered,
    ApplicationStage.hired,
    ApplicationStage.offer_declined,
)


def response_of(db: Session, application_id: int) -> DemographicResponse | None:
    return db.scalars(
        select(DemographicResponse).where(DemographicResponse.application_id == application_id)
    ).first()


def is_editable(application: Application) -> bool:
    return application.stage not in FINAL_STAGES


def answers_out(row: DemographicResponse | None) -> dict | None:
    if row is None:
        return None
    return {key: getattr(row, key).value for key in QUESTIONS}


def candidate_view(application: Application, row: DemographicResponse | None) -> dict:
    return {
        "answers": answers_out(row),
        "submitted_at": row.submitted_at if row else None,
        "editable": is_editable(application),
        "options": {key: [m.value for m in enum] for key, enum in QUESTIONS.items()},
    }


def save(db: Session, application: Application, answers: dict) -> DemographicResponse:
    """Create or replace the answers. A question left out is "prefer_not". The caller commits."""
    if not is_editable(application):
        raise HTTPException(
            status_code=409,
            detail="The answers can no longer be changed now that a final decision has been "
            "made. You can still remove them.",
        )
    row = response_of(db, application.id)
    if row is None:
        row = DemographicResponse(application_id=application.id)
        db.add(row)
    for key, enum in QUESTIONS.items():
        setattr(row, key, enum(answers.get(key) or "prefer_not"))
    row.submitted_at = auth.now()
    return row


def remove(db: Session, application: Application) -> bool:
    """Delete the answers, whatever the stage. Returns whether there were any. The caller
    commits."""
    row = response_of(db, application.id)
    if row is None:
        return False
    db.delete(row)
    return True
