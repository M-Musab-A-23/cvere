"""Stage 5 set-up: a job's interview plan. Each stage covers rubric dimensions and has the
interviewers who sit on it."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..access import visible_job
from ..audit import record
from ..db import get_db
from ..models import InterviewStage, InterviewStageInterviewer, Job, User
from .rubrics import current_rubric

router = APIRouter(prefix="/api", tags=["interview plan"])

MIN_DURATION = 15
MAX_DURATION = 180


class StageBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    position: int | None = Field(default=None, ge=1, le=50)
    duration_minutes: int = Field(ge=MIN_DURATION, le=MAX_DURATION)
    dimension_keys: list[str] = Field(min_length=1)
    interviewer_ids: list[int] = Field(min_length=1)


def rubric_dimensions(db: Session, job_id: int) -> list[dict]:
    rubric = current_rubric(db, job_id)
    return list(rubric.dimensions) if rubric else []


def dimensions_out(dimensions: list[dict]) -> list[dict]:
    return [
        {
            "key": d["key"],
            "name": d["name"],
            "description": d.get("description", ""),
            "must_have": d.get("must_have", False),
            "interview": "interview" in (d.get("evidence_sources") or []),
            "anchors": d.get("anchors", []),
        }
        for d in dimensions
    ]


def job_stages(db: Session, job_id: int) -> list[InterviewStage]:
    return list(
        db.scalars(
            select(InterviewStage)
            .where(InterviewStage.job_id == job_id)
            .order_by(InterviewStage.position, InterviewStage.id)
        ).all()
    )


def stage_out(stage: InterviewStage, names: dict[str, str] | None = None) -> dict:
    names = names or {}
    people = sorted((link.user for link in stage.interviewer_links), key=lambda u: u.full_name)
    return {
        "id": stage.id,
        "job_id": stage.job_id,
        "name": stage.name,
        "position": stage.position,
        "duration_minutes": stage.duration_minutes,
        "dimension_keys": list(stage.dimension_keys),
        "dimension_names": [names.get(k, k) for k in stage.dimension_keys],
        "interviewers": [{"id": u.id, "full_name": u.full_name} for u in people],
    }


def _validate(db: Session, job: Job, body: StageBody) -> tuple[list[str], list[int]]:
    keys = list(dict.fromkeys(body.dimension_keys))
    known = {d["key"] for d in rubric_dimensions(db, job.id)}
    if not known:
        raise HTTPException(status_code=409, detail="The job needs an approved rubric first")
    unknown = [k for k in keys if k not in known]
    if unknown:
        raise HTTPException(
            status_code=422, detail=f"Not dimensions of the current rubric: {', '.join(unknown)}"
        )
    people = list(dict.fromkeys(body.interviewer_ids))
    outsiders = [i for i in people if i not in job.interviewer_ids]
    if outsiders:
        raise HTTPException(
            status_code=422,
            detail="Every stage interviewer must first be assigned to the job "
            f"(not assigned: {', '.join(map(str, outsiders))})",
        )
    return keys, people


def _set_people(stage: InterviewStage, people: list[int]) -> None:
    keep = [link for link in stage.interviewer_links if link.user_id in people]
    stage.interviewer_links[:] = keep
    have = {link.user_id for link in keep}
    for user_id in people:
        if user_id not in have:
            stage.interviewer_links.append(InterviewStageInterviewer(user_id=user_id))


def _staff_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def stage_or_404(db: Session, stage_id: int) -> InterviewStage:
    stage = db.get(InterviewStage, stage_id)
    if stage is None:
        raise HTTPException(status_code=404, detail="Interview stage not found")
    return stage


def plan_out(db: Session, job: Job) -> dict:
    dimensions = rubric_dimensions(db, job.id)
    names = {d["key"]: d["name"] for d in dimensions}
    return {
        "job_id": job.id,
        "stages": [stage_out(s, names) for s in job_stages(db, job.id)],
        "dimensions": dimensions_out(dimensions),
        "duration_range": [MIN_DURATION, MAX_DURATION],
    }


@router.get("/jobs/{job_id}/interview-stages")
def get_plan(job_id: int, user: User = Depends(auth.anyone), db: Session = Depends(get_db)):
    """The stages in order, and the rubric dimensions a stage can cover (`interview` marks those
    whose evidence comes from interviews; the form preselects them)."""
    return plan_out(db, visible_job(db, user, job_id))


@router.post("/jobs/{job_id}/interview-stages", status_code=201)
def create_stage(
    job_id: int, body: StageBody, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    job = _staff_job(db, job_id)
    keys, people = _validate(db, job, body)
    position = body.position or len(job_stages(db, job.id)) + 1
    stage = InterviewStage(
        job_id=job.id,
        name=body.name.strip(),
        position=position,
        duration_minutes=body.duration_minutes,
        dimension_keys=keys,
    )
    _set_people(stage, people)
    db.add(stage)
    db.flush()
    record(
        db,
        user,
        "interview_stage_created",
        "job",
        job.id,
        {"stage_id": stage.id, "name": stage.name, "dimensions": keys, "interviewers": people},
    )
    db.commit()
    return plan_out(db, job)


@router.put("/interview-stages/{stage_id}")
def update_stage(
    stage_id: int, body: StageBody, user: User = Depends(auth.staff), db: Session = Depends(get_db)
):
    stage = stage_or_404(db, stage_id)
    job = stage.job
    keys, people = _validate(db, job, body)
    stage.name = body.name.strip()
    stage.duration_minutes = body.duration_minutes
    stage.dimension_keys = keys
    if body.position is not None:
        stage.position = body.position
    _set_people(stage, people)
    record(
        db,
        user,
        "interview_stage_updated",
        "job",
        job.id,
        {"stage_id": stage.id, "name": stage.name, "dimensions": keys, "interviewers": people},
    )
    db.commit()
    return plan_out(db, job)


@router.delete("/interview-stages/{stage_id}")
def delete_stage(stage_id: int, user: User = Depends(auth.staff), db: Session = Depends(get_db)):
    stage = stage_or_404(db, stage_id)
    job = stage.job
    record(
        db,
        user,
        "interview_stage_deleted",
        "job",
        job.id,
        {"stage_id": stage.id, "name": stage.name},
    )
    db.delete(stage)
    db.commit()
    return plan_out(db, job)
