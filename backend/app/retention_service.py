"""Data retention and the candidate's data rights (docs/privacy.md).

Retention. A daily `retention_sweep` job (the "other" lane, no model) finds the applications of
jobs that closed more than `RETENTION_DAYS_AFTER_CLOSE` days ago (180 by default) and anonymises
each one, unless the candidate was hired: a hired candidate's application is kept until an admin
archives it. A dry run lists what would be removed and changes nothing.

Anonymising an application (`anonymise`) removes what identifies the candidate and keeps what the
fairness statistics and accountability need:

removed  the CV file and the offer letter files; the name, email, phone and links (replaced with
         "[removed]"); the parsed profile and the CV text; the text of the claims and of the
         verification evidence; the free text written about the candidate (score rationales,
         interview kit questions, scorecard notes and summaries, internal notes, the decision
         brief, the candidate's own review message); the demographic answers (deleted); the status
         links (they stop working).
kept     the stage, the assessment numbers (levels, confidence, fit, coverage, flag types), the
         verification verdicts, the interview levels and recommendations, every decision with its
         reason and who made it, the offer terms, the approved feedback, and the audit entries,
         with staff names and emails as they were and candidate identifiers scrubbed from them.

A candidate who shared an email address across several applications keeps their other
applications: the anonymised one is moved to a placeholder candidate.

Candidate rights, through the status link: `export` (a JSON copy of what is stored about the
application, without internal notes, other candidates, interviewer identities and scores) and
`delete_by_candidate` (before a final decision the application is withdrawn and then anonymised;
after it, it is anonymised and the decision stays).
"""

import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import auth, queue_service
from .audit import CANDIDATE, SYSTEM, Actor, record
from .config import settings
from .fairness import self_id
from .models import (
    Application,
    ApplicationStage,
    AuditLog,
    Candidate,
    CandidateFeedback,
    Decision,
    DimensionScore,
    EvidenceRecord,
    InterviewBooking,
    InterviewInvitation,
    InterviewKit,
    Job,
    JobStatus,
    Note,
    Offer,
    OfferStatus,
    QueueJob,
    QueueKind,
    QueueStatus,
    ReviewRequest,
    Scorecard,
    ShortlistDecision,
)
from .ranking_service import reference

PLACEHOLDER = "[removed]"
REASONS = ("retention", "candidate", "archived")
SWEEP_ACTION = "retention_sweep"

# Before one of these the candidate's "Delete my application" withdraws the application.
FINAL_STAGES = (
    ApplicationStage.rejected,
    ApplicationStage.decided,
    ApplicationStage.offered,
    ApplicationStage.hired,
    ApplicationStage.offer_declined,
)
# Work on the application that is pointless once it is withdrawn.
APPLICATION_JOBS = (QueueKind.parse, QueueKind.verify, QueueKind.assess)

# In the free-form JSON kept about an application (audit details, the decision packet, the kit,
# scorecard ratings, verification results), the values under these keys are text about the
# candidate or taken from their CV, and are removed whatever they say.
FREE_TEXT_KEYS = frozenset(
    {
        "brief",
        "claim",
        "claim_text",
        "detail",
        "email",
        "evidence",
        "message",
        "notes",
        "path",
        "phone",
        "query",
        "snippet",
        "strong_answer",
        "summary",
        "text",
        "url",
        "candidate_name",
    }
)
# Values under these keys are categories and ids the statistics need; they are never scrubbed.
STRUCTURAL_KEYS = frozenset(
    {
        "claim_id",
        "dimension",
        "dimension_key",
        "from_stage",
        "id",
        "key",
        "kind",
        "level",
        "mode",
        "outcome",
        "purpose",
        "recommendation",
        "source",
        "stage",
        "status",
        "to_stage",
        "type",
        "verdict",
        "verifier",
    }
)
MIN_NEEDLE = 3


def now() -> datetime:
    return auth.now()


def retention_days() -> int:
    return int(settings.retention_days_after_close)


