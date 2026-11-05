"""Stage 7: the offer after an approved offer decision.

The recruiter fills in the details, previews the letter (a PDF made from
templates/offer_letter.txt), and sends it. Nothing is emailed: the app shows a message with the
candidate's status link, as for interview invitations. The candidate accepts or declines on the
status page. An offer left unanswered past its deadline expires, checked when it is read and by
the daily `expire_offers` queue job. A recruiter can withdraw an unanswered offer with a reason.

Stage moves (all through decision_service.move): offered -> hired when accepted, offered ->
offer_declined when declined, offered -> interviewed when withdrawn or expired, so that a new
decision can be made.
"""

import re
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import HTTPException
from fpdf import FPDF
from fpdf.errors import FPDFException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import auth
from .audit import CANDIDATE, Actor, record
from .config import settings
from .decision_service import latest_decision, move
from .models import (
    Application,
    ApplicationStage,
    Decision,
    DecisionOutcome,
    DecisionStatus,
    Offer,
    OfferStatus,
    User,
)
from .routers.public import hash_token

TEMPLATE = Path(__file__).parent / "templates" / "offer_letter.txt"
FONTS = Path(__file__).parent / "fonts"
DEFAULT_RESPONSE_DAYS = 7
MAX_RESPONSE_DAYS = 60
MIN_REASON = 10
DECLINE_REASONS = (
    "Accepted another offer",
    "Compensation",
    "Location or relocation",
    "The role is not what I expected",
    "Personal reasons",
    "Prefer not to say",
)
ACTIVE = (OfferStatus.sent,)


def now() -> datetime:
    return auth.now()


# ---------- the letter ----------
def render_letter(fields: dict) -> str:
    """The template with the fields filled in. A line whose placeholder has no value (no
    compensation text, no location) is left out."""
    lines = []
    for line in TEMPLATE.read_text(encoding="utf-8").splitlines():
        names = [n for n in fields if "{" + n + "}" in line]
        if names and any(not str(fields[n] or "").strip() for n in names):
            continue
        lines.append(line.format(**{k: (v or "") for k, v in fields.items()}))
    return "\n".join(lines).strip() + "\n"


# Arabic-script text (Urdu, Arabic, Persian): the letters, and the spaces between them, so that a
# name of several words is shaped as one right-to-left run.
_ARABIC = "\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff"
_ARABIC_RUN = re.compile(f"[{_ARABIC}]+(?:[\\s\u200c]+[{_ARABIC}]+)*")


def _runs(text: str) -> list[tuple[bool, str]]:
    """The text cut into (is_arabic_script, piece), in order."""
    out, pos = [], 0
    for match in _ARABIC_RUN.finditer(text):
        if match.start() > pos:
            out.append((False, text[pos : match.start()]))
        out.append((True, match.group()))
        pos = match.end()
    if pos < len(text):
        out.append((False, text[pos:]))
    return out


def _new_pdf() -> FPDF:
    """A PDF with the embedded Unicode fonts (fonts/README.md). DejaVu Sans is the letter's font;
    Arabic-script runs are set in Noto Naskh Arabic, which has the Urdu letters DejaVu lacks.
    Text shaping (HarfBuzz, through uharfbuzz) joins Arabic letters and puts right-to-left runs
    in the right order; without uharfbuzz installed the letters are still embedded, unjoined."""
    pdf = FPDF(format="A4")
    pdf.add_font("DejaVu", "", FONTS / "DejaVuSans.ttf")
    pdf.add_font("DejaVu", "B", FONTS / "DejaVuSans-Bold.ttf")
    pdf.add_font("Naskh", "", FONTS / "NotoNaskhArabic-Regular.ttf")
    pdf.set_fallback_fonts(["DejaVu", "Naskh"], exact_match=False)
    try:
        pdf.set_text_shaping(True)
    except FPDFException:  # uharfbuzz is not installed
        pass
    return pdf


def _write(pdf: FPDF, text: str, style: str, size: float, height: float) -> None:
    """One paragraph, wrapped at the margins, each run in the font for its script."""
    for arabic, piece in _runs(text):
        pdf.set_font("Naskh" if arabic else "DejaVu", "" if arabic else style, size)
        pdf.write(height, piece)
    pdf.ln(height)


def make_pdf(text: str) -> bytes:
    """A one-page letter: the first line as the heading, the rest as paragraphs."""
    pdf = _new_pdf()
    pdf.set_margins(25, 25, 25)
    pdf.set_auto_page_break(True, 25)
    pdf.set_title("Offer of employment")
    pdf.add_page()
    head, _, body = text.partition("\n")
    _write(pdf, head, "B", 18, 12)
    pdf.ln(4)
    for paragraph in body.strip("\n").split("\n"):
        if not paragraph.strip():
            pdf.ln(4)
            continue
        _write(pdf, paragraph, "", 11, 6)
    return bytes(pdf.output())


