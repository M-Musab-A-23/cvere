"""Stage 3: run section agents over an application and store the result."""

import logging
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from agents.assessment.assess import assess_profile
from agents.verification.base import VerificationResult

from .audit import Actor, record
from .config import settings
from .db import SessionLocal
from .errors import redact_paths
from .models import (
    Application,
    ApplicationStage,
    Assessment,
    AssessmentStatus,
    DimensionScore,
    EvidenceRecord,
    Rubric,
    SourceType,
    Verdict,
)

logger = logging.getLogger(__name__)

PRODUCED_BY = "assessment"
IN_PROGRESS = (AssessmentStatus.pending, AssessmentStatus.running)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _audit(db: Session, action: str, application_id: int, actor: Actor | str, **detail) -> None:
    record(db, actor, action, "application", application_id, detail)


def begin_assessment(
    db: Session, application: Application, rubric: Rubric, actor: Actor | str
) -> None:
    """Create or reset the application's assessment as pending. The caller commits.

    A re-assessment keeps the previous evidence and scores until the new run finishes.
    """
    assessment = application.assessment
    previous = None
    if assessment is None:
        assessment = Assessment(application_id=application.id, rubric_id=rubric.id)
        db.add(assessment)
    else:
        previous = {"status": assessment.status.value, "overall_fit": assessment.overall_fit}
    assessment.status = AssessmentStatus.pending
    assessment.rubric_id = rubric.id
    assessment.rubric_version = rubric.version
    assessment.model = settings.llm_model
    assessment.mode = settings.assessment_mode
    assessment.started_at = None
    assessment.finished_at = None
    assessment.error = None
    _audit(
        db,
        "assessment_started",
        application.id,
        actor,
        rubric_id=rubric.id,
        rubric_version=rubric.version,
        reassessment=previous is not None,
        **({"previous": previous} if previous else {}),
    )


def _source_ref(claim) -> str:
    """The passage of the CV a claim was read from, as "cv:<start>-<end>" into the parse's clean
    text, when M3 located it and the span was checked; else the claim id, as before."""
    span = claim.meta.get("span")
    return f"cv:{span[0]}-{span[1]}" if span else claim.id


def _store(db: Session, application: Application, assessment: Assessment, result) -> None:
    db.execute(
        delete(EvidenceRecord).where(
            EvidenceRecord.application_id == application.id,
            EvidenceRecord.produced_by == PRODUCED_BY,
        )
    )
    db.execute(delete(DimensionScore).where(DimensionScore.application_id == application.id))

    for claim in result.claims:
        verdict = result.corroboration[claim.id]
        db.add(
            EvidenceRecord(
                application_id=application.id,
                claim=claim.text,
                source_type=SourceType.cv_span,
                source_ref=_source_ref(claim),
                verdict=Verdict(verdict.verdict),
                confidence=verdict.confidence,
                produced_by=PRODUCED_BY,
                claim_id=claim.id,
                section=claim.section,
                source=claim.source,
                reason=verdict.reason,
                verified_by=verdict.verified_by,
                verifications=verdict.verifications,
                refs=claim.refs,
                notes=verdict.notes,
            )
        )
    for outcome in result.aggregate.outcomes:
        db.add(
            DimensionScore(
                application_id=application.id,
                rubric_id=assessment.rubric_id,
                dimension=outcome.dimension_key,
                name=outcome.name,
                weight=outcome.weight,
                must_have=outcome.must_have,
                level=outcome.level,
                confidence=outcome.confidence,
                citations=outcome.cited_claims,
                rationales=outcome.rationales,
                source=outcome.source,
                notes=outcome.notes,
            )
        )

    notes = []
    for section in result.sections:
        if section.source == "fallback":
            notes.append(f"{section.section}: scored by keyword fallback ({section.error})")
        notes.extend(f"{section.section}: {n}" for n in section.notes)
    agg = result.aggregate
    assessment.overall_fit = agg.overall_fit
    assessment.coverage = agg.coverage
    assessment.fit_adjusted = agg.fit_adjusted
    assessment.flags = agg.flags
    assessment.notes = notes


def stored_verifications(application: Application) -> dict[str, list[VerificationResult]]:
    """The verifier results saved for the application, as the assessment merges them."""
    verification = application.verification
    if verification is None:
        return {}
    return {
        claim_id: [VerificationResult.from_dict(item) for item in items]
        for claim_id, items in (verification.results or {}).items()
    }


def run_assessment(application_id: int) -> bool:
    """Run the assessment with its own session. Returns False if there is nothing to run; raises if
    the run fails (the queue tries again, and calls `fail_assessment` when it gives up)."""
    with SessionLocal() as db:
        application = db.get(Application, application_id)
        assessment = application.assessment if application else None
        if assessment is None:
            logger.error("Assessment requested for application %s without a row", application_id)
            return False
        assessment.status = AssessmentStatus.running
        assessment.started_at = _now()
        db.commit()
        try:
            rubric = db.get(Rubric, assessment.rubric_id)
            profile = application.profile.data
            result = assess_profile(
                profile,
                rubric.dimensions,
                links=application.profile.links,
                account_name=application.candidate.name,
                account_email=application.candidate.email,
                phone=application.phone,
                mode=assessment.mode or settings.assessment_mode,
                verifications=stored_verifications(application),
            )
            _store(db, application, assessment, result)
            assessment.status = AssessmentStatus.done
            assessment.finished_at = _now()
            if application.stage == ApplicationStage.applied:
                application.stage = ApplicationStage.screened
            _audit(
                db,
                "assessment_completed",
                application_id,
                "system",
                rubric_version=assessment.rubric_version,
                overall_fit=assessment.overall_fit,
                coverage=assessment.coverage,
                fit_adjusted=assessment.fit_adjusted,
                mode=assessment.mode,
                flags=len(assessment.flags),
            )
        except BaseException:
            db.rollback()
            raise
        db.commit()
        return True


def fail_assessment(application_id: int, error: str) -> None:
    """Record that the assessment failed for good."""
    with SessionLocal() as db:
        assessment = db.scalars(
            select(Assessment).where(Assessment.application_id == application_id)
        ).first()
        if assessment is None:
            return
        assessment.status = AssessmentStatus.failed
        assessment.finished_at = _now()
        assessment.error = error = redact_paths(error)
        _audit(db, "assessment_failed", application_id, "system", error=error)
        db.commit()


def reset_assessment(application_id: int) -> None:
    """A failed attempt is queued again: show the assessment as waiting."""
    with SessionLocal() as db:
        assessment = db.scalars(
            select(Assessment).where(Assessment.application_id == application_id)
        ).first()
        if assessment is not None and assessment.status in IN_PROGRESS:
            assessment.status = AssessmentStatus.pending
            db.commit()