# ---------- scrubbing ----------
def _needles(application: Application) -> list[str]:
    """Strings that identify this candidate: their name, email, phone and links, and the account
    name in each link (a GitHub user name, say). Any text containing one is removed."""
    candidate = application.candidate
    profile = application.profile.data if application.profile else {}
    values = [candidate.name, candidate.email, application.phone]
    values += [profile.get("name"), profile.get("email"), profile.get("phone")]
    links = list(application.form_links or [])
    links += list(application.profile.links or []) if application.profile else []
    links += list(profile.get("links") or [])
    for link in links:
        url = link.get("url") if isinstance(link, dict) else link
        if not url:
            continue
        values.append(url)
        parts = urlsplit(url if "//" in url else f"//{url}")
        segments = [s for s in parts.path.split("/") if s]
        if segments:
            values.append(f"{parts.netloc}/{segments[0]}")
            values.append(segments[0])
    found = set()
    for value in values:
        text = (value or "").strip().lower()
        if len(text) >= MIN_NEEDLE and text != PLACEHOLDER.lower():
            found.add(text)
            if "@" in text:
                found.add(text.split("@")[0])  # the mailbox name on its own
    return sorted(found, key=len, reverse=True)


def _blank(value):
    if isinstance(value, str):
        return PLACEHOLDER if value else value
    if isinstance(value, (list, dict)):
        return type(value)()
    return value


def scrub(value, needles: list[str], key: str | None = None):
    """A copy of `value` (JSON) with the candidate's free text removed and every string that
    contains one of `needles` replaced with the placeholder. Structural keys are left alone."""
    if key in STRUCTURAL_KEYS:
        return value
    if key in FREE_TEXT_KEYS:
        return _blank(value)
    if isinstance(value, dict):
        return {k: scrub(v, needles, k) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v, needles) for v in value]
    if isinstance(value, str):
        lowered = value.lower()
        return PLACEHOLDER if any(n in lowered for n in needles) else value
    return value


def _scrub_text(value: str | None, needles: list[str]) -> str | None:
    return None if value is None else scrub(value, needles)


# ---------- files ----------
def _inside(path_text: str | None, root: str) -> Path | None:
    """The file, if it exists and is inside `root`; never a path outside it."""
    if not path_text or path_text == PLACEHOLDER:
        return None
    path = Path(path_text).resolve()
    if Path(root).resolve() not in path.parents or not path.is_file():
        return None
    return path


def _offers(db: Session, application_id: int) -> list[Offer]:
    return list(
        db.scalars(
            select(Offer).where(Offer.application_id == application_id).order_by(Offer.id)
        ).all()
    )


def _files(db: Session, application: Application) -> dict[str, list[Path]]:
    cv = _inside(application.cv_path, settings.upload_dir)
    letters = [_inside(o.letter_path, settings.offer_dir) for o in _offers(db, application.id)]
    return {"cv": [cv] if cv else [], "offer_letters": [p for p in letters if p]}


# ---------- what is due ----------
def cutoff(at: datetime | None = None) -> datetime:
    return (at or now()) - timedelta(days=retention_days())


def due(db: Session, at: datetime | None = None) -> list[Application]:
    """Applications whose personal data the sweep removes now: of a job closed more than the
    retention period ago, not hired, not already anonymised."""
    return list(
        db.scalars(
            select(Application)
            .join(Job, Job.id == Application.job_id)
            .where(
                Job.status == JobStatus.closed,
                Job.closed_at.is_not(None),
                Job.closed_at <= cutoff(at),
                Application.anonymised_at.is_(None),
                Application.stage != ApplicationStage.hired,
            )
            .order_by(Application.id)
        ).all()
    )


def hired_to_archive(db: Session) -> list[Application]:
    """Hired candidates' applications, kept until an admin archives them."""
    return list(
        db.scalars(
            select(Application)
            .where(
                Application.stage == ApplicationStage.hired,
                Application.anonymised_at.is_(None),
            )
            .order_by(Application.id)
        ).all()
    )


