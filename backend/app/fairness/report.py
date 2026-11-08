"""The fairness report of a job: the pipeline's outcomes joined with the voluntary answers, turned
into aggregate statistics by `metrics`. Admins only; nothing per candidate leaves this module.

Who counts at each step (docs/fairness.md, "Who is counted"): a candidate is *considered* at a
step once they reached the step's starting point and the step has been decided for them, either
way. Candidates still waiting at a step are counted only in the step's `pending` total, so that a
job in progress does not look like a job that rejected everyone still in the queue.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..models import (
    Application,
    ApplicationStage,
    Assessment,
    AssessmentStatus,
    Decision,
    DecisionOutcome,
    DecisionStatus,
    DemographicResponse,
    InterviewInvitation,
    Job,
    JobStatus,
    Offer,
    Scorecard,
    ScorecardStatus,
)
from . import metrics
from .self_id import QUESTIONS

S = ApplicationStage
SHORTLISTED_OR_LATER = {
    S.shortlisted,
    S.interview_scheduled,
    S.interviewed,
    S.decided,
    S.decision_pending,
    S.on_hold,
    S.offered,
    S.hired,
    S.offer_declined,
}
INTERVIEWED_OR_LATER = {
    S.interviewed,
    S.decided,
    S.decision_pending,
    S.on_hold,
    S.offered,
    S.hired,
    S.offer_declined,
}
OFFERED = {S.offered, S.hired, S.offer_declined}

TRANSITIONS = (
    ("applied_shortlisted", "Applied, then shortlisted"),
    ("shortlisted_interviewed", "Shortlisted, then invited to interview"),
    ("interviewed_offered", "Interviewed, then offered"),
    ("applied_offered", "Applied, then offered (overall)"),
)
ATTRIBUTE_LABELS = {
    "gender": "Gender",
    "age_band": "Age band",
    "disability": "Disability",
    "first_generation_graduate": "First-generation graduate",
}
GROUP_LABELS = {
    "woman": "Woman",
    "man": "Man",
    "non_binary": "Non-binary",
    "self_describe": "Self-described",
    "under_25": "Under 25",
    "25_34": "25 to 34",
    "35_44": "35 to 44",
    "45_plus": "45 or over",
    "yes": "Yes",
    "no": "No",
}


def comparison_groups(attribute: str) -> list[str]:
    return [m.value for m in QUESTIONS[attribute] if m.value != metrics.PREFER_NOT]


# ---------- what happened to each candidate ----------
def _outcomes(db: Session, job_id: int) -> list[dict]:
    """One dict per application of the job: its answers and how far it went. Read in a few
    queries for the whole job, not per application."""
    applications = db.scalars(
        select(Application).where(Application.job_id == job_id).order_by(Application.id)
    ).all()
    ids = [a.id for a in applications]
    if not ids:
        return []
    answers = {
        r.application_id: r
        for r in db.scalars(
            select(DemographicResponse).where(DemographicResponse.application_id.in_(ids))
        )
    }
    fits = dict(
        db.execute(
            select(Assessment.application_id, Assessment.fit_adjusted).where(
                Assessment.application_id.in_(ids), Assessment.status == AssessmentStatus.done
            )
        ).all()
    )
    invited = set(
        db.scalars(
            select(InterviewInvitation.application_id).where(
                InterviewInvitation.application_id.in_(ids)
            )
        )
    )
    decided = set(
        db.scalars(select(Decision.application_id).where(Decision.application_id.in_(ids)))
    )
    offered = set(
        db.scalars(
            select(Decision.application_id).where(
                Decision.application_id.in_(ids),
                Decision.outcome == DecisionOutcome.offer,
                Decision.status == DecisionStatus.approved,
            )
        )
    ) | set(db.scalars(select(Offer.application_id).where(Offer.application_id.in_(ids))))
    levels: dict[int, list[int]] = {}
    for application_id, ratings in db.execute(
        select(Scorecard.application_id, Scorecard.ratings).where(
            Scorecard.application_id.in_(ids), Scorecard.status == ScorecardStatus.submitted
        )
    ):
        for rating in (ratings or {}).values():
            if isinstance(rating, dict) and isinstance(rating.get("level"), int):
                levels.setdefault(application_id, []).append(rating["level"])

    out = []
    for a in applications:
        is_offered = a.id in offered or a.stage in OFFERED
        interviewed = is_offered or a.id in decided or a.stage in INTERVIEWED_OR_LATER
        was_invited = a.id in invited or interviewed
        shortlisted = was_invited or a.stage in SHORTLISTED_OR_LATER
        stopped = a.stage == S.rejected
        row = answers.get(a.id)
        level_list = levels.get(a.id)
        out.append(
            {
                "answers": {k: getattr(row, k).value for k in QUESTIONS} if row else None,
                "fit": fits.get(a.id),
                "interview_level": sum(level_list) / len(level_list) if level_list else None,
                "steps": {
                    # (considered, selected) at each step; considered False means pending or
                    # never reached
                    "applied_shortlisted": (shortlisted or stopped, shortlisted),
                    "shortlisted_interviewed": (
                        shortlisted and (was_invited or stopped),
                        was_invited,
                    ),
                    "interviewed_offered": (interviewed and (is_offered or stopped), is_offered),
                    "applied_offered": (is_offered or stopped, is_offered),
                },
                "reached": {
                    "applied_shortlisted": True,
                    "shortlisted_interviewed": shortlisted,
                    "interviewed_offered": interviewed,
                    "applied_offered": True,
                },
            }
        )
    return out


def _responded(answers: dict | None) -> bool:
    return bool(answers) and any(v != metrics.PREFER_NOT for v in answers.values())


# ---------- the report ----------
def job_report(db: Session, job: Job) -> dict:
    outcomes = _outcomes(db, job.id)
    applicants = len(outcomes)
    respondents = sum(_responded(o["answers"]) for o in outcomes)
    transitions, flags = [], []
    for key, label in TRANSITIONS:
        considered = [o for o in outcomes if o["steps"][key][0]]
        pending = sum(1 for o in outcomes if o["reached"][key] and not o["steps"][key][0])
        attributes = []
        for attribute in QUESTIONS:
            records = [
                metrics.Record(
                    group=(o["answers"] or {}).get(attribute),
                    selected=o["steps"][key][1],
                    fit=o["fit"],
                    interview_level=o["interview_level"],
                )
                for o in considered
            ]
            groups = comparison_groups(attribute)
            table = metrics.compare(records, groups)
            entry = {"attribute": attribute, "label": ATTRIBUTE_LABELS[attribute], **table}
            if key == "applied_shortlisted":
                entry["bands"] = metrics.conditional_bands(records, groups)
            attributes.append(entry)
            flags += [
                {
                    "transition": key,
                    "transition_label": label,
                    "attribute": attribute,
                    "attribute_label": ATTRIBUTE_LABELS[attribute],
                    **flag,
                    "group_label": GROUP_LABELS.get(flag["group"], flag["group"]),
                    "band_verdict": entry.get("bands", {}).get("verdict"),
                }
                for flag in table["flags"]
            ]
        transitions.append(
            {
                "key": key,
                "label": label,
                "considered": len(considered),
                "pending": pending,
                "attributes": attributes,
            }
        )
    return {
        "job": {"id": job.id, "title": job.title, "status": job.status.value},
        "generated_at": auth.now(),
        "settings": {
            "min_group": metrics.MIN_GROUP,
            "impact_band": [float(metrics.IMPACT_LOW), float(metrics.IMPACT_HIGH)],
            "p_threshold": metrics.P_THRESHOLD,
            "fit_bands": [label for label, _, _ in metrics.BANDS],
        },
        "applicants": applicants,
        "respondents": respondents,
        "response_rate": round(respondents / applicants, 4) if applicants else None,
        "group_labels": GROUP_LABELS,
        "transitions": transitions,
        "flags": flags,
        "flag_count": len(flags),
    }


def summary(db: Session) -> list[dict]:
    """Every job with applications, newest first, with its flag count and response rate."""
    jobs = db.scalars(select(Job).where(Job.applications.any()).order_by(Job.id.desc())).all()
    out = []
    for job in jobs:
        report = job_report(db, job)
        out.append(
            {
                "job_id": job.id,
                "title": job.title,
                "status": job.status.value,
                "applicants": report["applicants"],
                "response_rate": report["response_rate"],
                "flag_count": report["flag_count"],
                "flagged_attributes": sorted({f["attribute_label"] for f in report["flags"]}),
            }
        )
    return out


def flagged_jobs(db: Session, open_only: bool = True) -> list[dict]:
    """Jobs whose report has at least one flag, for the dashboard."""
    rows = summary(db)
    return [
        r
        for r in rows
        if r["flag_count"] and (not open_only or r["status"] == JobStatus.open.value)
    ]
