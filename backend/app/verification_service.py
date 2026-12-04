"""Stage 3a: check an application's claims against public sources, before the assessment.

Order for a new application: parse, claims, verification, assessment, re-ranking. This module
runs the verification step. It keeps the status on the application (`Verification`), writes every
outside request to the audit log (domain, path without the query string, status, time) and saves
the verifier results for the assessment to merge.

Modes (settings.verification_mode): "off" checks nothing and the step is "skipped"; "offline" runs
only the checks that need no network; "online" also reads the links the candidate gave and a few
fixed public APIs.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.assessment.claims import extract_claims
from agents.verification.http import HttpClient, ResponseCache, shared_limiter
from agents.verification.runner import count_results, make_context, run_verifiers

from .audit import Actor, record
from .config import settings
from .db import SessionLocal
from .errors import redact_paths
from .models import Application, AuditLog, Verification, VerificationStatus
from .worker import check_deadline

logger = logging.getLogger(__name__)

IN_PROGRESS = (VerificationStatus.pending, VerificationStatus.running)
REQUEST_ACTION = "verification_request"
STARTED_ACTION = "verification_started"


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _audit(db: Session, action: str, application_id: int, actor: Actor | str, **detail) -> None:
    record(db, actor, action, "application", application_id, detail)


def begin_verification(db: Session, application: Application, actor: Actor | str) -> Verification:
    """Create or reset the application's verification as pending. The caller commits.

    A re-verification keeps the previous results until the new run finishes."""
    verification = application.verification
    if verification is None:
        verification = Verification(application_id=application.id)
        db.add(verification)
        application.verification = verification
    verification.status = VerificationStatus.pending
    verification.mode = settings.verification_mode
    verification.started_at = None
    verification.finished_at = None
    verification.error = None
    _audit(db, STARTED_ACTION, application.id, actor, mode=settings.verification_mode)
    return verification


def _http_client() -> HttpClient:
    return HttpClient(
        cache=ResponseCache(settings.http_cache_dir),
        limiter=shared_limiter(settings.http_rate_interval),
        resolve_hosts=settings.verification_resolve_hosts,
    )


def run_verification(application_id: int) -> bool:
    """Run the verification with its own session. Returns False if there is nothing to run; raises
    if the run fails (the queue tries again, and calls `fail_verification` when it gives up)."""
    with SessionLocal() as db:
        application = db.get(Application, application_id)
        verification = application.verification if application else None
        if verification is None:
            logger.error("Verification requested for application %s without a row", application_id)
            return False
        verification.status = VerificationStatus.running
        verification.started_at = _now()
        db.commit()
        mode = verification.mode or settings.verification_mode
        try:
            if mode == "off":
                verification.status = VerificationStatus.skipped
                verification.counts = {}
                verification.results = {}
                _audit(db, "verification_skipped", application_id, "system", mode=mode)
            else:
                _verify(db, application, verification, mode)
            verification.finished_at = _now()
        except BaseException:
            db.rollback()
            raise
        db.commit()
        return True


def fail_verification(application_id: int, error: str) -> None:
    """Record that the verification failed for good."""
    with SessionLocal() as db:
        verification = db.scalars(
            select(Verification).where(Verification.application_id == application_id)
        ).first()
        if verification is None:
            return
        verification.status = VerificationStatus.failed
        verification.finished_at = _now()
        verification.error = error = redact_paths(error)
        _audit(db, "verification_failed", application_id, "system", error=error)
        db.commit()


def reset_verification(application_id: int) -> None:
    """A failed attempt is queued again: show the verification as waiting."""
    with SessionLocal() as db:
        verification = db.scalars(
            select(Verification).where(Verification.application_id == application_id)
        ).first()
        if verification is not None and verification.status in IN_PROGRESS:
            verification.status = VerificationStatus.pending
            db.commit()


def _identities(application: Application) -> dict[str, str] | None:
    """The accounts M3 resolved from the candidate's links, or None for a profile parsed before
    M3 stored them (the verifiers then read the link claims themselves)."""
    data = application.profile.data if application.profile else None
    found = data.get("identities") if isinstance(data, dict) else None
    if not isinstance(found, dict):
        return None
    return {str(k): str(v) for k, v in found.items() if isinstance(v, str) and v}


def _verify(db: Session, application: Application, verification: Verification, mode: str) -> None:
    claims = extract_claims(application.profile.data, application.profile.links)
    requests = 0
    context = None

    def log_request(entry: dict) -> None:
        nonlocal requests
        requests += 1
        _audit(
            db,
            REQUEST_ACTION,
            application.id,
            "system",
            verifier=context.current_verifier if context else "",
            **entry,
        )

    fetch = None
    if mode == "online":
        http = _http_client()

        def fetch(url, headers=None):
            return http.get(url, headers, on_request=log_request)

    # The candidate's name is used inside the certificate and publication checks to read pages
    # and records. It is never put in a request.
    context = make_context(
        claims,
        candidate_name=application.candidate.name,
        fetch=fetch,
        github_token=settings.github_token,
        identities=_identities(application),
    )

    def progress(*_) -> None:
        db.commit()
        check_deadline()

    results = run_verifiers(claims, context, mode, on_progress=progress)
    verification.results = {
        claim_id: [item.to_dict() for item in items] for claim_id, items in results.items()
    }
    verification.counts = count_results(results)
    verification.status = VerificationStatus.done
    _audit(
        db,
        "verification_completed",
        application.id,
        "system",
        mode=mode,
        requests=requests,
        **verification.counts,
    )


def request_log(db: Session, application_id: int) -> list[dict]:
    """The outside requests of the latest verification run, oldest first."""
    last_start = db.scalar(
        select(AuditLog.id)
        .where(
            AuditLog.entity_type == "application",
            AuditLog.entity_id == application_id,
            AuditLog.action == STARTED_ACTION,
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    rows = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.entity_type == "application",
            AuditLog.entity_id == application_id,
            AuditLog.action == REQUEST_ACTION,
            AuditLog.id > (last_start or 0),
        )
        .order_by(AuditLog.id)
    ).all()
    return [{**row.detail, "at": row.created_at} for row in rows]