def describe(db: Session, application: Application) -> dict:
    """What anonymising this application removes. Names nobody: the reference stands in."""
    files = _files(db, application)
    profile = application.profile
    present = [
        name
        for name, there in (
            ("name", application.candidate.name != PLACEHOLDER),
            ("email", application.candidate.email != PLACEHOLDER),
            ("phone", bool(application.phone) and application.phone != PLACEHOLDER),
            ("links", bool(application.form_links) or bool(profile and profile.links)),
            ("profile text", profile is not None and not profile.data.get("removed")),
        )
        if there
    ]
    job = application.job
    return {
        "application_id": application.id,
        "reference": reference(application.id),
        "job_id": job.id,
        "job_title": job.title,
        "job_closed_at": job.closed_at,
        "stage": application.stage.value,
        "cv_file": bool(files["cv"]),
        "offer_letters": len(files["offer_letters"]),
        "personal_fields": present,
        "demographics": self_id.response_of(db, application.id) is not None,
        "notes": db.scalar(select(func.count()).where(Note.application_id == application.id)),
    }


# ---------- anonymising ----------
def _detach_candidate(db: Session, application: Application) -> None:
    """Give the application a placeholder identity. A candidate row that other applications
    still use is left to them; one only this application used is blanked."""
    candidate = application.candidate
    others = db.scalar(
        select(func.count()).where(
            Application.candidate_id == candidate.id, Application.id != application.id
        )
    )
    if others:
        placeholder = Candidate(name=PLACEHOLDER, email=PLACEHOLDER)
        db.add(placeholder)
        db.flush()
        application.candidate_id = placeholder.id
        application.candidate = placeholder
    else:
        candidate.name = PLACEHOLDER
        candidate.email = PLACEHOLDER


