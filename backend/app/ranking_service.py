"""Stage 4: turn a job's finished assessments into a stored, explained ranking."""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.ranking.rank import CONFIG, CandidateInput, DimInput, rank_candidates, summarise

from .db import SessionLocal
from .models import (
    Application,
    Assessment,
    AssessmentStatus,
    AuditLog,
    DimensionScore,
    Job,
    RankingSnapshot,
)

logger = logging.getLogger(__name__)


def reference(application_id: int) -> str:
    """The blinded label a recruiter sees instead of a name."""
    return f"CV-{application_id:06d}"


def build_inputs(db: Session, job_id: int) -> tuple[list[CandidateInput], list[Assessment]]:
    """One CandidateInput per application of the job whose assessment is done."""
    assessments = db.scalars(
        select(Assessment)
        .join(Application, Application.id == Assessment.application_id)
        .where(Application.job_id == job_id, Assessment.status == AssessmentStatus.done)
        .order_by(Assessment.application_id)
    ).all()
    inputs = []
    for assessment in assessments:
        scores = db.scalars(
            select(DimensionScore)
            .where(DimensionScore.application_id == assessment.application_id)
            .order_by(DimensionScore.id)
        ).all()
        dimensions = [
            DimInput(s.dimension, s.name, s.weight, s.level, s.confidence, s.must_have)
            for s in scores
        ]
        fit_adjusted, coverage = assessment.fit_adjusted, assessment.coverage
        if fit_adjusted is None or coverage is None:
            # Assessments made before these columns existed: derive them from the stored levels.
            derived_fit, derived_coverage = summarise(dimensions)
            fit_adjusted = derived_fit if fit_adjusted is None else fit_adjusted
            coverage = derived_coverage if coverage is None else coverage
        inputs.append(
            CandidateInput(
                application_id=assessment.application_id,
                fit_adjusted=fit_adjusted,
                coverage=coverage,
                fit=assessment.overall_fit,
                flags=assessment.flags or [],
                dimensions=dimensions,
            )
        )
    return inputs, list(assessments)


def latest_snapshot(db: Session, job_id: int) -> RankingSnapshot | None:
    return db.scalars(
        select(RankingSnapshot)
        .where(RankingSnapshot.job_id == job_id)
        .order_by(RankingSnapshot.id.desc())
    ).first()


def refresh_ranking(
    db: Session, job_id: int, trigger: str, actor: str = "system"
) -> RankingSnapshot | None:
    """Rank the job's assessed candidates and store a new snapshot. The caller commits.

    Returns None when no candidate has a finished assessment."""
    job = db.get(Job, job_id)
    inputs, assessments = build_inputs(db, job_id)
    if job is None or not inputs:
        return None
    items = rank_candidates(inputs, job.shortlist_goal)
    modes = sorted({a.mode for a in assessments if a.mode})
    versions = sorted({a.rubric_version for a in assessments})
    snapshot = RankingSnapshot(
        job_id=job_id,
        rubric_version=versions[-1] if versions else None,
        mode=modes[0] if len(modes) == 1 else ("mixed" if modes else None),
        shortlist_target=job.shortlist_goal,
        trigger=trigger,
        items=items,
        suggested_ids=[i["application_id"] for i in items if i["suggested"]],
        config={**CONFIG, "rubric_versions": versions, "modes": modes},
    )
    db.add(snapshot)
    db.flush()
    db.add(
        AuditLog(
            actor=actor,
            action="ranking_refreshed",
            entity_type="job",
            entity_id=job_id,
            detail={
                "snapshot_id": snapshot.id,
                "trigger": trigger,
                "candidates": len(items),
                "suggested": len(snapshot.suggested_ids),
            },
        )
    )
    return snapshot


def refresh_in_background(
    job_id: int, trigger: str = "on_demand", actor: str = "recruiter"
) -> None:
    """Own session; never raises, so a ranking problem cannot fail an assessment."""
    try:
        with SessionLocal() as db:
            refresh_ranking(db, job_id, trigger, actor)
            db.commit()
    except Exception:
        logger.exception("Ranking refresh failed for job %s", job_id)
