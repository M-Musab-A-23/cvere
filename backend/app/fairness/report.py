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
    Profile,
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


# Attributes read from the parsed CV (M3) rather than asked. They need no answer, so every parsed
# applicant is counted. They are proxies that bias in screening is known to work through: a break
# in the career (caring, health, parental leave) and the institution studied at.
CV_ATTRIBUTES = {
    "career_break": "Career break in the CV",
    "institution": "Institution (from the CV)",
}
MIN_BREAK_MONTHS = 6


def comparison_groups(attribute: str, outcomes: list[dict] | None = None) -> list[str]:
    if attribute == "career_break":
        return ["yes", "no"]
    if attribute == "institution":
        return sorted({o["cv"].get("institution") for o in outcomes or []} - {None})
    return [m.value for m in QUESTIONS[attribute] if m.value != metrics.PREFER_NOT]


def cv_attributes(data: dict | None) -> dict:
    """The CV-derived groups of one application. None for an attribute the profile cannot tell:
    not parsed, parsed before M3 stored breaks, or no institution the gazetteer knows."""
    if not isinstance(data, dict):
        return {"career_break": None, "institution": None}
    breaks = data.get("career_breaks")
    if isinstance(breaks, list):
        has_break = any(
            isinstance(b, dict)
            and (
                b.get("months") is None
                and b.get("stated")
                or (b.get("months") or 0) >= MIN_BREAK_MONTHS
            )
            for b in breaks
        )
        career_break = "yes" if has_break else "no"
    else:
        career_break = None
    institution = None
    education = [e for e in data.get("education") or [] if isinstance(e, dict)]
    # The most recent studies: the latest end date, else the first entry listed.
    dated = sorted(
        (e for e in education if e.get("institution_canonical")),
        key=lambda e: "9999" if e.get("is_current") else (e.get("end_iso") or ""),
        reverse=True,
    )
    if dated:
        institution = dated[0]["institution_canonical"]
    return {"career_break": career_break, "institution": institution}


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
    profiles = dict(
        db.execute(
            select(Profile.application_id, Profile.data).where(Profile.application_id.in_(ids))
        ).all()
    )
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
                "cv": cv_attributes(profiles.get(a.id)),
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
        compared = [
            (
                attribute,
                ATTRIBUTE_LABELS[attribute],
                "self_id",
                lambda o, a: (o["answers"] or {}).get(a),
            )
            for attribute in QUESTIONS
        ] + [
            (attribute, attribute_label, "cv", lambda o, a: o["cv"].get(a))
            for attribute, attribute_label in CV_ATTRIBUTES.items()
        ]
        for attribute, attribute_label, source, group_of in compared:
            records = [
                metrics.Record(
                    group=group_of(o, attribute),
                    selected=o["steps"][key][1],
                    fit=o["fit"],
                    interview_level=o["interview_level"],
                )
                for o in considered
            ]
            groups = comparison_groups(attribute, outcomes)
            table = metrics.compare(records, groups)
            entry = {"attribute": attribute, "label": attribute_label, "source": source, **table}
            if key == "applied_shortlisted":
                entry["bands"] = metrics.conditional_bands(records, groups)
            attributes.append(entry)
            flags += [
                {
                    "transition": key,
                    "transition_label": label,
                    "attribute": attribute,
                    "attribute_label": attribute_label,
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
