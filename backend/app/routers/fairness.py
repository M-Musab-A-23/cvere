"""The fairness report (M9): aggregate statistics only, admins only. No route here returns
anything about one candidate."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import auth
from ..audit import record
from ..db import get_db
from ..fairness.report import job_report, summary
from ..models import Job, User

router = APIRouter(
    prefix="/api/fairness", tags=["fairness"], dependencies=[Depends(auth.admin_only)]
)


@router.get("/summary")
def fairness_summary(user: User = Depends(auth.admin_only), db: Session = Depends(get_db)):
    rows = summary(db)
    record(db, user, "fairness_report_viewed", "fairness", None, {"scope": "summary"})
    db.commit()
    return rows


@router.get("/jobs/{job_id}")
def fairness_job_report(
    job_id: int, user: User = Depends(auth.admin_only), db: Session = Depends(get_db)
):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    report = job_report(db, job)
    record(
        db,
        user,
        "fairness_report_viewed",
        "job",
        job.id,
        {"scope": "job", "flag_count": report["flag_count"]},
    )
    db.commit()
    return report
