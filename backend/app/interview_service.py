"""Stage 5: invitations to interview stages and the tailored interview kits.

A recruiter invites a shortlisted candidate to a stage. That creates the invitation and starts
the kit: a queued `interview_kit` job runs agents/interview/kit.py on the blinded assessment.
A kit can be regenerated, and interviewers can edit it; both add a version, so the version an
interviewer used stays on record.
"""

import secrets
import time

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.assessment.blind import Identity, blind_text
from agents.interview.kit import ClaimRef, KitDimension, KitInput, KitResult, generate_kit

from . import queue_service
from .audit import Actor, as_actor, record
from .config import settings
from .errors import redact_paths
from .models import (
    Application,
    ApplicationStage,
    Assessment,
    DimensionScore,
    EvidenceRecord,
    InterviewInvitation,
    InterviewKit,
    InterviewStage,
    KitStatus,
    QueueKind,
    User,
    Verification,
)
from .routers.public import hash_token
from .routers.rubrics import current_rubric

TO_CHECK = ("unverifiable", "partly_supported")
# Stages from which a candidate can be invited (shortlisted, or already in interviews).
INVITABLE = (
    ApplicationStage.shortlisted,
    ApplicationStage.interview_scheduled,
    ApplicationStage.interviewed,
)
MAX_QUESTION_CHARS = 600


# ---------- kit input ----------
def _identity(application: Application) -> Identity:
    profile = application.profile.data if application.profile else {}
    return Identity.from_profile(
        profile, application.candidate.name, application.candidate.email, application.phone
    )


def build_kit_input(db: Session, application: Application, stage: InterviewStage) -> KitInput:
    """The stage's dimensions with anchors, and the candidate's assessment of each, blinded."""
    rubric = current_rubric(db, application.job_id)
    dims = {d["key"]: d for d in (rubric.dimensions if rubric else [])}
    scores = {
        s.dimension: s
        for s in db.scalars(
            select(DimensionScore).where(DimensionScore.application_id == application.id)
        ).all()
    }
    evidence = {
        e.claim_id: e
        for e in db.scalars(
            select(EvidenceRecord).where(EvidenceRecord.application_id == application.id)
        ).all()
        if e.claim_id
    }
    flags = application.assessment.flags if application.assessment else []
    ownership = {f.get("claim_id") for f in flags or [] if f.get("type") == "ownership_check"}
    identity = _identity(application)

    def ref(row: EvidenceRecord) -> ClaimRef:
        verdict = row.verdict.value
        if row.claim_id in ownership and verdict != "supported":
            verdict = "ownership_check"
        reason = blind_text(row.reason, identity) if row.reason else None
        return ClaimRef(row.claim_id, blind_text(row.claim, identity), verdict, reason)

    out = []
    for key in stage.dimension_keys:
        dim = dims.get(key)
        if dim is None:
            continue
        score = scores.get(key)
        cited = [evidence[c] for c in (score.citations if score else []) if c in evidence]
        to_check = [ref(e) for e in cited if e.verdict.value in TO_CHECK or e.claim_id in ownership]
        checked = {c.id for c in to_check}
        supporting = [ref(e) for e in cited if e.claim_id not in checked]
        level = score.level if score else None
        out.append(
            KitDimension(
                key=key,
                name=dim["name"],
                description=dim.get("description", ""),
                anchors={int(a["level"]): a["description"] for a in dim.get("anchors", [])},
                level=level,
                confidence=score.confidence if score else None,
                must_have_gap=bool(dim.get("must_have")) and (level is None or level <= 1),
                to_check=to_check,
                supporting=supporting,
            )
        )
    return KitInput(
        stage=stage.name,
        job_title=application.job.title,
        duration_minutes=stage.duration_minutes,
        dimensions=out,
    )


# ---------- kits ----------
def latest_kit(db: Session, application_id: int, stage_id: int) -> InterviewKit | None:
    return db.scalars(
        select(InterviewKit)
        .where(InterviewKit.application_id == application_id, InterviewKit.stage_id == stage_id)
        .order_by(InterviewKit.version.desc())
    ).first()


def _next_version(db: Session, application_id: int, stage_id: int) -> int:
    current = db.scalar(
        select(func.max(InterviewKit.version)).where(
            InterviewKit.application_id == application_id, InterviewKit.stage_id == stage_id
        )
    )
    return (current or 0) + 1