def anonymise(
    db: Session, application: Application, reason: str, actor=SYSTEM, at: datetime | None = None
) -> dict:
    """Remove the application's personal data (see the module docstring). Returns what was
    removed. Does nothing to an application already anonymised. The caller commits."""
    if reason not in REASONS:
        raise ValueError(f"unknown reason {reason!r}")
    if application.anonymised_at is not None:
        return {**describe(db, application), "already": True}
    summary = describe(db, application)
    needles = _needles(application)
    app_id = application.id

    # files
    deleted = 0
    files = _files(db, application)
    for path in [*files["cv"], *files["offer_letters"]]:
        path.unlink(missing_ok=True)
        deleted += 1

    # the submitted fields and the parsed profile
    _detach_candidate(db, application)
    application.cv_path = PLACEHOLDER
    application.phone = PLACEHOLDER if application.phone else None
    application.form_links = [
        {**link, "url": PLACEHOLDER} for link in (application.form_links or [])
    ]
    application.status_token_hash = None
    if application.profile is not None:
        old = application.profile.data or {}
        application.profile.data = {
            "name": PLACEHOLDER,
            "email": PLACEHOLDER,
            "phone": PLACEHOLDER if old.get("phone") else None,
            "links": [],
            "summary": PLACEHOLDER if old.get("summary") else None,
            "education": [],
            "experience": [],
            "projects": [],
            "skills": [],
            "certifications": [],
            "publications": [],
            "raw_text": PLACEHOLDER,
            "parse_status": old.get("parse_status", "failed"),
            "parse_error": None,
            "removed": True,
        }
        application.profile.links = [
            {**link, "url": PLACEHOLDER} if isinstance(link, dict) else PLACEHOLDER
            for link in (application.profile.links or [])
        ]

    # what was taken from the CV, and what was written about the candidate
    for record_ in db.scalars(
        select(EvidenceRecord).where(EvidenceRecord.application_id == app_id)
    ).all():
        record_.claim = PLACEHOLDER
        record_.source_ref = PLACEHOLDER
        record_.reason = PLACEHOLDER if record_.reason else record_.reason
        record_.verifications = scrub(list(record_.verifications or []), needles)
        record_.notes = []
    if application.verification is not None:
        application.verification.results = scrub(dict(application.verification.results), needles)
        application.verification.error = None
    if application.assessment is not None:
        application.assessment.flags = scrub(list(application.assessment.flags or []), needles)
        application.assessment.notes = []
        application.assessment.error = None
    for score in db.scalars(
        select(DimensionScore).where(DimensionScore.application_id == app_id)
    ).all():
        score.rationales = {k: PLACEHOLDER for k in (score.rationales or {})}
        score.notes = []
    for kit in db.scalars(select(InterviewKit).where(InterviewKit.application_id == app_id)).all():
        kit.dimensions = scrub(list(kit.dimensions or []), needles)
        kit.dropped = scrub(list(kit.dropped or []), needles)
        kit.notes = []
        kit.error = None
    for card in db.scalars(select(Scorecard).where(Scorecard.application_id == app_id)).all():
        card.ratings = scrub(dict(card.ratings or {}), needles)
        card.summary = PLACEHOLDER if card.summary else card.summary
        card.lint_warnings = scrub(list(card.lint_warnings or []), needles)
        card.unlock_reason = _scrub_text(card.unlock_reason, needles)
    for decision in db.scalars(select(Decision).where(Decision.application_id == app_id)).all():
        decision.packet = scrub(dict(decision.packet or {}), needles)
        decision.reason = _scrub_text(decision.reason, needles)
        decision.approval_note = _scrub_text(decision.approval_note, needles)
    for row in db.scalars(
        select(ShortlistDecision).where(ShortlistDecision.application_id == app_id)
    ).all():
        row.reason = _scrub_text(row.reason, needles)
    for offer in _offers(db, app_id):
        offer.letter_text = PLACEHOLDER
        offer.letter_path = PLACEHOLDER
        offer.token_hash = None
        offer.withdraw_reason = _scrub_text(offer.withdraw_reason, needles)
    for booking in db.scalars(
        select(InterviewBooking).where(InterviewBooking.application_id == app_id)
    ).all():
        booking.end_reason = _scrub_text(booking.end_reason, needles)
    for invitation in db.scalars(
        select(InterviewInvitation).where(InterviewInvitation.application_id == app_id)
    ).all():
        invitation.token_hash = None
    feedback = db.scalars(
        select(CandidateFeedback).where(CandidateFeedback.application_id == app_id)
    ).first()
    if feedback is not None:
        # phrased from the rubric's anchors, so it is kept unless it names the candidate
        feedback.strengths = [
            {**i, "text": scrub(i.get("text", ""), needles)} for i in feedback.strengths or []
        ]
        feedback.development = [
            {**i, "text": scrub(i.get("text", ""), needles)} for i in feedback.development or []
        ]
    review = db.scalars(select(ReviewRequest).where(ReviewRequest.application_id == app_id)).first()
    if review is not None:
        review.message = PLACEHOLDER if review.message else review.message
        review.response = _scrub_text(review.response, needles)
    for note in db.scalars(select(Note).where(Note.application_id == app_id)).all():
        note.body = PLACEHOLDER
    self_id.remove(db, application)

    # the audit entries stay, without the candidate's identifiers in them
    for entry in db.scalars(
        select(AuditLog).where(AuditLog.entity_type == "application", AuditLog.entity_id == app_id)
    ).all():
        entry.detail = scrub(dict(entry.detail or {}), needles)

    application.anonymised_at = at or now()
    application.anonymised_reason = reason
    record(
        db,
        actor,
        "application_anonymised",
        "application",
        app_id,
        {
            "reason": reason,
            "files_deleted": deleted,
            "demographics_deleted": summary["demographics"],
            "notes_cleared": summary["notes"],
            "personal_fields": summary["personal_fields"],
        },
    )
    db.flush()
    return {**summary, "files_deleted": deleted}


# ---------- the sweep ----------
def preview(db: Session, at: datetime | None = None) -> dict:
    """The dry run: what a sweep now would remove. Changes nothing and writes nothing."""
    at = at or now()
    items = [describe(db, a) for a in due(db, at)]
    return {
        "dry_run": True,
        "retention_days": retention_days(),
        "cutoff": cutoff(at),
        "applications": items,
        "totals": _totals(items),
    }


