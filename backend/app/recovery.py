"""Startup recovery for background jobs that a server stop left unfinished."""

import logging

from sqlalchemy import select

from .db import SessionLocal
from .models import AuditLog, Profile, Rubric, RubricStatus

logger = logging.getLogger(__name__)

INTERRUPTED = "Interrupted by server restart"


def recover_interrupted_jobs() -> None:
    """Mark pending parses and generating rubrics as failed.

    They can only exist if the server stopped mid-task, since each runs in a background task.
    """
    with SessionLocal() as db:
        for profile in db.scalars(select(Profile)).all():
            if profile.data.get("parse_status") != "pending":
                continue
            profile.data = {**profile.data, "parse_status": "failed", "parse_error": INTERRUPTED}
            db.add(
                AuditLog(
                    actor="system",
                    action="cv_parse_failed",
                    entity_type="application",
                    entity_id=profile.application_id,
                    detail={"error": INTERRUPTED, "parse_status": "failed"},
                )
            )
            logger.warning("Application %s parse interrupted", profile.application_id)

        for rubric in db.scalars(select(Rubric).where(Rubric.status == RubricStatus.generating)):
            rubric.status = RubricStatus.failed
            rubric.error = INTERRUPTED
            db.add(
                AuditLog(
                    actor="system",
                    action="rubric_generation_failed",
                    entity_type="rubric",
                    entity_id=rubric.id,
                    detail={
                        "rubric_id": rubric.id,
                        "version": rubric.version,
                        "error": INTERRUPTED,
                    },
                )
            )
            logger.warning("Rubric %s generation interrupted", rubric.id)
        db.commit()
