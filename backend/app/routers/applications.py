"""Stage 2: application upload and CV parsing."""
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.parsing.parse import parse_cv_with_error
from agents.parsing.schema import Profile as ProfileSchema

from ..config import settings
from ..db import get_db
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
        "profile": stored or None,
    }


@router.post("/{job_id}/applications", status_code=201, response_model=ApplicationOut)
def create_application(
    job_id: int,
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

    parse_status, parse_error = "parsed", None
    try:
        profile, raw_text, model_error = parse_cv_with_error(str(cv_path))
        if model_error:
            parse_status, parse_error = "partial", model_error
    except ValueError as exc:
        cv_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:  # unreadable PDF or unexpected parser failure: keep the application
        logger.exception("CV parsing failed")
        profile, raw_text = ProfileSchema(), ""
        parse_status, parse_error = "failed", f"{type(exc).__name__}: {exc}"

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

    data = {**profile.model_dump(), "raw_text": raw_text, "parse_status": parse_status, "parse_error": parse_error}
    db.add(Profile(application_id=application.id, data=data, links=[link.model_dump() for link in profile.links]))
    db.add(AuditLog(actor="candidate", action="application_created", entity_type="application", entity_id=application.id))
    if parse_status == "parsed":
        db.add(AuditLog(actor="system", action="cv_parsed", entity_type="application", entity_id=application.id))
    else:
        db.add(AuditLog(
            actor="system", action="cv_parse_failed", entity_type="application", entity_id=application.id,
            detail={"error": parse_error, "parse_status": parse_status},
        ))
    db.commit()
    db.refresh(application)
    return _to_out(application)


@applications_router.get("/{application_id}", response_model=ApplicationOut)
def get_application(application_id: int, db: Session = Depends(get_db)):
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return _to_out(application)
