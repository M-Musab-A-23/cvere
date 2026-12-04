"""Stage 2: application upload and CV parsing."""

import logging
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.assessment.claims import extract_claims
from agents.parsing import ocr
from agents.parsing.extract import extract_text_and_links
from agents.parsing.links import normalise_url
from agents.parsing.schema import Link
from agents.parsing.schema import Profile as ProfileSchema

from .. import auth, queue_service
from ..access import can_see, visible_application, visible_job
from ..assessment_service import IN_PROGRESS, begin_assessment
from ..audit import record
from ..config import settings
from ..db import get_db
from ..docx_safety import UnsafeDocx, check_docx, is_docx
from ..image_cv import UnsafeImage, image_kind, image_to_pdf
from ..models import (
    Application,
    AuditLog,
    Candidate,
    DimensionScore,
    EvidenceRecord,
    Job,
    Profile,
    QueueKind,
    User,
)
from ..parse_service import PARSED_STATUSES, finish_parse
from ..pdf_safety import UnsafePdf, check_pdf
from ..ranking_service import reference
from ..schemas import (
    ApplicationOut,
    ApplicationRow,
    AssessmentOut,
    AssessmentStarted,
    IdentityOut,
    SubmittedApplicationOut,
    VerificationOut,
    VerificationStarted,
)
from ..storage import write_private_file
from ..verification_service import (
    IN_PROGRESS as VERIFICATION_IN_PROGRESS,
)
from ..verification_service import (
    begin_verification,
    request_log,
)
from ..worker import wake_workers
from .public import hash_token, is_accepting
from .rubrics import current_rubric

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs", tags=["applications"])
applications_router = APIRouter(prefix="/api/applications", tags=["applications"])

MAX_CV_BYTES = 5 * 1024 * 1024
# v2 adds the sentence about checking the links the candidate gives; v3 words the right to a
# human review as the app offers it: after a decision, with an answer; v4 says how long the data
# is kept and that the candidate can download or delete it from the status page
CONSENT_VERSION = "v4"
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


def _job_fields(job: dict | None) -> dict:
    return {
        "job_status": job["status"] if job else None,
        "job_kind": job["kind"] if job else None,
        "queue_position": job["queue_position"] if job else None,
    }


APPLICATION_JOBS = (QueueKind.parse, QueueKind.verify, QueueKind.assess)


def _current_job(db: Session, application_id: int) -> dict | None:
    return queue_service.current_jobs(db, APPLICATION_JOBS, [application_id]).get(application_id)


def _blind(user: User, out: dict) -> dict:
    """Interviewers never see who a candidate is: no parsed profile (it holds the name, email and
    phone) in the application, and a reference in place of the name in lists."""
    if user.role.value != "interviewer":
        return out
    out = {**out, "profile": None}
    if "candidate_name" in out:
        out["candidate_name"] = reference(out["id"])
        out["email"] = ""
    return out


def _extract_message(exc: ValueError) -> str:
    if str(exc) == "No extractable text":
        return (
            "No text could be read from this CV. It may be a scanned image: please upload a "
            "text-based PDF or a Word file."
        )
    return str(exc)


def _to_out(application: Application, job: dict | None = None) -> dict:
    stored = dict(application.profile.data) if application.profile else {}
    stored.pop("raw_text", None)
    stored.pop("clean_text", None)
    stored.pop("quarantine", None)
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
        "cv_format": "docx" if str(application.cv_path or "").lower().endswith(".docx") else "pdf",
        **_job_fields(job),
    }


@router.get(
    "/{job_id}/applications",
    response_model=list[ApplicationRow],
    dependencies=[Depends(auth.anyone)],
)
def list_applications(
    job_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)
):
    visible_job(db, user, job_id)
    applications = db.scalars(
        select(Application)
        .where(Application.job_id == job_id)
        .order_by(Application.created_at.desc(), Application.id.desc())
    ).all()
    applications = [a for a in applications if can_see(user, a)]
    jobs = queue_service.current_jobs(db, APPLICATION_JOBS, [a.id for a in applications])
    rows = []
    for application in applications:
        out = _to_out(application)
        assessment = application.assessment
        verification = application.verification
        rows.append(
            _blind(
                user,
                {
                    "id": application.id,
                    "candidate_name": application.candidate.name,
                    "email": application.candidate.email,
                    "created_at": application.created_at,
                    "stage": out["stage"],
                    "parse_status": out["parse_status"],
                    "parse_error": out["parse_error"],
                    "assessment_status": assessment.status.value if assessment else None,
                    "overall_fit": assessment.overall_fit if assessment else None,
                    "coverage": assessment.coverage if assessment else None,
                    "fit_adjusted": assessment.fit_adjusted if assessment else None,
                    "flag_count": len(assessment.flags) if assessment else 0,
                    "verification_status": verification.status.value if verification else None,
                    "verification_mode": verification.mode if verification else None,
                    "externally_supported": (verification.counts or {}).get(
                        "externally_supported", 0
                    )
                    if verification
                    else 0,
                    **_job_fields(jobs.get(application.id)),
                },
            )
        )
    return rows


