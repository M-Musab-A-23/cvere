"""Stage 2: storing the result of parsing a CV."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.parsing.links import merge_links
from agents.parsing.schema import Link
from agents.parsing.schema import Profile as ProfileSchema

from .errors import redact_paths
from .models import Application, AuditLog, Profile

PARSED_STATUSES = ("parsed", "partial")


def finish_parse(
    db: Session,
    application_id: int,
    profile: ProfileSchema,
    raw_text: str,
    status: str,
    error: str | None,
    quality: dict | None = None,
    clean_text: str | None = None,
    quarantine: list | None = None,
    flags: list | None = None,
) -> None:
    row = db.scalars(select(Profile).where(Profile.application_id == application_id)).one()
    form_links = [Link(**link) for link in db.get(Application, application_id).form_links]
    profile.links = merge_links(form_links, profile.links)
    quality = {**(quality or {}), "links": len(profile.links)}
    flag_types = sorted(
        {
            (f.get("type") if isinstance(f, dict) else getattr(f, "type", None))
            for f in (flags or [])
            if (f.get("type") if isinstance(f, dict) else getattr(f, "type", None))
        }
    )
    row.data = {
        **profile.model_dump(),
        "raw_text": raw_text,
        "clean_text": raw_text if clean_text is None else clean_text,
        "quarantine": list(quarantine or []),
        "parse_flags": list(flags or []),
        "parse_status": status,
        "parse_error": redact_paths(error),
        "parse_quality": quality,
    }
    row.links = [link.model_dump() for link in profile.links]
    if status == "parsed":
        db.add(
            AuditLog(
                actor="system",
                action="cv_parsed",
                entity_type="application",
                entity_id=application_id,
                detail={
                    "flag_count": len(flags or []),
                    "flag_types": flag_types,
                },
            )
        )
    else:
        db.add(
            AuditLog(
                actor="system",
                action="cv_parse_failed",
                entity_type="application",
                entity_id=application_id,
                detail={"error": error, "parse_status": status},
            )
        )
    db.commit()


def fail_parse(db: Session, application_id: int, error: str) -> None:
    """Record that parsing failed for good, keeping the raw text if there is a profile row."""
    profile = db.scalars(select(Profile).where(Profile.application_id == application_id)).first()
    if profile is None:
        return
    profile.data = {**profile.data, "parse_status": "failed", "parse_error": error}
    db.add(
        AuditLog(
            actor="system",
            action="cv_parse_failed",
            entity_type="application",
            entity_id=application_id,
            detail={"error": error, "parse_status": "failed"},
        )
    )
    db.commit()
