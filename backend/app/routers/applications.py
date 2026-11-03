"""Stage 2: application upload and CV parsing."""

import logging
import re
import secrets
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.parsing.extract import extract_text_and_links
from agents.parsing.links import merge_links, normalise_url
from agents.parsing.schema import Link
from agents.parsing.schema import Profile as ProfileSchema
from agents.parsing.structure import structure_profile_with_error

from ..config import settings
from ..db import SessionLocal, get_db
from ..models import Application, AuditLog, Candidate, Job, Profile
from ..schemas import ApplicationOut, ApplicationRow, SubmittedApplicationOut
from .public import hash_token, is_accepting

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs", tags=["applications"])
applications_router = APIRouter(prefix="/api/applications", tags=["applications"])

MAX_CV_BYTES = 5 * 1024 * 1024
CONSENT_VERSION = "v1"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# form field -> link kind
_FORM_LINK_KINDS = {
    "linkedin_url": "linkedin",
    "github_url": "code_repository",
    "portfolio_url": "portfolio",
}


def _form_links(values: dict[str, str | None]) -> list[dict]:
    links = []
    for field, raw in values.items():
        raw = (raw or "").strip()
        if not raw:
            continue
        url = None if re.search(r"\s", raw) else normalise_url(raw)
        if url is None:
            raise HTTPException(status_code=422, detail=f"{field} is not a valid URL")
        links.append(Link(url=url, kind=_FORM_LINK_KINDS[field], source="form").model_dump())
    return links


def _to_out(application: Application) -> dict:
    stored = dict(application.profile.data) if application.profile else {}
    stored.pop("raw_text", None)
    parse_status = stored.pop("parse_status", "failed")
    parse_error = stored.pop("parse_error", None)
    return {
        "id": application.id,
        "job_id": application.job_id,
        "candidate_id": application.candidate_id,
        "stage": application.stage.value,
        "consent_given": application.consent_given,
        "created_at": application.created_at,
        "parse_status": parse_status,
        "parse_error": parse_error,
        "profile": None if parse_status == "pending" else stored,
    }


def _finish_parse(
    db: Session,
    application_id: int,
    profile: ProfileSchema,
    raw_text: str,
    status: str,
    error: str | None,
) -> None:
    row = db.scalars(select(Profile).where(Profile.application_id == application_id)).one()
    form_links = [Link(**link) for link in db.get(Application, application_id).form_links]
    profile.links = merge_links(form_links, profile.links)
    row.data = {
        **profile.model_dump(),
        "raw_text": raw_text,
        "parse_status": status,
        "parse_error": error,
    }
    row.links = [link.model_dump() for link in profile.links]
    if status == "parsed":
        db.add(
            AuditLog(
                actor="system",
                action="cv_parsed",
                entity_type="application",
                entity_id=application_id,
            )
        )
    else:
        db.add(
            AuditLog(
                actor="system",
                action="cv_parse_failed",
                entity_type="application",
                entity_id=application_id,
                detail={"error": error, "parse_status": status},
            )
        )
    db.commit()


def parse_in_background(application_id: int, raw_text: str, uris: list[str]) -> None:
    """Run the slow model step with its own session; never raises."""
    with SessionLocal() as db:
        try:
            profile, model_error = structure_profile_with_error(raw_text, uris)
            status, error = ("partial", model_error) if model_error else ("parsed", None)
        except Exception as exc:
            logger.exception("CV parsing failed")
            profile, status, error = ProfileSchema(), "failed", f"{type(exc).__name__}: {exc}"
        _finish_parse(db, application_id, profile, raw_text, status, error)


def reparse_in_background(application_id: int, cv_path: str) -> None:
    """Re-run parsing from the stored file; never raises."""
    try:
        raw_text, uris = extract_text_and_links(cv_path)
    except Exception as exc:
        logger.exception("CV text extraction failed on reparse")
        with SessionLocal() as db:
            _finish_parse(
                db, application_id, ProfileSchema(), "", "failed", f"{type(exc).__name__}: {exc}"
            )
        return
    parse_in_background(application_id, raw_text, uris)


@router.get("/{job_id}/applications", response_model=list[ApplicationRow])
def list_applications(job_id: int, db: Session = Depends(get_db)):
    if db.get(Job, job_id) is None:
        raise HTTPException(status_code=404, detail="Job not found")
    applications = db.scalars(
        select(Application)
        .where(Application.job_id == job_id)
        .order_by(Application.created_at.desc(), Application.id.desc())
    ).all()
    rows = []
    for application in applications:
        out = _to_out(application)
        rows.append(
            {
                "id": application.id,
                "candidate_name": application.candidate.name,
                "email": application.candidate.email,
                "created_at": application.created_at,
                "stage": out["stage"],
                "parse_status": out["parse_status"],
                "parse_error": out["parse_error"],
            }
        )
    return rows