@router.post("/{job_id}/applications", status_code=202, response_model=SubmittedApplicationOut)
def create_application(
    job_id: int,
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
    # The type is read from the bytes, never from the file name or the browser's claim.
    if content.startswith(b"%PDF-"):
        suffix = ".pdf"
        try:
            check_pdf(content)
        except UnsafePdf as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    elif is_docx(content):
        suffix = ".docx"
        try:
            check_docx(content)
        except UnsafeDocx as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    elif image_kind(content) is not None:
        # A photo or scan of the CV: only readable by OCR. Stored as a re-encoded one-page PDF,
        # so OCR, the security layer and the recruiter's viewer handle it like a scanned PDF.
        if not ocr.available():
            raise HTTPException(
                status_code=422,
                detail=(
                    "This CV is an image, and images cannot be read here. Please upload a "
                    "text-based PDF or a Word file."
                ),
            )
        try:
            content = image_to_pdf(content)
            check_pdf(content)
        except (UnsafeImage, UnsafePdf) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        suffix = ".pdf"
    else:
        raise HTTPException(status_code=400, detail="CV must be a PDF or a Word (.docx) file")

    # The stored name is a random UUID; the name the candidate's file had is never used.
    cv_path = write_private_file(settings.upload_dir, content, suffix=suffix)

    # Cheap check up front so a scanned PDF can be re-uploaded; the slow model step runs later.
    raw_text, extract_error = "", None
    try:
        raw_text, _ = extract_text_and_links(str(cv_path), allow_ocr=False)
    except ValueError as exc:
        # A scanned CV is kept when OCR is installed: the parse job reads it, not this request.
        if not (str(exc) == "No extractable text" and suffix == ".pdf" and ocr.available()):
            cv_path.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail=_extract_message(exc)) from exc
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
        finish_parse(db, application.id, ProfileSchema(), "", "failed", extract_error)
    else:
        queue_service.enqueue(db, QueueKind.parse, application.id)
        db.commit()
        wake_workers()

    db.refresh(application)
    job = queue_service.current_jobs(db, APPLICATION_JOBS, [application.id]).get(application.id)
    return {
        **_to_out(application, job),
        "reference": f"CV-{application.id:06d}",
        "status_token": token,
    }


@applications_router.post(
    "/{application_id}/reparse",
    status_code=202,
    response_model=ApplicationOut,
)
def reparse_application(
    application_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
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
    record(
        db, user, "cv_reparse_requested", "application", application_id, {"previous_status": status}
    )
    queue_service.enqueue(db, QueueKind.parse, application_id)
    db.commit()
    wake_workers()
    db.refresh(application)
    return _to_out(application, _current_job(db, application_id))


@applications_router.get(
    "/{application_id}", response_model=ApplicationOut, dependencies=[Depends(auth.anyone)]
)
def get_application(
    application_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)
):
    application = visible_application(db, user, application_id)
    return _blind(user, _to_out(application, _current_job(db, application_id)))


# ---------- assessment ----------
def externally_supported(row: EvidenceRecord) -> bool:
    """True when a check that read an outside source supported the claim."""
    return row.verdict.value == "supported" and any(
        v.get("verdict") == "supported" and v.get("needs_network") for v in row.verifications or []
    )


def _evidence_out(row: EvidenceRecord) -> dict:
    return {
        "id": row.id,
        "claim_id": row.claim_id,
        "section": row.section,
        "text": row.claim,
        "source": row.source,
        "verdict": row.verdict.value,
        "confidence": row.confidence,
        "reason": row.reason,
        "verified_by": row.verified_by or [],
        "verifications": row.verifications or [],
        "externally_supported": externally_supported(row),
        "notes": row.notes,
    }


