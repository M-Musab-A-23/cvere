"""What the workers do for each kind of job, and how the workers are set up.

The pipeline is a chain of jobs: parse -> verify -> assess -> rank. Each handler returns the job
that follows it; the worker adds it when it marks the job done (see `worker.py`).

* parse   target: application id. Extracts the text again from the stored file, asks the model for
          the structured profile. Follows with verify when the CV was parsed (fully or partly).
* verify  target: application id. Checks the claims against public sources (no model call).
          Follows with assess when the job has an approved rubric; a verification that failed for
          good still follows, because it must not stop the assessment.
* assess  target: application id. Runs the section agents. Follows with rank.
* rank    target: job id. Stores a new ranking snapshot (no model call).
* rubric  target: rubric id. Generates the draft rubric.
* interview_kit  target: interview kit id. Writes the tailored interview questions (M7).
* expire_offers  target: 0. Expires the offers past their deadline (M8); added once a day by the
          "other" worker.
* retention_sweep  target: 0. Removes the personal data that is past its retention period
          (retention_service.py); added once a day by the "other" worker, or by an admin. The
          payload may hold the admin as "actor" and "dry_run": true.
"""

from agents.parsing.extract import extract_document
from agents.parsing.schema import Profile as ProfileSchema
from agents.parsing.structure import structure_profile_detailed
from agents.rubric.generate import generate_rubric

from . import (
    assessment_service,
    interview_service,
    parse_service,
    queue_service,
    verification_service,
)
from .db import SessionLocal
from .errors import redact_paths
from .models import (
    Application,
    Assessment,
    AssessmentStatus,
    AuditLog,
    InterviewKit,
    Job,
    KitStatus,
    Profile,
    QueueKind,
    Rubric,
    RubricSource,
    RubricStatus,
)
from .ranking_service import refresh_ranking
from .routers.rubrics import current_rubric
from .worker import (
    Followup,
    Handler,
    JobCancelled,
    JobContext,
    JobRunner,
    check_deadline,
    recover_jobs,
)

RANK_ON_ASSESSMENT = {"trigger": "assessment_completed", "actor": "system"}


# ---------- parse ----------
def _parse(ctx: JobContext):
    with SessionLocal() as db:
        application = db.get(Application, ctx.target_id)
        if application is None or application.anonymised_at is not None:
            raise JobCancelled("The application no longer exists")
        cv_path = application.cv_path
    try:
        document = extract_document(cv_path)
    except Exception as exc:
        # A file that cannot be read will not be readable on a second try: fail at once.
        with SessionLocal() as db:
            parse_service.finish_parse(
                db, ctx.target_id, ProfileSchema(), "", "failed", f"{type(exc).__name__}: {exc}"
            )
        return None
    check_deadline()
    uris = [annotation.uri for annotation in document.annotations]
    # The whole document goes in, not only its text: the security layer needs the layout (span
    # colours, sizes, background rectangles, images, page sizes) to tell hidden text from visible
    # text, and only the resulting clean_text may reach the model. The same result carries the
    # quarantine and the flags, so they are stored exactly as the model step saw them.
    result = structure_profile_detailed(document.text, uris, document)
    status, error = ("partial", result.error) if result.error else ("parsed", None)
    with SessionLocal() as db:
        parse_service.finish_parse(
            db,
            ctx.target_id,
            result.profile,
            document.text,
            status,
            error,
            quality=result.quality(),
            clean_text=result.clean_text,
            quarantine=result.quarantine,
            flags=[flag.model_dump() for flag in result.flags],
        )
    return Followup(QueueKind.verify, ctx.target_id)


def _parse_failed(ctx: JobContext, error: str):
    with SessionLocal() as db:
        parse_service.fail_parse(db, ctx.target_id, error)


def _parse_reset(ctx: JobContext):
    """A failed parse is run again: show it as pending."""
    with SessionLocal() as db:
        profile = db.query(Profile).filter_by(application_id=ctx.target_id).first()
        if profile is not None:
            profile.data = {**profile.data, "parse_status": "pending", "parse_error": None}
            db.commit()


