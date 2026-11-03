"""Stage 1: scoring rubric generation, review and approval."""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.rubric.generate import apply_lint, generate_rubric
from agents.rubric.schema import RubricDraft

from ..db import SessionLocal, get_db
from ..models import AuditLog, Job, Rubric, RubricSource, RubricStatus
from ..schemas import (
    RubricActor,
    RubricApprove,
    RubricEdit,
    RubricOut,
    RubricStarted,
    RubricSummary,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs", tags=["rubrics"])
rubrics_router = APIRouter(prefix="/api/rubrics", tags=["rubrics"])


def current_rubric(db: Session, job_id: int) -> Rubric | None:
    """The rubric scoring must use: the latest approved version of the job."""
    return db.scalars(
        select(Rubric)
        .where(Rubric.job_id == job_id, Rubric.status == RubricStatus.approved)
        .order_by(Rubric.version.desc())
    ).first()


def _to_out(db: Session, rubric: Rubric) -> dict:
    current = current_rubric(db, rubric.job_id)
    return {
        **{c: getattr(rubric, c) for c in RubricOut.model_fields if c != "is_current"},
        "is_current": current is not None and current.id == rubric.id,
    }


def _next_version(db: Session, job_id: int) -> int:
    latest = db.scalar(select(func.max(Rubric.version)).where(Rubric.job_id == job_id))
    return (latest or 0) + 1


def _audit(db: Session, action: str, rubric: Rubric, actor: str, **detail) -> None:
    db.add(
        AuditLog(
            actor=actor,
            action=action,
            entity_type="rubric",
            entity_id=rubric.id,
            detail={"rubric_id": rubric.id, "version": rubric.version, **detail},
        )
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


def generate_in_background(rubric_id: int, title: str, description: str) -> None:
    """Run the slow model step with its own session; never raises."""
    with SessionLocal() as db:
        rubric = db.get(Rubric, rubric_id)
        try:
            draft = generate_rubric(title, description)
            rubric.dimensions = [d.model_dump() for d in draft.dimensions]
            rubric.notes = draft.notes
            rubric.warnings = draft.warnings
            rubric.source = RubricSource(draft.source)
            rubric.status = RubricStatus.draft
            _audit(db, "rubric_generated", rubric, "system", source=draft.source)
        except Exception as exc:
            logger.exception("Rubric generation failed")
            db.rollback()
            rubric = db.get(Rubric, rubric_id)
            rubric.status = RubricStatus.failed
            rubric.error = f"{type(exc).__name__}: {exc}"
            _audit(db, "rubric_generation_failed", rubric, "system", error=rubric.error)
        db.commit()


@router.post("/{job_id}/rubric/generate", status_code=202, response_model=RubricStarted)
def start_generation(
    job_id: int,
    background_tasks: BackgroundTasks,
    body: RubricActor = Body(default_factory=RubricActor),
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
    _audit(db, "rubric_generation_started", rubric, body.actor)
    db.commit()
    background_tasks.add_task(generate_in_background, rubric.id, job.title, job.description)
    return rubric


@router.get("/{job_id}/rubric", response_model=RubricOut)
def get_rubric(job_id: int, version: int | None = None, db: Session = Depends(get_db)):
    query = select(Rubric).where(Rubric.job_id == job_id)
    query = query.where(Rubric.version == version) if version else query
    rubric = db.scalars(query.order_by(Rubric.version.desc())).first()
    if rubric is None:
        raise HTTPException(status_code=404, detail="Rubric not found")
    return _to_out(db, rubric)


@router.get("/{job_id}/rubrics", response_model=list[RubricSummary])
def list_rubrics(job_id: int, db: Session = Depends(get_db)):
    return db.scalars(
        select(Rubric).where(Rubric.job_id == job_id).order_by(Rubric.version.desc())
    ).all()


@rubrics_router.put("/{rubric_id}", response_model=RubricOut)
def edit_rubric(rubric_id: int, payload: RubricEdit, db: Session = Depends(get_db)):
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
    _audit(db, "rubric_edited", rubric, payload.edited_by, source=rubric.source.value)
    db.commit()
    return _to_out(db, rubric)


@rubrics_router.post("/{rubric_id}/approve", response_model=RubricOut)
def approve_rubric(rubric_id: int, payload: RubricApprove, db: Session = Depends(get_db)):
    rubric = _get_rubric(db, rubric_id)
    _require_draft(rubric, "approve")
    rubric.status = RubricStatus.approved
    rubric.approved_at = datetime.now(UTC).replace(tzinfo=None)
    rubric.approved_by = payload.approved_by
    _audit(db, "rubric_approved", rubric, payload.approved_by)
    db.commit()
    return _to_out(db, rubric)


@rubrics_router.post("/{rubric_id}/revise", status_code=201, response_model=RubricOut)
def revise_rubric(
    rubric_id: int,
    body: RubricActor = Body(default_factory=RubricActor),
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
    _audit(db, "rubric_revised", revision, body.actor, revised_from=original.version)
    db.commit()
    return _to_out(db, revision)