def letter_fields(application: Application, details: dict, deadline: datetime) -> dict:
    issued = now().date()
    return {
        "issued_on": f"{issued.day} {issued:%B %Y}",
        "candidate_name": application.candidate.name,
        "job_title": application.job.title,
        "start_date": f"{details['start_date'].day} {details['start_date']:%B %Y}",
        "employment_type": details["employment_type"],
        "location": details.get("location"),
        "compensation_text": details.get("compensation_text"),
        "response_deadline": f"{deadline.day} {deadline:%B %Y}, {deadline:%H:%M} UTC",
    }


def clean_details(
    application: Application,
    start_date: date,
    employment_type: str | None,
    location: str | None,
    compensation_text: str | None,
    response_days: int,
) -> dict:
    if start_date < now().date():
        raise HTTPException(status_code=422, detail="The start date cannot be in the past")
    if not 1 <= response_days <= MAX_RESPONSE_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"The response time is 1 to {MAX_RESPONSE_DAYS} days",
        )
    kind = (employment_type or application.job.employment_type or "").replace("_", " ").strip()
    if not kind:
        raise HTTPException(status_code=422, detail="Give the employment type")
    kind = kind[:1].upper() + kind[1:]
    return {
        "start_date": start_date,
        "employment_type": kind,
        "location": (location or application.job.location or "").strip() or None,
        "compensation_text": (compensation_text or "").strip() or None,
        "response_days": response_days,
    }


# ---------- reading ----------
def offer_of(db: Session, application_id: int) -> Offer | None:
    """The latest offer of the application, brought up to date with its deadline."""
    offer = db.scalars(
        select(Offer).where(Offer.application_id == application_id).order_by(Offer.id.desc())
    ).first()
    if offer is not None:
        expire_if_due(db, offer)
    return offer


def offer_out(offer: Offer | None) -> dict | None:
    if offer is None:
        return None
    return {
        "id": offer.id,
        "application_id": offer.application_id,
        "decision_id": offer.decision_id,
        "job_title": offer.job_title,
        "start_date": offer.start_date,
        "employment_type": offer.employment_type,
        "location": offer.location,
        "compensation_text": offer.compensation_text,
        "response_deadline": offer.response_deadline,
        "status": offer.status.value,
        "created_by": offer.created_by,
        "created_at": offer.created_at,
        "responded_at": offer.responded_at,
        "decline_reason": offer.decline_reason,
        "withdrawn_by": offer.withdrawn_by,
        "withdrawn_at": offer.withdrawn_at,
        "withdraw_reason": offer.withdraw_reason,
        "letter_text": offer.letter_text,
    }


def letter_bytes(offer: Offer) -> bytes:
    path = Path(offer.letter_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="The letter file is missing")
    return path.read_bytes()


# ---------- sending ----------
def approved_offer_decision(db: Session, application: Application) -> Decision:
    decision = latest_decision(db, application.id)
    if (
        application.stage != ApplicationStage.offered
        or decision is None
        or decision.outcome != DecisionOutcome.offer
        or decision.status != DecisionStatus.approved
    ):
        raise HTTPException(
            status_code=409,
            detail=f"Application {application.id} has no approved offer to send "
            f"(stage '{application.stage.value}')",
        )
    return decision


def preview(db: Session, application: Application, details: dict) -> bytes:
    approved_offer_decision(db, application)
    deadline = now() + timedelta(days=details["response_days"])
    return make_pdf(render_letter(letter_fields(application, details, deadline)))


def new_link_token(offer: Offer) -> str:
    """A fresh status link for the offer message. Only its hash is stored; an earlier message's
    link stops working, the candidate's original status link keeps working."""
    token = secrets.token_urlsafe(24)
    offer.token_hash = hash_token(token)
    return token


def offer_message(job_title: str, deadline: datetime, link: str) -> str:
    return (
        f"Hello,\n\n"
        f"We are pleased to tell you that we would like to offer you the position of "
        f"{job_title}. Your offer letter and the details are on your application page:\n{link}\n\n"
        f"Please accept or decline there by {deadline.day} {deadline:%B %Y}, "
        f"{deadline:%H:%M} UTC.\n\nKind regards"
    )