def _totals(items: list[dict]) -> dict:
    return {
        "applications": len(items),
        "cv_files": sum(1 for i in items if i["cv_file"]),
        "offer_letters": sum(i["offer_letters"] for i in items),
        "demographics": sum(1 for i in items if i["demographics"]),
        "notes": sum(i["notes"] for i in items),
    }


def sweep(db: Session, actor=SYSTEM, dry_run: bool = False, at: datetime | None = None) -> dict:
    """Anonymise every application that is due, or with `dry_run` only list them, and write the
    summary to the audit log. Running it again removes nothing more. The caller commits."""
    at = at or now()
    applications = due(db, at)
    if dry_run:
        items = [describe(db, a) for a in applications]
    else:
        items = [anonymise(db, a, "retention", actor, at) for a in applications]
    summary = {
        "dry_run": dry_run,
        "retention_days": retention_days(),
        "cutoff": cutoff(at).isoformat(),
        **_totals(items),
        "files_deleted": sum(i.get("files_deleted", 0) for i in items),
        "application_ids": [i["application_id"] for i in items],
        "job_ids": sorted({i["job_id"] for i in items}),
    }
    record(db, actor, SWEEP_ACTION, "retention", None, summary)
    return summary


def history(db: Session, limit: int = 30) -> list[dict]:
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.action == SWEEP_ACTION)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": row.id,
            "at": row.created_at,
            "actor": row.actor,
            "actor_email": row.actor_email,
            **{k: row.detail.get(k) for k in ("dry_run", "applications", "files_deleted")},
            "demographics": row.detail.get("demographics", 0),
            "job_ids": row.detail.get("job_ids", []),
        }
        for row in rows
    ]


def next_sweep(db: Session, at: datetime | None = None) -> dict:
    """When the daily sweep runs next: a day after the last one, or at the worker's next check
    when none has run yet (or the day has passed)."""
    at = at or now()
    active = db.scalars(
        select(QueueJob)
        .where(
            QueueJob.kind == QueueKind.retention_sweep,
            QueueJob.status.in_(queue_service.ACTIVE),
        )
        .order_by(QueueJob.id)
    ).first()
    last = db.scalar(
        select(func.max(QueueJob.created_at)).where(
            QueueJob.kind == QueueKind.retention_sweep,
            QueueJob.status.in_((QueueStatus.done, QueueStatus.failed)),
        )
    )
    when = at if last is None else max(at, last + queue_service.DAILY)
    return {
        "at": when,
        "last_run_at": last,
        "pending": active.status.value if active else None,
        "job_id": active.id if active else None,
    }


def policy() -> dict:
    days = retention_days()
    return {
        "retention_days_after_close": days,
        "text": (
            f"The personal data of candidates who were not hired is removed {days} days after "
            "the job closes. A hired candidate's application is kept until an admin archives "
            "it. Anonymised assessment numbers, decisions and audit entries are kept for the "
            "fairness statistics and for accountability."
        ),
    }


# ---------- what the candidate is told ----------
def removal_date(application: Application) -> datetime | None:
    job = application.job
    if job.status != JobStatus.closed or job.closed_at is None:
        return None
    return job.closed_at + timedelta(days=retention_days())


def candidate_notice(application: Application) -> dict:
    """The retention period and the data rights, in plain language, for the status page."""
    days = retention_days()
    hired = application.stage == ApplicationStage.hired
    when = removal_date(application)
    if hired:
        text = (
            "Because you accepted an offer, your application is kept with your employment "
            "records until an administrator archives it."
        )
    elif when is not None:
        text = (
            f"This job has closed. We will remove your personal details, your CV and your "
            f"optional answers on {when:%d %B %Y}, {days} days after the job closed."
        )
    else:
        text = (
            f"We keep your personal details and your CV until {days} days after this job "
            "closes, and then remove them. Anonymised numbers and the decision are kept so "
            "that we can check our process is fair."
        )
    final = application.stage in FINAL_STAGES
    return {
        "retention_days": days,
        "removal_date": when,
        "text": text,
        "can_export": True,
        "can_delete": not hired,
        "delete_effect": None if hired else ("anonymise" if final else "withdraw"),
    }


