"""Stage 7: the recruiter's side of the offer (preview, send, withdraw) and the candidate's side
(accept or decline on the status page). The candidate's endpoints are public on purpose: the token
in the status link is the credential."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import auth
from ..audit import record
from ..config import settings
from ..db import get_db
from ..decision_service import decision_out, latest_decision
from ..models import Application, Offer, OfferStatus, User
from ..offer_service import (
    DECLINE_REASONS,
    DEFAULT_RESPONSE_DAYS,
    accept,
    approved_offer_decision,
    clean_details,
    decline,
    letter_bytes,
    new_link_token,
    offer_message,
    offer_of,
    offer_out,
    preview,
    send,
    withdraw,
)
from .public import application_by_token

router = APIRouter(prefix="/api", tags=["offers"])
public_router = APIRouter(prefix="/api/public/applications/status/{token}/offer", tags=["public"])

PDF = "application/pdf"


def pdf_response(data: bytes, disposition: str, filename: str) -> Response:
    """An offer letter. `inline` for the recruiter's frame, `attachment` for the candidate's
    download. The file name is fixed text, never anything a person typed; the letter is never
    cached, since it names the candidate and their pay."""
    return Response(
        data,
        media_type=PDF,
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


class OfferBody(BaseModel):
    start_date: date
    employment_type: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=200)
    compensation_text: str | None = Field(default=None, max_length=1000)
    response_days: int = DEFAULT_RESPONSE_DAYS


class ReasonBody(BaseModel):
    reason: str = Field(default="", max_length=1000)


class DeclineBody(BaseModel):
    reason: str | None = Field(default=None, max_length=100)


def status_link(token: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/status/{token}"


def _application(db: Session, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


def _offer(db: Session, offer_id: int) -> Offer:
    offer = db.get(Offer, offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found")
    return offer


def _details(application: Application, body: OfferBody) -> dict:
    return clean_details(
        application,
        body.start_date,
        body.employment_type,
        body.location,
        body.compensation_text,
        body.response_days,
    )


# ---------- recruiter ----------
@router.get("/applications/{application_id}/offer", dependencies=[Depends(auth.staff)])
def get_offer(application_id: int, db: Session = Depends(get_db)):
    """The offer of the application (brought up to date with its deadline), and what the form
    needs to send one."""
    application = _application(db, application_id)
    offer = offer_of(db, application_id)
    db.commit()  # an offer past its deadline has just expired
    try:
        approved_offer_decision(db, application)
        can_send = offer is None or offer.decision_id != latest_decision(db, application.id).id
    except HTTPException:
        can_send = False
    return {
        "offer": offer_out(offer),
        "can_send": can_send,
        "can_withdraw": bool(offer and offer.status == OfferStatus.sent),
        "stage": application.stage.value,
        "decision": decision_out(latest_decision(db, application_id)),
        "defaults": {
            "employment_type": application.job.employment_type,
            "location": application.job.location,
            "response_days": DEFAULT_RESPONSE_DAYS,
        },
        "candidate": application.candidate.name,
        "job_title": application.job.title,
    }


@router.post("/applications/{application_id}/offer/preview", dependencies=[Depends(auth.staff)])
def preview_offer(application_id: int, body: OfferBody, db: Session = Depends(get_db)):
    application = _application(db, application_id)
    pdf = preview(db, application, _details(application, body))
    return pdf_response(pdf, "inline", "offer-preview.pdf")


@router.post("/applications/{application_id}/offer", status_code=201)
def send_offer(
    application_id: int,
    body: OfferBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    application = _application(db, application_id)
    offer, token = send(db, application, user, _details(application, body))
    db.commit()
    link = status_link(token)
    return {
        "offer": offer_out(offer),
        "link": link,
        "message": offer_message(offer.job_title, offer.response_deadline, link),
    }


@router.post("/offers/{offer_id}/message")
def new_offer_message(
    offer_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    """A fresh status link and message for the offer; the link of an earlier message stops
    working."""
    offer = _offer(db, offer_id)
    if offer.status != OfferStatus.sent:
        raise HTTPException(status_code=409, detail=f"The offer is {offer.status.value}")
    token = new_link_token(offer)
    record(
        db,
        user,
        "offer_message_created",
        "application",
        offer.application_id,
        {"offer_id": offer.id},
    )
    db.commit()
    link = status_link(token)
    return {"link": link, "message": offer_message(offer.job_title, offer.response_deadline, link)}


@router.get("/offers/{offer_id}/letter", dependencies=[Depends(auth.staff)])
def offer_letter(offer_id: int, db: Session = Depends(get_db)):
    offer = _offer(db, offer_id)
    return pdf_response(letter_bytes(offer), "inline", f"offer-{offer.id}.pdf")


@router.post("/offers/{offer_id}/withdraw")
def withdraw_offer(
    offer_id: int,
    body: ReasonBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    offer = withdraw(db, _offer(db, offer_id), user, body.reason)
    db.commit()
    return offer_out(offer)


# ---------- the candidate ----------
def candidate_offer(offer: Offer | None, token: str) -> dict | None:
    """What the status page shows of an offer: its terms, its state and what the candidate may
    do. Nothing internal (no decision, no reason, nobody's name)."""
    if offer is None:
        return None
    sent = offer.status == OfferStatus.sent
    return {
        "status": offer.status.value,
        "job_title": offer.job_title,
        "start_date": offer.start_date,
        "employment_type": offer.employment_type,
        "location": offer.location,
        "compensation_text": offer.compensation_text,
        "response_deadline": offer.response_deadline,
        "responded_at": offer.responded_at,
        "can_respond": sent,
        "letter_url": f"/api/public/applications/status/{token}/offer/letter"
        if offer.status in (OfferStatus.sent, OfferStatus.accepted, OfferStatus.declined)
        else None,
        "decline_reasons": list(DECLINE_REASONS),
    }


def _current(db: Session, token: str) -> tuple[Application, Offer]:
    application = application_by_token(db, token)
    offer = offer_of(db, application.id)
    db.commit()  # an offer past its deadline has just expired
    if offer is None:
        raise HTTPException(status_code=404, detail="No offer")
    return application, offer


@public_router.get("/letter")
def candidate_letter(token: str, db: Session = Depends(get_db)):
    _, offer = _current(db, token)
    if offer.status in (OfferStatus.withdrawn, OfferStatus.expired):
        raise HTTPException(status_code=404, detail="No offer")
    return pdf_response(letter_bytes(offer), "attachment", "offer-letter.pdf")


@public_router.post("/accept")
def candidate_accept(token: str, db: Session = Depends(get_db)):
    _, offer = _current(db, token)
    accept(db, offer)
    db.commit()
    return candidate_offer(offer, token)


@public_router.post("/decline")
def candidate_decline(token: str, body: DeclineBody = DeclineBody(), db: Session = Depends(get_db)):
    _, offer = _current(db, token)
    decline(db, offer, body.reason)
    db.commit()
    return candidate_offer(offer, token)