def start_kit(
    db: Session, application: Application, stage: InterviewStage, actor, reason: str
) -> InterviewKit:
    """Add a new kit version in "generating" and queue the job that fills it. The caller commits
    and wakes the workers."""
    who = as_actor(actor)
    kit = InterviewKit(
        application_id=application.id,
        stage_id=stage.id,
        version=_next_version(db, application.id, stage.id),
        status=KitStatus.generating,
        dimensions=[],
        notes=[],
        dropped=[],
        created_by=who.name,
    )
    db.add(kit)
    db.flush()
    queue_service.enqueue(db, QueueKind.interview_kit, kit.id)
    record(
        db,
        who,
        "interview_kit_requested",
        "application",
        application.id,
        {"kit_id": kit.id, "stage_id": stage.id, "version": kit.version, "reason": reason},
    )
    return kit


def finish_kit(db: Session, kit: InterviewKit, result: KitResult, seconds: float) -> None:
    kit.dimensions = result.dimensions
    kit.notes = result.notes
    kit.dropped = result.dropped
    kit.source = result.source
    kit.model = settings.llm_model if result.source == "llm" else None
    kit.status = KitStatus.ready
    kit.seconds = round(seconds, 1)
    kit.finished_at = queue_service.utcnow()
    record(
        db,
        "system",
        "interview_kit_generated",
        "application",
        kit.application_id,
        {
            "kit_id": kit.id,
            "stage_id": kit.stage_id,
            "version": kit.version,
            "source": result.source,
            "questions": sum(len(d["questions"]) for d in result.dimensions),
            "dropped": len(result.dropped),
            "seconds": kit.seconds,
        },
    )


def note_sources(db: Session, kit: InterviewKit) -> None:
    """Remember which assessment and verification the kit is about to be written from."""
    assessment = db.scalars(
        select(Assessment).where(Assessment.application_id == kit.application_id)
    ).first()
    verification = db.scalars(
        select(Verification).where(Verification.application_id == kit.application_id)
    ).first()
    kit.assessment_id = assessment.id if assessment else None
    kit.assessment_at = assessment.finished_at if assessment else None
    kit.verification_at = verification.finished_at if verification else None


def kit_is_stale(db: Session, kit: InterviewKit) -> bool:
    """True if the candidate was re-assessed or re-verified after the kit was built. A kit that
    predates this record (no assessment id) is not marked."""
    if kit.assessment_id is None:
        return False
    assessment = db.get(Assessment, kit.assessment_id)
    verification = db.scalars(
        select(Verification).where(Verification.application_id == kit.application_id)
    ).first()
    now_assessed = assessment.finished_at if assessment else None
    now_verified = verification.finished_at if verification else None
    return now_assessed != kit.assessment_at or now_verified != kit.verification_at


def run_kit(db: Session, kit_id: int) -> InterviewKit | None:
    """Generate the kit's questions (the model call happens here) and store them."""
    kit = db.get(InterviewKit, kit_id)
    if kit is None:
        return None
    application = db.get(Application, kit.application_id)
    stage = db.get(InterviewStage, kit.stage_id)
    data = build_kit_input(db, application, stage)
    note_sources(db, kit)
    db.commit()  # no transaction held open during the model call
    started = time.perf_counter()
    result = generate_kit(data)
    kit = db.get(InterviewKit, kit_id)
    finish_kit(db, kit, result, time.perf_counter() - started)
    db.commit()
    return kit


def fail_kit(db: Session, kit_id: int, error: str) -> None:
    kit = db.get(InterviewKit, kit_id)
    if kit is None:
        return
    kit.status = KitStatus.failed
    kit.error = error = redact_paths(error)
    kit.finished_at = queue_service.utcnow()
    record(
        db,
        "system",
        "interview_kit_failed",
        "application",
        kit.application_id,
        {"kit_id": kit.id, "version": kit.version, "error": error},
    )
    db.commit()


