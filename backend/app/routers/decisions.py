"""Stage 7: the decision packet, decisions, and the approval of offers."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import auth
from ..db import get_db
from ..decision_service import (
    MIN_NOTE,
    MIN_REASON,
    approve,
    decision_out,
    decisions_of,
    gather_packet,
    pending_offers,
    propose,
    release_hold,
    return_offer,
)
from ..models import Application, ApplicationStage, Decision, User
from ..ranking_service import reference

router = APIRouter(prefix="/api", tags=["decisions"])

# The packet is shown from the interviews on; before that there is nothing to put beside the CV.
PACKET_STAGES = (
    ApplicationStage.interviewed,
    ApplicationStage.decision_pending,
    ApplicationStage.on_hold,
    ApplicationStage.offered,
    ApplicationStage.hired,
    ApplicationStage.offer_declined,
    ApplicationStage.rejected,
)


class DecisionBody(BaseModel):
    outcome: str
    reason: str = Field(default="", max_length=4000)
    confirm_against_panel: bool = False


class NoteBody(BaseModel):
    note: str = Field(default="", max_length=2000)


def _application(db: Session, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


def _decision(db: Session, decision_id: int) -> Decision:
    decision = db.get(Decision, decision_id)
    if decision is None:
        raise HTTPException(status_code=404, detail="Decision not found")
    return decision


@router.get("/applications/{application_id}/decision-packet", dependencies=[Depends(auth.staff)])
def decision_packet(application_id: int, db: Session = Depends(get_db)):
    """The CV-based assessment and the interview evidence side by side, with the decisions made
    so far. It is the live packet; a decision keeps the snapshot it was made with."""
    application = _application(db, application_id)
    if application.stage not in PACKET_STAGES:
        raise HTTPException(
            status_code=409,
            detail=f"Application {application_id} is '{application.stage.value}'; the decision "
            "packet is available once the interviews are done",
        )
    history = decisions_of(db, application_id)
    return {
        **gather_packet(db, application),
        "stage": application.stage.value,
        "can_decide": application.stage == ApplicationStage.interviewed,
        "min_reason": MIN_REASON,
        "min_note": MIN_NOTE,
        "decision": decision_out(history[0]) if history else None,
        "history": [decision_out(d) for d in history],
    }


@router.post("/applications/{application_id}/decisions", status_code=201)
def make_decision(
    application_id: int,
    body: DecisionBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    application = _application(db, application_id)
    decision = propose(db, application, user, body.outcome, body.reason, body.confirm_against_panel)
    db.commit()
    return {**decision_out(decision), "stage": application.stage.value}


@router.post("/applications/{application_id}/release-hold")
def release_application_hold(
    application_id: int,
    body: NoteBody = NoteBody(),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    application = _application(db, application_id)
    release_hold(db, application, user, body.note)
    db.commit()
    return {"application_id": application.id, "stage": application.stage.value}


@router.get("/decisions/pending", dependencies=[Depends(auth.admin_only)])
def pending_decisions(db: Session = Depends(get_db)):
    """Offers waiting for an admin, with the packet summary the proposer saw."""
    out = []
    for decision in pending_offers(db):
        application = db.get(Application, decision.application_id)
        packet = decision.packet or {}
        out.append(
            {
                **decision_out(decision),
                "label": reference(application.id),
                "candidate": application.candidate.name,
                "job_id": application.job_id,
                "job_title": application.job.title,
                "cv_fit": packet.get("cv_fit"),
                "combined_fit": packet.get("combined_fit"),
                "recommendations": packet.get("recommendations"),
                "panel_majority": packet.get("panel_majority"),
                "open_issues": packet.get("open_issues", []),
                "brief": packet.get("brief"),
                "dimensions": packet.get("dimensions", []),
                "weights": packet.get("weights"),
            }
        )
    return out


@router.post("/decisions/{decision_id}/approve")
def approve_offer(
    decision_id: int,
    body: NoteBody = NoteBody(),
    user: User = Depends(auth.admin_only),
    db: Session = Depends(get_db),
):
    decision = approve(db, _decision(db, decision_id), user, body.note)
    db.commit()
    return decision_out(decision)


@router.post("/decisions/{decision_id}/return")
def return_offer_for_changes(
    decision_id: int,
    body: NoteBody,
    user: User = Depends(auth.admin_only),
    db: Session = Depends(get_db),
):
    decision = return_offer(db, _decision(db, decision_id), user, body.note)
    db.commit()
    return decision_out(decision)
