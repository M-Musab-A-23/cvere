"""The pipeline board of one job: every application as a card in the column of its stage."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import auth
from ..db import get_db
from ..models import Application, Job, Note
from ..ranking_service import latest_snapshot, reference
from ..shortlist_service import ALWAYS_NEEDS_REASON, MIN_REASON, TRANSITIONS

router = APIRouter(prefix="/api/jobs", tags=["board"], dependencies=[Depends(auth.staff)])

# The columns, left to right. A column holds the applications in any of its stages. Nothing is
# dragged into Interview: a booking moves the candidate there (M7); Decision is filled by the
# decision flow (M8).
COLUMNS = [
    {"key": "applied", "label": "Applied", "stages": ["applied"], "disabled": False},
    {"key": "screened", "label": "Screened", "stages": ["screened"], "disabled": False},
    {"key": "shortlisted", "label": "Shortlisted", "stages": ["shortlisted"], "disabled": False},
    {"key": "rejected", "label": "Rejected", "stages": ["rejected"], "disabled": False},
    {
        "key": "interview",
        "label": "Interview",
        "stages": ["interview_scheduled", "interviewed"],
        "disabled": False,
        "droppable": False,
        # Candidates arrive here by booking an interview, not by a drag; the card says which part.
        "sub_labels": {"interview_scheduled": "Scheduled", "interviewed": "Interviewed"},
        "note": "Candidates move here when they book an interview",
    },
    {
        "key": "decision",
        "label": "Decision",
        "stages": ["decision_pending", "offered", "hired", "offer_declined", "on_hold"],
        "disabled": False,
        "droppable": False,
        "sub_labels": {
            "decision_pending": "Pending approval",
            "offered": "Offered",
            "hired": "Hired",
            "offer_declined": "Declined",
            "on_hold": "On hold",
        },
        "note": "Candidates move here when a decision is recorded",
    },
]


def moves() -> list[dict]:
    """Every stage change the API accepts, so the board allows exactly those: the same table
    the decision endpoints check."""
    return [
        {
            "decision": decision,
            "from": required.value,
            "to": after.value,
            "always_needs_reason": decision in ALWAYS_NEEDS_REASON,
        }
        for decision, (required, after, _action) in TRANSITIONS.items()
    ]


@router.get("/{job_id}/board")
def get_board(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    snapshot = latest_snapshot(db, job_id)
    ranked = {i["application_id"]: i for i in snapshot.items} if snapshot else {}
    suggested = set(snapshot.suggested_ids) if snapshot else set()
    applications = db.scalars(
        select(Application).where(Application.job_id == job_id).order_by(Application.id)
    ).all()
    note_counts = dict(
        db.execute(
            select(Note.application_id, func.count())
            .where(Note.application_id.in_([a.id for a in applications]))
            .group_by(Note.application_id)
        ).all()
    )
    cards = []
    for application in applications:
        item = ranked.get(application.id)
        assessment = application.assessment
        flags = (item or {}).get("flags")
        if flags is None:
            flags = assessment.flags if assessment else []
        cards.append(
            {
                "application_id": application.id,
                "label": reference(application.id),
                "stage": application.stage.value,
                "tier": item["tier"] if item else None,
                "rank": item["rank"] if item else None,
                "fit_adjusted": (item or {}).get(
                    "fit_adjusted", assessment.fit_adjusted if assessment else None
                ),
                "coverage": (item or {}).get(
                    "coverage", assessment.coverage if assessment else None
                ),
                "flags": sorted({f.get("type") for f in flags if f.get("type")}),
                "suggested": application.id in suggested,
                "consider_with_gaps": bool((item or {}).get("consider_with_gaps")),
                "gaps": (item or {}).get("gaps", []),
                "note_count": note_counts.get(application.id, 0),
                "assessment_status": assessment.status.value if assessment else None,
            }
        )
    return {
        "job": {"id": job.id, "title": job.title, "status": job.status.value},
        "snapshot_id": snapshot.id if snapshot else None,
        "columns": COLUMNS,
        "moves": moves(),
        "min_reason": MIN_REASON,
        "cards": cards,
    }