@router.post("/{job_id}/applications", status_code=202, response_model=SubmittedApplicationOut)
def create_application(
    job_id: int,
    background_tasks: BackgroundTasks,
    full_name: str = Form(...),
    email: str = Form(...),
    consent: bool = Form(...),
    cv: UploadFile = File(...),
    phone: str | None = Form(None),
    linkedin_url: str | None = Form(None),
    github_url: str | None = Form(None),
    portfolio_url: str | None = Form(None),
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if not is_accepting(job):
        raise HTTPException(status_code=409, detail="This job is not accepting applications")
    if not consent:
        raise HTTPException(status_code=422, detail="Consent is required to apply")

    full_name = full_name.strip()
    email = email.strip().lower()
    if not full_name:
        raise HTTPException(status_code=422, detail="Full name is required")
    if len(email) > 320 or not _EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    form_links = _form_links(
        {"linkedin_url": linkedin_url, "github_url": github_url, "portfolio_url": portfolio_url}
    )

    duplicate = db.scalar(
        select(Application.id)
        .join(Candidate)
        .where(Application.job_id == job_id, func.lower(Candidate.email) == email)
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=409,
            detail="An application from this email address already exists for this job",
        )

    content = cv.file.read(MAX_CV_BYTES + 1)
    if len(content) > MAX_CV_BYTES:
        raise HTTPException(status_code=400, detail="CV must be 5 MB or smaller")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="CV must be a PDF file")

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    cv_path = upload_dir / f"{uuid.uuid4()}.pdf"
    cv_path.write_bytes(content)

    # Cheap check up front so a scanned PDF can be re-uploaded; the slow model step runs later.
    raw_text, uris, extract_error = "", [], None
    try:
        raw_text, uris = extract_text_and_links(str(cv_path))
    except ValueError as exc:
        cv_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # unreadable PDF: keep the application
        logger.exception("CV text extraction failed")
        extract_error = f"{type(exc).__name__}: {exc}"

    candidate = db.scalars(select(Candidate).where(Candidate.email == email)).first()
    if candidate is None:
        candidate = Candidate(name=full_name, email=email)
        db.add(candidate)
        db.flush()

    token = secrets.token_urlsafe(24)
    application = Application(
        job_id=job_id,
        candidate_id=candidate.id,
        cv_path=str(cv_path),
        consent_given=True,
        consent_at=datetime.now(UTC).replace(tzinfo=None),
        consent_version=CONSENT_VERSION,
        phone=(phone or "").strip() or None,
        form_links=form_links,
        status_token_hash=hash_token(token),
    )
    db.add(application)
    db.flush()

    pending = {
        **ProfileSchema().model_dump(),
        "raw_text": raw_text,
        "parse_status": "pending",
        "parse_error": None,
    }
    db.add(Profile(application_id=application.id, data=pending, links=form_links))
    db.add(
        AuditLog(
            actor="candidate",
            action="application_created",
            entity_type="application",
            entity_id=application.id,
            detail={"consent_version": CONSENT_VERSION},
        )
    )
    db.flush()

    if extract_error:
        _finish_parse(db, application.id, ProfileSchema(), "", "failed", extract_error)
    else:
        db.commit()
        background_tasks.add_task(parse_in_background, application.id, raw_text, uris)

    db.refresh(application)
    return {
        **_to_out(application),
        "reference": f"CV-{application.id:06d}",
        "status_token": token,
    }


@applications_router.post(
    "/{application_id}/reparse", status_code=202, response_model=ApplicationOut
)
def reparse_application(
    application_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    profile = application.profile
    status = profile.data.get("parse_status") if profile else None
    if status not in ("failed", "partial"):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot reparse an application with parse status '{status}'",
        )
    if not Path(application.cv_path).is_file():
        raise HTTPException(status_code=409, detail="The stored CV file is missing")

    profile.data = {**profile.data, "parse_status": "pending", "parse_error": None}
    db.add(
        AuditLog(
            actor="system",
            action="cv_reparse_requested",
            entity_type="application",
            entity_id=application_id,
            detail={"previous_status": status},
        )
    )
    db.commit()
    background_tasks.add_task(reparse_in_background, application_id, application.cv_path)
    db.refresh(application)
    return _to_out(application)


@applications_router.get("/{application_id}", response_model=ApplicationOut)
def get_application(application_id: int, db: Session = Depends(get_db)):
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return _to_out(application)