def edit_kit(db: Session, kit: InterviewKit, dimensions: list[dict], user: User) -> InterviewKit:
    """Save an interviewer's edit as a new version. Only the question fields can change; the
    dimensions and anchors stay those of the stage."""
    by_key = {d["key"]: d for d in kit.dimensions}
    out = []
    for dim in kit.dimensions:
        edited = next((d for d in dimensions if d.get("key") == dim["key"]), None)
        questions = dim["questions"] if edited is None else edited.get("questions") or []
        clean = []
        for i, q in enumerate(questions, start=1):
            text = str(q.get("text") or "").strip()[:MAX_QUESTION_CHARS]
            if not text:
                continue
            clean.append(
                {
                    "id": f"{dim['key']}-q{i}",
                    "text": text,
                    "purpose": q.get("purpose")
                    if q.get("purpose") in ("verify a claim", "probe depth", "fill a gap")
                    else "probe depth",
                    "claim_id": q.get("claim_id") or None,
                    "claim_text": q.get("claim_text") or None,
                    "strong_answer": str(q.get("strong_answer") or "").strip()[:MAX_QUESTION_CHARS],
                    "source": q.get("source") if q.get("text") == _original(dim, q) else "edited",
                }
            )
        out.append({**by_key[dim["key"]], "questions": clean})
    new = InterviewKit(
        application_id=kit.application_id,
        stage_id=kit.stage_id,
        version=_next_version(db, kit.application_id, kit.stage_id),
        status=KitStatus.ready,
        source="edited",
        dimensions=out,
        notes=[*kit.notes, f"Edited by {user.full_name} from version {kit.version}"],
        dropped=kit.dropped,
        model=kit.model,
        created_by=user.full_name,
        finished_at=queue_service.utcnow(),
        assessment_id=kit.assessment_id,
        assessment_at=kit.assessment_at,
        verification_at=kit.verification_at,
    )
    db.add(new)
    db.flush()
    record(
        db,
        user,
        "interview_kit_edited",
        "application",
        kit.application_id,
        {"kit_id": new.id, "stage_id": kit.stage_id, "version": new.version, "from": kit.version},
    )
    return new


def _original(dim: dict, question: dict) -> str | None:
    for q in dim["questions"]:
        if q.get("id") == question.get("id"):
            return q.get("text")
    return None


def kit_out(
    kit: InterviewKit | None, job_status: dict | None = None, stale: bool = False
) -> dict | None:
    if kit is None:
        return None
    return {
        "stale": stale,
        "id": kit.id,
        "application_id": kit.application_id,
        "stage_id": kit.stage_id,
        "version": kit.version,
        "status": kit.status.value,
        "source": kit.source,
        "model": kit.model,
        "seconds": kit.seconds,
        "dimensions": kit.dimensions,
        "notes": kit.notes,
        "dropped": kit.dropped,
        "error": kit.error,
        "created_by": kit.created_by,
        "created_at": kit.created_at,
        "finished_at": kit.finished_at,
        **(job_status or {}),
    }


# ---------- invitations ----------
def invitation_for(db: Session, application_id: int, stage_id: int) -> InterviewInvitation | None:
    return db.scalars(
        select(InterviewInvitation).where(
            InterviewInvitation.application_id == application_id,
            InterviewInvitation.stage_id == stage_id,
        )
    ).first()


def new_link_token(invitation: InterviewInvitation) -> str:
    """A fresh status link for the invitation message. Only its hash is stored; an earlier
    message's link stops working, the candidate's original status link keeps working."""
    token = secrets.token_urlsafe(24)
    invitation.token_hash = hash_token(token)
    return token


def invitation_message(job_title: str, stage: InterviewStage, link: str) -> str:
    return (
        f"Hello,\n\n"
        f"Thank you for your application for {job_title}. We would like to invite you to the "
        f"next step: a {stage.duration_minutes}-minute interview ({stage.name}).\n\n"
        f"Please choose a time that suits you on your application page:\n{link}\n\n"
        f"The times are shown in your own time zone. You can reschedule once, or cancel, up to "
        f"12 hours before the interview.\n\n"
        f"Kind regards"
    )


def invite(
    db: Session, application: Application, stage: InterviewStage, user: User
) -> tuple[InterviewInvitation, InterviewKit, str]:
    """Invite the candidate to the stage and start their kit. Returns the raw link token.
    Raises HTTPException. The caller commits and wakes the workers."""
    if stage.job_id != application.job_id:
        raise HTTPException(status_code=422, detail="That stage belongs to another job")
    if application.stage not in INVITABLE:
        raise HTTPException(
            status_code=409,
            detail=f"Only a shortlisted candidate can be invited; this one is "
            f"'{application.stage.value}'",
        )
    if invitation_for(db, application.id, stage.id) is not None:
        raise HTTPException(status_code=409, detail="Already invited to this stage")
    invitation = InterviewInvitation(
        application_id=application.id,
        stage_id=stage.id,
        invited_by=user.full_name,
        candidate_reschedules=0,
    )
    token = new_link_token(invitation)
    db.add(invitation)
    db.flush()
    record(
        db,
        user,
        "interview_invited",
        "application",
        application.id,
        {"invitation_id": invitation.id, "stage_id": stage.id, "stage": stage.name},
    )
    kit = start_kit(db, application, stage, Actor.of(user), "invitation")
    return invitation, kit, token