# ---------- rubric ----------
def _rubric(ctx: JobContext):
    with SessionLocal() as db:
        rubric = db.get(Rubric, ctx.target_id)
        job = db.get(Job, rubric.job_id) if rubric else None
        if rubric is None or job is None:
            raise JobCancelled("The rubric no longer exists")
        title, description = job.title, job.description
    draft = generate_rubric(title, description)
    with SessionLocal() as db:
        rubric = db.get(Rubric, ctx.target_id)
        rubric.dimensions = [d.model_dump() for d in draft.dimensions]
        rubric.notes = draft.notes
        rubric.warnings = draft.warnings
        rubric.source = RubricSource(draft.source)
        rubric.status = RubricStatus.draft
        db.add(
            AuditLog(
                actor="system",
                action="rubric_generated",
                entity_type="rubric",
                entity_id=rubric.id,
                detail={
                    "rubric_id": rubric.id,
                    "version": rubric.version,
                    "source": draft.source,
                    "is_sparse_posting": draft.is_sparse_posting,
                    "clarification_count": len(draft.clarification_requests),
                    "trace": [entry.model_dump() for entry in draft.trace],
                },
            )
        )
        db.commit()


def _rubric_reset(ctx: JobContext):
    """A failed rubric is generated again: show it as generating."""
    with SessionLocal() as db:
        rubric = db.get(Rubric, ctx.target_id)
        if rubric is not None:
            rubric.status = RubricStatus.generating
            rubric.error = None
            db.commit()


def _rubric_failed(ctx: JobContext, error: str):
    with SessionLocal() as db:
        rubric = db.get(Rubric, ctx.target_id)
        if rubric is None:
            return
        rubric.status = RubricStatus.failed
        rubric.error = error = redact_paths(error)
        db.add(
            AuditLog(
                actor="system",
                action="rubric_generation_failed",
                entity_type="rubric",
                entity_id=rubric.id,
                detail={"rubric_id": rubric.id, "version": rubric.version, "error": error},
            )
        )
        db.commit()


# ---------- verify ----------
def _verify(ctx: JobContext):
    with SessionLocal() as db:
        application = db.get(Application, ctx.target_id)
        if application is None or application.anonymised_at is not None:
            raise JobCancelled("The application no longer exists")
        verification = application.verification
        if verification is None or verification.status not in verification_service.IN_PROGRESS:
            verification_service.begin_verification(db, application, "system")
            db.commit()
    verification_service.run_verification(ctx.target_id)
    return _assess_followup(ctx.target_id)


def _verify_failed(ctx: JobContext, error: str):
    verification_service.fail_verification(ctx.target_id, error)
    return _assess_followup(ctx.target_id)


def _assess_followup(application_id: int):
    """Assess after verifying, if the job has an approved rubric."""
    with SessionLocal() as db:
        application = db.get(Application, application_id)
        if application is None or current_rubric(db, application.job_id) is None:
            return None
    return Followup(QueueKind.assess, application_id)


# ---------- assess ----------
def _assess(ctx: JobContext):
    with SessionLocal() as db:
        application = db.get(Application, ctx.target_id)
        if application is None or application.anonymised_at is not None:
            raise JobCancelled("The application no longer exists")
        assessment = application.assessment
        if assessment is None or assessment.status not in assessment_service.IN_PROGRESS:
            rubric = current_rubric(db, application.job_id)
            if rubric is None:
                raise JobCancelled("The job has no approved rubric")
            assessment_service.begin_assessment(db, application, rubric, "system")
            db.commit()
        job_id = application.job_id
    if not assessment_service.run_assessment(ctx.target_id):
        raise JobCancelled("The assessment has no row to run")
    return Followup(QueueKind.rank, job_id, dict(RANK_ON_ASSESSMENT))


