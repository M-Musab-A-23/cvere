"""Data retention and the candidate's data rights (docs/privacy.md).

The candidate's routes are public on purpose: the status token is the credential, as for every
other action on the status page. Both need `confirm: true` and both are audited.

The retention routes are for admins: the policy, when the sweep runs next, a dry-run preview,
running it now, the history of sweeps, and archiving a hired candidate's application.
"""

import json

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import auth, queue_service, retention_service
from ..audit import CANDIDATE, Actor, record
from ..db import get_db
from ..models import Application, QueueKind, User
from ..ranking_service import reference
from ..worker import wake_workers
from .public import application_by_token

public_router = APIRouter(prefix="/api/public/applications/status/{token}", tags=["public"])
router = APIRouter(
    prefix="/api/retention", tags=["retention"], dependencies=[Depends(auth.admin_only)]
)


class Confirm(BaseModel):
    confirm: bool = False


def _confirmed(body: Confirm) -> None:
    if not body.confirm:
        raise HTTPException(status_code=422, detail="Please confirm first")


# ---------- the candidate ----------
@public_router.post("/export")
def export_my_data(token: str, body: Confirm = Confirm(), db: Session = Depends(get_db)):
    """A JSON file of everything stored about the application that the candidate may see."""
    _confirmed(body)
    application = application_by_token(db, token)
    data = retention_service.export(db, application, token)
    record(db, CANDIDATE, "candidate_exported_data", "application", application.id)
    db.commit()
    return Response(
        content=json.dumps(data, default=str, indent=2, ensure_ascii=False),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{reference(application.id)}.json"',
            "Cache-Control": "private, no-store",
        },
    )


@public_router.post("/delete")
def delete_my_application(token: str, body: Confirm = Confirm(), db: Session = Depends(get_db)):
    """Before a final decision: withdraw, then anonymise. After it: anonymise."""
    _confirmed(body)
    application = application_by_token(db, token)
    result = retention_service.delete_by_candidate(db, application)
    db.commit()
    wake_workers()  # the job is ranked again without a withdrawn candidate
    return result


# ---------- admins ----------
def _archive_row(application: Application) -> dict:
    return {
        "application_id": application.id,
        "reference": reference(application.id),
        "job_id": application.job_id,
        "job_title": application.job.title,
        "job_status": application.job.status.value,
    }


@router.get("")
def retention_overview(db: Session = Depends(get_db)):
    return {
        "policy": retention_service.policy(),
        "next_sweep": retention_service.next_sweep(db),
        "history": retention_service.history(db),
        "hired_to_archive": [_archive_row(a) for a in retention_service.hired_to_archive(db)],
    }


@router.get("/preview")
def retention_preview(db: Session = Depends(get_db)):
    """The dry run: what a sweep now would remove. Changes nothing."""
    return retention_service.preview(db)


class RunBody(BaseModel):
    dry_run: bool = False


@router.post("/run", status_code=202)
def run_sweep_now(
    body: RunBody = RunBody(), user: User = Depends(auth.admin_only), db: Session = Depends(get_db)
):
    """Queue a sweep now (or return the one already waiting)."""
    job = queue_service.enqueue(
        db,
        QueueKind.retention_sweep,
        0,
        {"actor": Actor.of(user).to_payload(), "dry_run": body.dry_run},
    )
    db.commit()
    wake_workers()
    return {
        "job_id": job.id,
        "status": job.status.value,
        "dry_run": bool(job.payload.get("dry_run")),
    }


@router.post("/applications/{application_id}/archive")
def archive_hired_application(
    application_id: int,
    body: Confirm = Confirm(),
    user: User = Depends(auth.admin_only),
    db: Session = Depends(get_db),
):
    _confirmed(body)
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    result = retention_service.archive_hired(db, application, Actor.of(user))
    db.commit()
    return {"application_id": application_id, "anonymised": True, **result}
