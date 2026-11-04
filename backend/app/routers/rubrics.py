"""Stage 1: scoring rubric generation, review and approval."""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.rubric.generate import apply_lint
from agents.rubric.schema import RubricDraft

from .. import auth, queue_service
from ..audit import record
from ..db import get_db
from ..models import Job, QueueKind, Rubric, RubricSource, RubricStatus, User
from ..schemas import (
    RubricActor,
    RubricApprove,
    RubricEdit,
    RubricOut,
    RubricStarted,
    RubricSummary,
)
from ..worker import wake_workers

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs", tags=["rubrics"])
rubrics_router = APIRouter(prefix="/api/rubrics", tags=["rubrics"])

# Columns of RubricOut that are read straight from the table row.
RUBRIC_COLUMNS = (
    "id",
    "version",
    "status",
    "source",
    "created_at",
    "job_id",
    "dimensions",
    "notes",
    "warnings",
    "error",
    "approved_at",
    "approved_by",
)


def current_rubric(db: Session, job_id: int) -> Rubric | None:
    """The rubric scoring must use: the latest approved version of the job."""
    return db.scalars(
        select(Rubric)
        .where(Rubric.job_id == job_id, Rubric.status == RubricStatus.approved)
        .order_by(Rubric.version.desc())
    ).first()


def _job_fields(db: Session, rubric_ids: list[int]) -> dict[int, dict]:
    """For each rubric whose generation is queued or running: job_status and queue_position."""
    found = queue_service.current_jobs(db, (QueueKind.rubric,), rubric_ids)
    return {
        rubric_id: {"job_status": job["status"], "queue_position": job["queue_position"]}
        for rubric_id, job in found.items()
    }


NO_JOB = {"job_status": None, "queue_position": None}


def _to_out(db: Session, rubric: Rubric) -> dict:
    current = current_rubric(db, rubric.job_id)
    summary = {c: getattr(rubric, c) for c in RubricOut.model_fields if c in RUBRIC_COLUMNS}
    return {
        **summary,
        "is_current": current is not None and current.id == rubric.id,
        **_job_fields(db, [rubric.id]).get(rubric.id, NO_JOB),
    }


def _next_version(db: Session, job_id: int) -> int:
    latest = db.scalar(select(func.max(Rubric.version)).where(Rubric.job_id == job_id))
    return (latest or 0) + 1


def _audit(db: Session, action: str, rubric: Rubric, user: User, **detail) -> None:
    record(
        db,
        user,
        action,
        "rubric",
        rubric.id,
        {"rubric_id": rubric.id, "version": rubric.version, **detail},
    )


def _get_rubric(db: Session, rubric_id: int) -> Rubric:
    rubric = db.get(Rubric, rubric_id)
    if rubric is None:
        raise HTTPException(status_code=404, detail="Rubric not found")
    return rubric


def _require_draft(rubric: Rubric, action: str) -> None:
    if rubric.status == RubricStatus.approved:
        raise HTTPException(
            status_code=409,
            detail=f"Rubric version {rubric.version} is approved and cannot be changed; "
            "revise it to create a new draft",
        )
    if rubric.status != RubricStatus.draft:
        raise HTTPException(
            status_code=409, detail=f"Cannot {action} a rubric with status '{rubric.status.value}'"
        )


@router.post(
    "/{job_id}/rubric/generate",
    status_code=202,
    response_model=RubricStarted,
    dependencies=[Depends(auth.staff)],
)
def start_generation(
    job_id: int,
    body: RubricActor = Body(default_factory=RubricActor),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    rubric = Rubric(
        job_id=job_id, version=_next_version(db, job_id), status=RubricStatus.generating
    )
    db.add(rubric)
    db.flush()
    _audit(db, "rubric_generation_started", rubric, user)
    queue_service.enqueue(db, QueueKind.rubric, rubric.id)
    db.commit()
    wake_workers()
    return {
        "id": rubric.id,
        "job_id": rubric.job_id,
        "version": rubric.version,
        "status": rubric.status,
        **_job_fields(db, [rubric.id]).get(rubric.id, NO_JOB),
    }


@router.get("/{job_id}/rubric", response_model=RubricOut, dependencies=[Depends(auth.staff)])
def get_rubric(job_id: int, version: int | None = None, db: Session = Depends(get_db)):
    query = select(Rubric).where(Rubric.job_id == job_id)
    query = query.where(Rubric.version == version) if version else query
    rubric = db.scalars(query.order_by(Rubric.version.desc())).first()
    if rubric is None:
        raise HTTPException(status_code=404, detail="Rubric not found")
    return _to_out(db, rubric)


@router.get(
    "/{job_id}/rubrics", response_model=list[RubricSummary], dependencies=[Depends(auth.staff)]
)
def list_rubrics(job_id: int, db: Session = Depends(get_db)):
    rubrics = db.scalars(
        select(Rubric).where(Rubric.job_id == job_id).order_by(Rubric.version.desc())
    ).all()
    jobs = _job_fields(db, [r.id for r in rubrics])
    return [
        {
            "id": r.id,
            "version": r.version,
            "status": r.status,
            "source": r.source,
            "created_at": r.created_at,
            **jobs.get(r.id, NO_JOB),
        }
        for r in rubrics
    ]


@rubrics_router.put("/{rubric_id}", response_model=RubricOut, dependencies=[Depends(auth.staff)])
def edit_rubric(
    rubric_id: int,
    payload: RubricEdit,
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    rubric = _get_rubric(db, rubric_id)
    _require_draft(rubric, "edit")
    try:
        draft = RubricDraft.model_validate(
            {"dimensions": payload.dimensions, "notes": payload.notes, "warnings": rubric.warnings}
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=exc.errors(include_url=False, include_context=False, include_input=False),
        ) from None

    dimensions = [d.model_dump() for d in draft.dimensions]
    if dimensions != rubric.dimensions:
        rubric.source = RubricSource.manual
    rubric.dimensions = dimensions
    rubric.notes = payload.notes
    rubric.warnings = apply_lint(draft).warnings
    _audit(db, "rubric_edited", rubric, user, source=rubric.source.value)
    db.commit()
    return _to_out(db, rubric)


@rubrics_router.post(
    "/{rubric_id}/approve", response_model=RubricOut, dependencies=[Depends(auth.staff)]
)
def approve_rubric(
    rubric_id: int,
    payload: RubricApprove = Body(default_factory=RubricApprove),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    rubric = _get_rubric(db, rubric_id)
    _require_draft(rubric, "approve")
    rubric.status = RubricStatus.approved
    rubric.approved_at = datetime.now(UTC).replace(tzinfo=None)
    rubric.approved_by = user.full_name
    _audit(db, "rubric_approved", rubric, user)
    db.commit()
    return _to_out(db, rubric)


@rubrics_router.post(
    "/{rubric_id}/revise",
    status_code=201,
    response_model=RubricOut,
    dependencies=[Depends(auth.staff)],
)
def revise_rubric(
    rubric_id: int,
    body: RubricActor = Body(default_factory=RubricActor),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    original = _get_rubric(db, rubric_id)
    if original.status != RubricStatus.approved:
        raise HTTPException(status_code=409, detail="Only an approved rubric can be revised")
    revision = Rubric(
        job_id=original.job_id,
        version=_next_version(db, original.job_id),
        status=RubricStatus.draft,
        source=original.source,
        dimensions=original.dimensions,
        notes=original.notes,
        warnings=original.warnings,
    )
    db.add(revision)
    db.flush()
    _audit(db, "rubric_revised", revision, user, revised_from=original.version)
    db.commit()
    return _to_out(db, revision)