def _assess_failed(ctx: JobContext, error: str):
    assessment_service.fail_assessment(ctx.target_id, error)


# ---------- rank ----------
def _rank(ctx: JobContext):
    started = queue_service.utcnow()
    with SessionLocal() as db:
        refresh_ranking(
            db,
            ctx.target_id,
            ctx.payload.get("trigger", "on_demand"),
            ctx.payload.get("actor", "system"),
        )
        db.commit()
    # Because a job that is running blocks a new one for the same job, an assessment that finished
    # while this ranking was being made would otherwise be missing from every ranking.
    with SessionLocal() as db:
        newer = (
            db.query(Assessment.id)
            .join(Application, Application.id == Assessment.application_id)
            .filter(
                Application.job_id == ctx.target_id,
                Assessment.status == AssessmentStatus.done,
                Assessment.finished_at >= started,
            )
            .first()
        )
    if newer is not None:
        return Followup(QueueKind.rank, ctx.target_id, dict(RANK_ON_ASSESSMENT))
    return None


def _rank_failed(ctx: JobContext, error: str):
    return None  # a ranking problem is logged by the worker and never fails an assessment


# ---------- interview kit ----------
def _interview_kit(ctx: JobContext):
    with SessionLocal() as db:
        if interview_service.run_kit(db, ctx.target_id) is None:
            raise JobCancelled("The interview kit no longer exists")


def _interview_kit_failed(ctx: JobContext, error: str):
    with SessionLocal() as db:
        interview_service.fail_kit(db, ctx.target_id, error)


def _interview_kit_reset(ctx: JobContext):
    with SessionLocal() as db:
        kit = db.get(InterviewKit, ctx.target_id)
        if kit is not None:
            kit.status = KitStatus.generating
            kit.error = None
            db.commit()


# ---------- offer deadlines ----------
def _expire_offers(ctx: JobContext):
    from . import offer_service

    with SessionLocal() as db:
        offer_service.expire_due(db)
        db.commit()


# ---------- data retention ----------
def _retention_sweep(ctx: JobContext):
    from . import retention_service

    with SessionLocal() as db:
        retention_service.sweep(
            db, ctx.payload.get("actor"), dry_run=bool(ctx.payload.get("dry_run"))
        )
        db.commit()


def _daily_jobs(db, now) -> None:
    queue_service.schedule_daily(db, QueueKind.expire_offers, now)
    queue_service.schedule_daily(db, QueueKind.retention_sweep, now)


HANDLERS = {
    QueueKind.parse: Handler(run=_parse, fail=_parse_failed, reset=_parse_reset),
    QueueKind.rubric: Handler(run=_rubric, fail=_rubric_failed, reset=_rubric_reset),
    QueueKind.verify: Handler(
        run=_verify,
        fail=_verify_failed,
        reset=lambda ctx: verification_service.reset_verification(ctx.target_id),
    ),
    QueueKind.assess: Handler(
        run=_assess,
        fail=_assess_failed,
        reset=lambda ctx: assessment_service.reset_assessment(ctx.target_id),
    ),
    QueueKind.rank: Handler(run=_rank, fail=_rank_failed),
    QueueKind.interview_kit: Handler(
        run=_interview_kit, fail=_interview_kit_failed, reset=_interview_kit_reset
    ),
    QueueKind.expire_offers: Handler(run=_expire_offers),
    QueueKind.retention_sweep: Handler(run=_retention_sweep),
}


def build_runners() -> list[JobRunner]:
    """The two workers. Only the model lane makes model calls and it is a single worker, so they
    never overlap; verification and ranking never call the model and run beside it."""
    return [
        JobRunner(queue_service.MODEL_LANE, HANDLERS, name="model"),
        JobRunner(queue_service.OTHER_LANE, HANDLERS, name="other", periodic=_daily_jobs),
    ]


def recover() -> dict[str, int]:
    """Start-up recovery: see `worker.recover_jobs`."""
    return recover_jobs(HANDLERS)
