"""What the candidate page needs besides the assessment: the original CV and the timeline."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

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
    """The original PDF, shown inline. Admins and recruiters only; every view is audited. The file
    name is the reference, never the candidate's name."""
    application = _get_application(db, application_id)
    path = stored_cv(application)
    record(db, user, "cv_viewed", "application", application_id)
    db.commit()
    return FileResponse(
        path,
        media_type="application/pdf",
        content_disposition_type="inline",
        filename=f"{reference(application_id)}.pdf",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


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
