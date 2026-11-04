"""Stage 4: ranking and shortlisting. The system suggests; the recruiter decides."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Application, AuditLog, Job
from ..ranking_service import latest_snapshot, reference, refresh_in_background
from ..schemas import RankingRefreshStarted

router = APIRouter(prefix="/api/jobs", tags=["ranking"])


def _get_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/{job_id}/ranking")
def get_ranking(job_id: int, reveal: bool = False, db: Session = Depends(get_db)):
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
            db.add(
                AuditLog(
                    actor="recruiter",
                    action="identity_revealed",
                    entity_type="application",
                    entity_id=application.id,
                    detail={"via": "ranking", "snapshot_id": snapshot.id},
                )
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


@router.post("/{job_id}/ranking/refresh", status_code=202, response_model=RankingRefreshStarted)
def refresh_ranking_endpoint(
    job_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    _get_job(db, job_id)
    background_tasks.add_task(refresh_in_background, job_id, "on_demand", "recruiter")
    return {"status": "started"}