# ---------- the candidate's rights ----------
EXCLUDED = [
    {
        "what": "Internal notes written by the hiring team",
        "why": "They are working notes for the team's discussion. They are never used to score "
        "you and never sent to the automated system; the decision and the reasons we share "
        "with you are included.",
    },
    {
        "what": "Other candidates",
        "why": "Rankings and comparisons hold other people's data, which we cannot share.",
    },
    {
        "what": "Interviewer identities and scores",
        "why": "Interviewers and the scores they give stay confidential so that they can assess "
        "independently and candidly. The outcome and any feedback approved for you are "
        "included.",
    },
    {
        "what": "Internal assessment scores and the ranking",
        "why": "These numbers compare you with the role's criteria and other applicants and "
        "support the people deciding; they are not a decision. The checks of what your CV "
        "says, and their results, are included.",
    },
    {
        "what": "The CV file itself",
        "why": "You already have it; its size and fingerprint (SHA-256) are listed so you can "
        "see which file we hold. The text we read from it is included.",
    },
]


def _cv_file(application: Application) -> dict:
    path = _inside(application.cv_path, settings.upload_dir)
    if path is None:
        return {"stored": False}
    content = path.read_bytes()
    return {
        "stored": True,
        "size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def _claims(db: Session, application_id: int) -> list[dict]:
    rows = db.scalars(
        select(EvidenceRecord)
        .where(EvidenceRecord.application_id == application_id)
        .order_by(EvidenceRecord.id)
    ).all()
    return [
        {
            "claim_id": r.claim_id,
            "section": r.section,
            "claim": r.claim,
            "from": r.source,
            "source_ref": r.source_ref,
            "verdict": r.verdict.value,
            "reason": r.reason,
            "checked_by": list(r.verified_by or []),
            "checks": [
                {k: v.get(k) for k in ("verifier", "verdict", "reason", "evidence", "checked_at")}
                for v in (r.verifications or [])
                if isinstance(v, dict)
            ],
        }
        for r in rows
    ]


def export(db: Session, application: Application, token: str) -> dict:
    """Everything stored about the application that the candidate may see. The caller audits
    and commits."""
    from .feedback_service import candidate_feedback, feedback_of
    from .offer_service import offer_of
    from .routers.offers import candidate_offer
    from .routers.public import stage_label
    from .routers.reviews import status_review
    from .scheduling_service import booking_out

    stored = dict(application.profile.data) if application.profile else {}
    cv_text = stored.pop("raw_text", None)
    stored.pop("parse_error", None)
    parse_status = stored.pop("parse_status", None)
    verification = application.verification
    bookings = db.scalars(
        select(InterviewBooking)
        .where(InterviewBooking.application_id == application.id)
        .order_by(InterviewBooking.id)
    ).all()
    offer = offer_of(db, application.id)
    answers = self_id.response_of(db, application.id)
    review = db.scalars(
        select(ReviewRequest).where(ReviewRequest.application_id == application.id)
    ).first()
    candidate_offer_out = candidate_offer(offer, token)
    if candidate_offer_out is not None:
        candidate_offer_out.pop("decline_reasons", None)
        candidate_offer_out.pop("can_respond", None)
        candidate_offer_out["decline_reason"] = offer.decline_reason
    return {
        "format": "cvere-application-export",
        "version": 1,
        "generated_at": now(),
        "reference": reference(application.id),
        "application": {
            "job_title": application.job.title,
            "submitted_at": application.created_at,
            "status": stage_label(application),
            "consent": {
                "given": application.consent_given,
                "at": application.consent_at,
                "version": application.consent_version,
            },
        },
        "submitted": {
            "name": application.candidate.name,
            "email": application.candidate.email,
            "phone": application.phone,
            "links": [
                {"url": link.get("url"), "kind": link.get("kind")}
                for link in application.form_links or []
            ],
            "cv_file": _cv_file(application),
        },
        "parsed_profile": {"status": parse_status, **stored},
        "cv_text": cv_text,
        "claims": _claims(db, application.id),
        "verification": None
        if verification is None
        else {
            "status": verification.status.value,
            "mode": verification.mode,
            "finished_at": verification.finished_at,
            "counts": verification.counts,
        },
        "interviews": [
            {
                k: v
                for k, v in booking_out(b, for_candidate=True).items()
                if k in ("stage", "duration_minutes", "status", "starts_at", "ends_at")
            }
            for b in bookings
        ],
        "decisions_shown_to_you": {
            "offer": candidate_offer_out,
            "feedback": candidate_feedback(feedback_of(db, application.id)),
            "review": {
                **status_review(db, application),
                "message": review.message if review else None,
            },
        },
        "self_identification": self_id.answers_out(answers),
        "retention": candidate_notice(application),
        "not_included": EXCLUDED,
    }


def _withdraw(db: Session, application: Application) -> None:
    """Take the application out of the process: cancel its live interviews and its pending work,
    move it to withdrawn and re-rank the job without it."""
    from .scheduling_service import cancel, live_bookings

    for booking in live_bookings(db, application.id):
        cancel(db, booking, CANDIDATE, by_candidate=False, reason="The candidate withdrew")
    for job in db.scalars(
        select(QueueJob).where(
            QueueJob.kind.in_(APPLICATION_JOBS),
            QueueJob.target_id == application.id,
            QueueJob.status == QueueStatus.queued,
        )
    ).all():
        queue_service.mark_cancelled(job, "The candidate withdrew the application")
    before = application.stage
    application.stage = ApplicationStage.withdrawn
    record(
        db,
        CANDIDATE,
        "stage_changed",
        "application",
        application.id,
        {"from_stage": before.value, "to_stage": "withdrawn", "via": "candidate deleted"},
    )
    queue_service.enqueue(db, QueueKind.rank, application.job_id, {"trigger": "withdrawn"})


def delete_by_candidate(db: Session, application: Application) -> dict:
    """The candidate's "Delete my application". The caller commits and wakes the workers."""
    if application.anonymised_at is not None:
        raise HTTPException(status_code=409, detail="This application has already been deleted")
    if application.stage == ApplicationStage.hired:
        raise HTTPException(
            status_code=409,
            detail="You accepted an offer, so this application is kept with your employment "
            "records. Please ask the hiring team; an administrator archives it.",
        )
    from .offer_service import decline, offer_of

    final = application.stage in FINAL_STAGES
    stage = application.stage.value
    if not final:
        _withdraw(db, application)
        outcome = "withdrawn"
    else:
        offer = offer_of(db, application.id)
        if offer is not None and offer.status == OfferStatus.sent:
            decline(db, offer, None)  # an open offer cannot stay open on a deleted application
        outcome = "anonymised"
    record(
        db,
        CANDIDATE,
        "candidate_deleted_application",
        "application",
        application.id,
        {"outcome": outcome, "stage": stage},
    )
    anonymise(db, application, "candidate", CANDIDATE)
    message = (
        "Your application has been withdrawn and your personal data removed."
        if outcome == "withdrawn"
        else "Your personal data has been removed. The decision is kept, without your details, "
        "so that we can account for it and check our process is fair."
    )
    return {"outcome": outcome, "message": message}


def archive_hired(db: Session, application: Application, admin: Actor) -> dict:
    """An admin archives a hired candidate's application: it is anonymised like the others."""
    if application.stage != ApplicationStage.hired:
        raise HTTPException(
            status_code=409,
            detail="Only a hired candidate's application is archived by hand; the others are "
            "removed by the retention sweep",
        )
    if application.anonymised_at is not None:
        raise HTTPException(status_code=409, detail="This application is already archived")
    return anonymise(db, application, "archived", admin)
