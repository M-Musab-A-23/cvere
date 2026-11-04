"""Stage 4: side-by-side comparison of a few candidates for one job."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..db import get_db
from ..models import Application, AssessmentStatus, AuditLog, DimensionScore, Job
from ..ranking_service import latest_snapshot, reference

router = APIRouter(prefix="/api/jobs", tags=["ranking"])

COMPARE_MIN, COMPARE_MAX = 2, 4


def _parse_ids(raw: str) -> list[int]:
    try:
        ids = [int(part) for part in raw.split(",") if part.strip()]
    except ValueError:
        raise HTTPException(status_code=422, detail="ids must be comma-separated numbers") from None
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=422, detail="ids must not repeat")
    if not COMPARE_MIN <= len(ids) <= COMPARE_MAX:
        raise HTTPException(
            status_code=422, detail=f"Compare {COMPARE_MIN} to {COMPARE_MAX} candidates"
        )
    return ids


def _dimension_rows(wanted: list[int], scores: dict[int, dict[str, DimensionScore]]) -> list[dict]:
    keys = list(dict.fromkeys(k for i in wanted for k in scores[i]))
    rows = []
    for key in keys:
        first = next(scores[i][key] for i in wanted if key in scores[i])
        values = []
        for i in wanted:
            score = scores[i].get(key)
            values.append(
                {
                    "application_id": i,
                    "level": score.level if score else None,
                    "confidence": score.confidence if score else None,
                    "evidence_count": len(score.citations) if score else 0,
                }
            )
        levels = [v["level"] for v in values]
        scored = [lv for lv in levels if lv is not None]
        rows.append(
            {
                "dimension_key": key,
                "name": first.name,
                "weight": first.weight,
                "must_have": first.must_have,
                "values": values,
                "differs": len(set(levels)) > 1,
                "spread": max(scored) - min(scored) if len(scored) > 1 else None,
                "highest": [
                    v["application_id"] for v in values if scored and v["level"] == max(scored)
                ],
            }
        )
    return rows


@router.get("/{job_id}/compare", dependencies=[Depends(auth.staff)])
def compare_candidates(job_id: int, ids: str, reveal: bool = False, db: Session = Depends(get_db)):
    """Dimension-by-dimension levels, confidence and cited evidence for 2 to 4 candidates."""
    if db.get(Job, job_id) is None:
        raise HTTPException(status_code=404, detail="Job not found")
    wanted = _parse_ids(ids)
    applications = {
        a.id: a
        for a in db.scalars(
            select(Application).where(Application.id.in_(wanted), Application.job_id == job_id)
        ).all()
    }
    missing = [i for i in wanted if i not in applications]
    if missing:
        raise HTTPException(
            status_code=404, detail=f"Not applications of this job: {', '.join(map(str, missing))}"
        )
    unassessed = [
        i
        for i in wanted
        if applications[i].assessment is None
        or applications[i].assessment.status != AssessmentStatus.done
    ]
    if unassessed:
        raise HTTPException(
            status_code=409, detail=f"No finished assessment for: {', '.join(map(str, unassessed))}"
        )

    snapshot = latest_snapshot(db, job_id)
    ranked = {i["application_id"]: i for i in snapshot.items} if snapshot else {}
    scores = {
        i: {
            s.dimension: s
            for s in db.scalars(
                select(DimensionScore)
                .where(DimensionScore.application_id == i)
                .order_by(DimensionScore.id)
            ).all()
        }
        for i in wanted
    }
    candidates = []
    for i in wanted:
        application, item = applications[i], ranked.get(i, {})
        candidates.append(
            {
                "application_id": i,
                "label": reference(i),
                "name": application.candidate.name if reveal else None,
                "stage": application.stage.value,
                "fit_adjusted": application.assessment.fit_adjusted,
                "coverage": application.assessment.coverage,
                "rank": item.get("rank"),
                "tier": item.get("tier"),
                "tie_group": item.get("tie_group"),
            }
        )
        if reveal:
            db.add(
                AuditLog(
                    actor="recruiter",
                    action="identity_revealed",
                    entity_type="application",
                    entity_id=i,
                    detail={"via": "compare"},
                )
            )
    if reveal:
        db.commit()
    return {
        "job_id": job_id,
        "candidates": candidates,
        "dimensions": _dimension_rows(wanted, scores),
    }