def send(db: Session, application: Application, user: User, details: dict) -> tuple[Offer, str]:
    """Make the letter, store it and record the offer. Returns the offer and the raw link
    token. Raises HTTPException. The caller commits."""
    decision = approved_offer_decision(db, application)
    if db.scalars(select(Offer).where(Offer.decision_id == decision.id)).first() is not None:
        raise HTTPException(status_code=409, detail="This offer has already been sent")
    moment = now()
    deadline = moment + timedelta(days=details["response_days"])
    text = render_letter(letter_fields(application, details, deadline))
    offer = Offer(
        application_id=application.id,
        decision_id=decision.id,
        job_title=application.job.title,
        start_date=details["start_date"],
        employment_type=details["employment_type"],
        location=details["location"],
        compensation_text=details["compensation_text"],
        response_deadline=deadline,
        status=OfferStatus.sent,
        letter_text=text,
        letter_path="",
        created_by=user.full_name,
        created_at=moment,
    )
    token = new_link_token(offer)
    db.add(offer)
    db.flush()
    folder = Path(settings.offer_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"offer-{offer.id}.pdf"
    path.write_bytes(make_pdf(text))
    offer.letter_path = str(path)
    record(
        db,
        user,
        "offer_sent",
        "application",
        application.id,
        {
            "offer_id": offer.id,
            "decision_id": decision.id,
            "start_date": offer.start_date.isoformat(),
            "response_deadline": deadline.isoformat(),
        },
    )
    return offer, token


# ---------- the candidate's answer ----------
def _open_offer(db: Session, offer: Offer) -> Application:
    if expire_if_due(db, offer):
        db.commit()  # the expiry stands even though this request is refused
    if offer.status != OfferStatus.sent:
        raise HTTPException(
            status_code=409,
            detail=f"This offer is {offer.status.value} and can no longer be answered",
        )
    application = db.get(Application, offer.application_id)
    if application.stage != ApplicationStage.offered:
        raise HTTPException(status_code=409, detail="This offer can no longer be answered")
    return application


def accept(db: Session, offer: Offer) -> Offer:
    application = _open_offer(db, offer)
    offer.status = OfferStatus.accepted
    offer.responded_at = now()
    record(db, CANDIDATE, "offer_accepted", "application", application.id, {"offer_id": offer.id})
    move(db, application, ApplicationStage.hired, CANDIDATE, "offer accepted", offer_id=offer.id)
    return offer


def decline(db: Session, offer: Offer, reason: str | None) -> Offer:
    if reason is not None and reason not in DECLINE_REASONS:
        raise HTTPException(status_code=422, detail="Choose one of the listed reasons")
    application = _open_offer(db, offer)
    offer.status = OfferStatus.declined
    offer.responded_at = now()
    offer.decline_reason = reason
    record(
        db,
        CANDIDATE,
        "offer_declined",
        "application",
        application.id,
        {"offer_id": offer.id, "reason": reason},
    )
    move(
        db,
        application,
        ApplicationStage.offer_declined,
        CANDIDATE,
        "offer declined",
        offer_id=offer.id,
    )
    return offer


# ---------- withdrawing and expiring ----------
def withdraw(db: Session, offer: Offer, user: User, reason: str) -> Offer:
    text = (reason or "").strip()
    if len(text) < MIN_REASON:
        raise HTTPException(
            status_code=422, detail=f"A reason of at least {MIN_REASON} characters is required"
        )
    application = _open_offer(db, offer)
    offer.status = OfferStatus.withdrawn
    offer.withdrawn_by = user.full_name
    offer.withdrawn_at = now()
    offer.withdraw_reason = text
    offer.token_hash = None
    record(
        db,
        user,
        "offer_withdrawn",
        "application",
        application.id,
        {"offer_id": offer.id, "reason": text},
    )
    move(db, application, ApplicationStage.interviewed, user, "offer withdrawn", offer_id=offer.id)
    return offer


def expire_if_due(db: Session, offer: Offer, at: datetime | None = None) -> bool:
    """Expire an unanswered offer past its deadline. Returns True if it expired now."""
    if offer.status != OfferStatus.sent or offer.response_deadline > (at or now()):
        return False
    offer.status = OfferStatus.expired
    application = db.get(Application, offer.application_id)
    actor = Actor("system")
    record(db, actor, "offer_expired", "application", application.id, {"offer_id": offer.id})
    if application.stage == ApplicationStage.offered:
        move(
            db, application, ApplicationStage.interviewed, actor, "offer expired", offer_id=offer.id
        )
    return True


def expire_due(db: Session, at: datetime | None = None) -> int:
    """Expire every offer past its deadline (the daily job). The caller commits."""
    moment = at or now()
    due = db.scalars(
        select(Offer).where(Offer.status == OfferStatus.sent, Offer.response_deadline <= moment)
    ).all()
    return sum(expire_if_due(db, offer, moment) for offer in due)
