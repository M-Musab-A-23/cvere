"""What the candidate page needs besides the assessment: the original CV and the timeline."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.assessment.claims import extract_claims

from .. import auth
from ..audit import record
from ..config import settings
from ..db import get_db
from ..models import Application, AuditLog, User
from ..ranking_service import reference
from ..timeline import HIDDEN_ACTIONS, describe

router = APIRouter(prefix="/api/applications", tags=["candidate page"])


def _get_application(db: Session, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


def stored_cv(application: Application) -> Path:
    """The CV file, if it exists and is inside the upload folder."""
    path = Path(application.cv_path).resolve()
    root = Path(settings.upload_dir).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="The stored CV file is missing")
    return path


@router.get("/{application_id}/cv", response_class=FileResponse)
def get_cv(application_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)):
    """The original CV: a PDF is shown inline, a Word file is downloaded (browsers cannot show
    it). Admins and recruiters only; every view is audited. The file name is the reference,
    never the candidate's name."""
    application = _get_application(db, application_id)
    path = stored_cv(application)
    record(db, user, "cv_viewed", "application", application_id)
    db.commit()
    is_word = path.suffix.lower() == ".docx"
    return FileResponse(
        path,
        media_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            if is_word
            else "application/pdf"
        ),
        content_disposition_type="attachment" if is_word else "inline",
        filename=f"{reference(application_id)}{'.docx' if is_word else '.pdf'}",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


PASSAGE_CONTEXT = 160  # characters of CV text shown on each side of a cited passage


@router.get("/{application_id}/cv/passages")
def get_cv_passages(
    application_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    """The CV passage each claim was read from, with a little text around it, so a recruiter
    can see a claim highlighted in the CV it came from. Only spans the claim builder checked
    against the text are served. Staff only and audited like the CV itself, because a passage
    can carry what the blinded claims leave out."""
    application = _get_application(db, application_id)
    profile = application.profile
    if profile is None or not isinstance((profile.data or {}).get("clean_text"), str):
        return {"passages": {}}
    text = profile.data["clean_text"]
    passages = {}
    for claim in extract_claims(profile.data, profile.links):
        span = claim.meta.get("span")
        if not span:
            continue
        start, end = span
        passages[claim.id] = {
            "page": claim.meta.get("page"),
            "before": text[max(0, start - PASSAGE_CONTEXT) : start],
            "text": text[start:end],
            "after": text[end : end + PASSAGE_CONTEXT],
        }
    record(db, user, "cv_viewed", "application", application_id, passages=len(passages))
    db.commit()
    return {"passages": passages}


@router.get("/{application_id}/timeline", dependencies=[Depends(auth.staff)])
def get_timeline(application_id: int, db: Session = Depends(get_db)):
    """The application's audit entries in order, as sentences."""
    _get_application(db, application_id)
    entries = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.entity_type == "application",
            AuditLog.entity_id == application_id,
            AuditLog.action.not_in(HIDDEN_ACTIONS),
        )
        .order_by(AuditLog.id)
    ).all()
    return [
        {
            "id": e.id,
            "at": e.created_at,
            "actor": e.actor,
            "action": e.action,
            "text": describe(e),
        }
        for e in entries
    ]
