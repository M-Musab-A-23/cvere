"""Stage 4: ranking and shortlisting. The system suggests; the recruiter decides."""

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth, queue_service
from ..audit import Actor, record
from ..db import get_db
from ..models import Application, Job, QueueKind, User
from ..ranking_service import latest_snapshot, reference
from ..schemas import (
    BulkDecisionBody,
    BulkDecisionOut,
    DecisionBody,
    DecisionOut,
    RankingRefreshStarted,
)
from ..shortlist_service import decide_many
from ..worker import wake_workers

router = APIRouter(prefix="/api/jobs", tags=["ranking"])
applications_router = APIRouter(prefix="/api/applications", tags=["ranking"])


def _get_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/{job_id}/ranking")
def get_ranking(
    job_id: int,
    reveal: bool = False,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    """The current ranking. Names are hidden unless `reveal=true`, which is recorded."""
    _get_job(db, job_id)
    snapshot = latest_snapshot(db, job_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="This job has no ranking yet")
    ids = [item["application_id"] for item in snapshot.items]
    applications = {
        a.id: a for a in db.scalars(select(Application).where(Application.id.in_(ids))).all()
    }
    candidates = []
    for item in snapshot.items:
        application = applications.get(item["application_id"])
        candidates.append(
            {
                **item,
                "label": reference(item["application_id"]),
                "name": application.candidate.name if reveal and application else None,
                "stage": application.stage.value if application else None,
            }
        )
        if reveal and application:
            record(
                db,
                user,
                "identity_revealed",
                "application",
                application.id,
                {"via": "ranking", "snapshot_id": snapshot.id},
            )
    if reveal:
        db.commit()
    return {
        "snapshot_id": snapshot.id,
        "job_id": job_id,
        "created_at": snapshot.created_at,
        "rubric_version": snapshot.rubric_version,
        "mode": snapshot.mode,
        "shortlist_target": snapshot.shortlist_target,
        "trigger": snapshot.trigger,
        "suggested_ids": snapshot.suggested_ids,
        "thresholds": snapshot.config,
        "candidates": candidates,
    }


@router.post(
    "/{job_id}/ranking/refresh",
    status_code=202,
    response_model=RankingRefreshStarted,
)
def refresh_ranking_endpoint(
    job_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    _get_job(db, job_id)
    queue_service.enqueue(
        db, QueueKind.rank, job_id, {"trigger": "on_demand", "actor": Actor.of(user).to_payload()}
    )
    db.commit()
    wake_workers()
    return {"status": "started"}


def _decided(rows, db: Session) -> dict:
    out = []
    for row in rows:
        application = db.get(Application, row.application_id)
        out.append(
            {
                "application_id": row.application_id,
                "decision": row.decision,
                "stage": application.stage.value,
                "snapshot_id": row.snapshot_id,
                "suggested": row.suggested,
            }
        )
    return {"decided": out}


def _decide_one(application_id: int, decision: str, user: User, body: DecisionBody, db: Session):
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    rows = decide_many(db, application.job_id, [application_id], decision, user, body.reason)
    db.commit()
    return _decided(rows, db)["decided"][0]


@applications_router.post("/{application_id}/shortlist", response_model=DecisionOut)
def shortlist_application(
    application_id: int,
    body: DecisionBody = Body(default_factory=DecisionBody),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    return _decide_one(application_id, "shortlist", user, body, db)


@applications_router.post("/{application_id}/reject", response_model=DecisionOut)
def reject_application(
    application_id: int,
    body: DecisionBody = Body(default_factory=DecisionBody),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    return _decide_one(application_id, "reject", user, body, db)


@applications_router.post("/{application_id}/undo", response_model=DecisionOut)
def undo_decision(
    application_id: int,
    body: DecisionBody = Body(default_factory=DecisionBody),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    return _decide_one(application_id, "undo", user, body, db)


@applications_router.post("/{application_id}/undo-reject", response_model=DecisionOut)
def undo_rejection(
    application_id: int,
    body: DecisionBody = Body(default_factory=DecisionBody),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    """Reopen a rejected candidate: back to screened, shown to the candidate as under review."""
    return _decide_one(application_id, "undo_reject", user, body, db)


@router.post("/{job_id}/shortlist/bulk", response_model=BulkDecisionOut)
def bulk_decision(
    job_id: int,
    body: BulkDecisionBody,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    """All or nothing: if any application cannot take the decision, none of them change."""
    _get_job(db, job_id)
    rows = decide_many(db, job_id, body.application_ids, body.decision, user, body.reason)
    db.commit()
    return _decided(rows, db)
