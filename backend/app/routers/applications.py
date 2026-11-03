"""Stage 2: application upload and CV parsing."""

import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.parsing.extract import extract_text_and_links
from agents.parsing.schema import Profile as ProfileSchema
from agents.parsing.structure import structure_profile_with_error

from ..config import settings
from ..db import SessionLocal, get_db
from ..models import Application, AuditLog, Candidate, Job, Profile
from ..schemas import ApplicationOut

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs", tags=["applications"])
applications_router = APIRouter(prefix="/api/applications", tags=["applications"])

MAX_CV_BYTES = 5 * 1024 * 1024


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


@router.post("/{job_id}/applications", status_code=202, response_model=ApplicationOut)
def create_application(
    job_id: int,
    background_tasks: BackgroundTasks,
    name: str = Form(...),
    email: str = Form(...),
    consent: bool = Form(...),
    cv: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if db.get(Job, job_id) is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if not consent:
        raise HTTPException(status_code=400, detail="Consent is required to apply")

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

    email = email.strip().lower()
    candidate = db.scalars(select(Candidate).where(Candidate.email == email)).first()
    if candidate is None:
        candidate = Candidate(name=name.strip(), email=email)
        db.add(candidate)
        db.flush()

    application = Application(
        job_id=job_id,
        candidate_id=candidate.id,
        cv_path=str(cv_path),
        consent_given=True,
        consent_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db.add(application)
    db.flush()

    pending = {
        **ProfileSchema().model_dump(),
        "raw_text": raw_text,
        "parse_status": "pending",
        "parse_error": None,
    }
    db.add(Profile(application_id=application.id, data=pending, links=[]))
    db.add(
        AuditLog(
            actor="candidate",
            action="application_created",
            entity_type="application",
            entity_id=application.id,
        )
    )
    db.flush()

    if extract_error:
        _finish_parse(db, application.id, ProfileSchema(), "", "failed", extract_error)
    else:
        db.commit()
        background_tasks.add_task(parse_in_background, application.id, raw_text, uris)

    db.refresh(application)
    return _to_out(application)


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
