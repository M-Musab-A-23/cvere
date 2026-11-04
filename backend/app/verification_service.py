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

from .config import settings
from .db import SessionLocal
from .models import Application, AuditLog, Verification, VerificationStatus

logger = logging.getLogger(__name__)

IN_PROGRESS = (VerificationStatus.pending, VerificationStatus.running)
REQUEST_ACTION = "verification_request"
STARTED_ACTION = "verification_started"


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _audit(db: Session, action: str, application_id: int, actor: str, **detail) -> None:
    db.add(
        AuditLog(
            actor=actor,
            action=action,
            entity_type="application",
            entity_id=application_id,
            detail=detail,
        )
    )


def begin_verification(db: Session, application: Application, actor: str) -> Verification:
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


def run_verification(application_id: int) -> None:
    """Run the verification with its own session; never raises."""
    with SessionLocal() as db:
        application = db.get(Application, application_id)
        verification = application.verification if application else None
        if verification is None:
            logger.error("Verification requested for application %s without a row", application_id)
            return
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
        except Exception as exc:
            logger.exception("Verification failed")
            db.rollback()
            verification = db.scalars(
                select(Verification).where(Verification.application_id == application_id)
            ).one()
            verification.status = VerificationStatus.failed
            verification.finished_at = _now()
            verification.error = f"{type(exc).__name__}: {exc}"
            _audit(db, "verification_failed", application_id, "system", error=verification.error)
        db.commit()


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
    )
    results = run_verifiers(claims, context, mode, on_progress=lambda *_: db.commit())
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
