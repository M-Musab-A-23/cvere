"""The activity log: the audit trail with filters, pages and a CSV export. Admins and recruiters."""

import csv
import io
import json
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .. import auth
from ..audit import record
from ..db import get_db
from ..models import Application, AuditLog, Job, Rubric, User
from ..timeline import describe

router = APIRouter(prefix="/api/activity", tags=["activity"], dependencies=[Depends(auth.staff)])

MAX_PAGE_SIZE = 200
EXPORT_LIMIT = 100_000
CSV_COLUMNS = [
    "time",
    "actor",
    "actor_email",
    "action",
    "description",
    "entity_type",
    "entity_id",
    "job_id",
    "job_title",
    "detail",
]


class Filters:
    """The query parameters both the list and the export take."""

    def __init__(
        self,
        actor_id: int | None = Query(default=None),
        action: str | None = Query(default=None, max_length=100),
        job_id: int | None = Query(default=None),
        date_from: date | None = Query(default=None),
        date_to: date | None = Query(default=None),
    ):
        self.actor_id = actor_id
        self.action = action or None
        self.job_id = job_id
        self.date_from = date_from
        self.date_to = date_to

    def as_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "action": self.action,
            "job_id": self.job_id,
            "date_from": self.date_from.isoformat() if self.date_from else None,
            "date_to": self.date_to.isoformat() if self.date_to else None,
        }

    def where(self) -> list:
        clauses = []
        if self.actor_id is not None:
            clauses.append(AuditLog.actor_user_id == self.actor_id)
        if self.action:
            clauses.append(AuditLog.action == self.action)
        if self.date_from:
            clauses.append(AuditLog.created_at >= datetime.combine(self.date_from, time.min))
        if self.date_to:
            end = datetime.combine(self.date_to + timedelta(days=1), time.min)
            clauses.append(AuditLog.created_at < end)
        if self.job_id is not None:
            applications = select(Application.id).where(Application.job_id == self.job_id)
            rubrics = select(Rubric.id).where(Rubric.job_id == self.job_id)
            clauses.append(
                or_(
                    and_(AuditLog.entity_type == "job", AuditLog.entity_id == self.job_id),
                    and_(
                        AuditLog.entity_type == "application", AuditLog.entity_id.in_(applications)
                    ),
                    and_(AuditLog.entity_type == "rubric", AuditLog.entity_id.in_(rubrics)),
                )
            )
        return clauses


def _jobs_of(db: Session, entries: list[AuditLog]) -> dict[int, tuple[int, str]]:
    """audit entry id -> (job id, title), for entries about a job, an application or a rubric."""
    application_ids = {
        e.entity_id for e in entries if e.entity_type == "application" and e.entity_id
    }
    rubric_ids = {e.entity_id for e in entries if e.entity_type == "rubric" and e.entity_id}
    job_of_application = {}
    if application_ids:
        job_of_application = dict(
            db.execute(
                select(Application.id, Application.job_id).where(
                    Application.id.in_(application_ids)
                )
            ).all()
        )
    job_of_rubric = {}
    if rubric_ids:
        job_of_rubric = dict(
            db.execute(select(Rubric.id, Rubric.job_id).where(Rubric.id.in_(rubric_ids))).all()
        )
    job_ids = {e.entity_id for e in entries if e.entity_type == "job" and e.entity_id}
    job_ids |= set(job_of_application.values()) | set(job_of_rubric.values())
    titles = {}
    if job_ids:
        titles = dict(db.execute(select(Job.id, Job.title).where(Job.id.in_(job_ids))).all())
    result = {}
    for e in entries:
        if e.entity_type == "job":
            job_id = e.entity_id
        elif e.entity_type == "application":
            job_id = job_of_application.get(e.entity_id)
        elif e.entity_type == "rubric":
            job_id = job_of_rubric.get(e.entity_id)
        else:
            job_id = None
        if job_id is not None:
            result[e.id] = (job_id, titles.get(job_id, ""))
    return result


def _row(entry: AuditLog, jobs: dict) -> dict:
    job_id, job_title = jobs.get(entry.id, (None, None))
    return {
        "id": entry.id,
        "at": entry.created_at,
        "actor": entry.actor,
        "actor_email": entry.actor_email,
        "action": entry.action,
        "text": describe(entry),
        "entity_type": entry.entity_type,
        "entity_id": entry.entity_id,
        "job_id": job_id,
        "job_title": job_title,
    }


@router.get("")
def list_activity(
    filters: Filters = Depends(),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    where = filters.where()
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*where)) or 0
    entries = db.scalars(
        select(AuditLog)
        .where(*where)
        .order_by(AuditLog.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    jobs = _jobs_of(db, entries)
    return {
        "items": [_row(e, jobs) for e in entries],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, -(-total // page_size)),
    }


@router.get("/filters")
def list_filters(db: Session = Depends(get_db)):
    """The values the filter boxes offer: every action seen and every user who acted."""
    actions = db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)).all()
    acting = select(AuditLog.actor_user_id).where(AuditLog.actor_user_id.isnot(None))
    actors = db.execute(
        select(User.id, User.full_name, User.email)
        .where(User.id.in_(acting))
        .order_by(User.full_name)
    ).all()
    return {
        "actions": actions,
        "actors": [{"id": i, "name": n, "email": e} for i, n, e in actors],
    }


def _safe_cell(value) -> str:
    """Spreadsheet programs run text that starts with = + - or @ as a formula; make it plain."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/export.csv")
def export_activity(
    filters: Filters = Depends(),
    user: User = Depends(auth.staff),
    db: Session = Depends(get_db),
):
    """The filtered rows as CSV, newest first, at most EXPORT_LIMIT of them. The export itself is
    written to the log."""
    where = filters.where()
    entries = db.scalars(
        select(AuditLog).where(*where).order_by(AuditLog.id.desc()).limit(EXPORT_LIMIT)
    ).all()
    jobs = _jobs_of(db, entries)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    for entry in entries:
        row = _row(entry, jobs)
        writer.writerow(
            [
                _safe_cell(value)
                for value in (
                    row["at"].isoformat(sep=" ", timespec="seconds"),
                    row["actor"],
                    row["actor_email"],
                    row["action"],
                    row["text"],
                    row["entity_type"],
                    row["entity_id"],
                    row["job_id"],
                    row["job_title"],
                    json.dumps(entry.detail or {}, sort_keys=True),
                )
            ]
        )
    record(
        db,
        user,
        "activity_exported",
        "activity",
        None,
        {"filters": filters.as_dict(), "rows": len(entries)},
    )
    db.commit()
    return Response(
        content="﻿" + out.getvalue(),  # a byte order mark, so Excel reads it as UTF-8
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="activity-log.csv"'},
    )