def _assessment_out(application: Application, db: Session) -> dict:
    assessment = application.assessment
    if assessment is None:
        return {"status": "none", "flags": [], "notes": [], "dimensions": [], "evidence": []}
    evidence = db.scalars(
        select(EvidenceRecord)
        .where(EvidenceRecord.application_id == application.id)
        .order_by(EvidenceRecord.id)
    ).all()
    by_claim = {e.claim_id: _evidence_out(e) for e in evidence}
    scores = db.scalars(
        select(DimensionScore)
        .where(DimensionScore.application_id == application.id)
        .order_by(DimensionScore.id)
    ).all()
    dimensions = [
        {
            "dimension_key": score.dimension,
            "name": score.name,
            "weight": score.weight,
            "must_have": score.must_have,
            "level": score.level,
            "confidence": score.confidence,
            "source": score.source,
            "rationales": score.rationales,
            "notes": score.notes,
            "must_have_gap": score.must_have and (score.level is None or score.level <= 1),
            "evidence": [by_claim[c] for c in score.citations if c in by_claim],
        }
        for score in scores
    ]
    return {
        "status": assessment.status.value,
        "error": assessment.error,
        "rubric_id": assessment.rubric_id,
        "rubric_version": assessment.rubric_version,
        "model": assessment.model,
        "mode": assessment.mode,
        "started_at": assessment.started_at,
        "finished_at": assessment.finished_at,
        "overall_fit": assessment.overall_fit,
        "coverage": assessment.coverage,
        "fit_adjusted": assessment.fit_adjusted,
        "flags": assessment.flags,
        "notes": assessment.notes,
        "dimensions": dimensions,
        "evidence": list(by_claim.values()),
    }


@applications_router.post(
    "/{application_id}/assess",
    status_code=202,
    response_model=AssessmentStarted,
)
def assess_application(
    application_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    status = application.profile.data.get("parse_status") if application.profile else None
    if status not in PARSED_STATUSES:
        raise HTTPException(
            status_code=409, detail="The CV has not been parsed yet; it cannot be assessed"
        )
    rubric = current_rubric(db, application.job_id)
    if rubric is None:
        raise HTTPException(status_code=409, detail="The job has no approved rubric")
    if application.assessment and application.assessment.status in IN_PROGRESS:
        raise HTTPException(status_code=409, detail="An assessment is already in progress")
    begin_assessment(db, application, rubric, user)
    queue_service.enqueue(db, QueueKind.assess, application_id)
    db.commit()
    wake_workers()
    db.refresh(application)
    return {"status": application.assessment.status.value, "rubric_version": rubric.version}


@applications_router.get(
    "/{application_id}/assessment",
    response_model=AssessmentOut,
    dependencies=[Depends(auth.anyone)],
)
def get_assessment(
    application_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)
):
    application = visible_application(db, user, application_id)
    return _assessment_out(application, db)


@applications_router.post("/{application_id}/identity", response_model=IdentityOut)
def reveal_identity(
    application_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    """Recruiters see candidates blinded by default; showing the identity is recorded."""
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    record(db, user, "identity_revealed", "application", application_id)
    db.commit()
    candidate = application.candidate
    return {"name": candidate.name, "email": candidate.email, "phone": application.phone}


# ---------- verification ----------
@applications_router.post(
    "/{application_id}/verify",
    status_code=202,
    response_model=VerificationStarted,
)
def verify_application(
    application_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    """Check the claims against public sources again, then re-assess (which re-ranks)."""
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    status = application.profile.data.get("parse_status") if application.profile else None
    if status not in PARSED_STATUSES:
        raise HTTPException(
            status_code=409, detail="The CV has not been parsed yet; it cannot be verified"
        )
    if application.verification and application.verification.status in VERIFICATION_IN_PROGRESS:
        raise HTTPException(status_code=409, detail="A verification is already in progress")
    if application.assessment and application.assessment.status in IN_PROGRESS:
        raise HTTPException(status_code=409, detail="An assessment is in progress; try again soon")
    begin_verification(db, application, user)
    queue_service.enqueue(db, QueueKind.verify, application_id)
    db.commit()
    wake_workers()
    return {"status": application.verification.status.value, "mode": application.verification.mode}


@applications_router.get(
    "/{application_id}/verification",
    response_model=VerificationOut,
    dependencies=[Depends(auth.anyone)],
)
def get_verification(
    application_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)
):
    application = visible_application(db, user, application_id)
    verification = application.verification
    if verification is None:
        return {"status": "none"}
    results = verification.results or {}
    final = {
        e.claim_id: e.verdict.value
        for e in db.scalars(
            select(EvidenceRecord).where(EvidenceRecord.application_id == application_id)
        )
    }
    claims = (
        extract_claims(application.profile.data, application.profile.links)
        if application.profile
        else []
    )
    return {
        "status": verification.status.value,
        "mode": verification.mode,
        "started_at": verification.started_at,
        "finished_at": verification.finished_at,
        "error": verification.error,
        "counts": verification.counts or {},
        "claims": [
            {
                "claim_id": c.id,
                "kind": c.kind,
                "section": c.section,
                "text": c.text,
                "verdict": final.get(c.id),
                "results": results.get(c.id, []),
                # Where the claim sits in the CV, as numbers only: the passage itself is served
                # by /cv/passages to staff, so this stays safe for a blinded view.
                "page": c.meta.get("page"),
                "located": bool(c.meta.get("span")),
            }
            for c in claims
        ],
        "requests": request_log(db, application_id),
    }
