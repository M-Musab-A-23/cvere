"""The fairness report endpoints and the dashboard entry (M9): admins only, aggregates only."""

import pytest
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import (
    Application,
    AuditLog,
    Decision,
    DecisionOutcome,
    DecisionStatus,
    DemographicResponse,
)
from backend.tests.helpers import (
    add_stage,
    assigned_interviewer,
    invite_direct,
    login_as,
    new_interview_job,
    seed_assessed,
)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def answer(application_id: int, **answers) -> None:
    with SessionLocal() as db:
        db.add(
            DemographicResponse(application_id=application_id, submitted_at=auth.now(), **answers)
        )
        db.commit()


def seed(job: int, count: int, stage: str, levels=(4, 3, 3, 3), **answers) -> list[int]:
    ids = []
    for _ in range(count):
        application = seed_assessed(job, f"Person {len(ids)}", list(levels), stage=stage)
        if answers:
            answer(application, **answers)
        ids.append(application)
    return ids


@pytest.fixture
def job(client):
    """12 women (3 shortlisted), 12 men (9 shortlisted), 4 non-binary (2 shortlisted), 10 who
    preferred not to say, 6 who did not answer and 5 not yet decided at shortlisting."""
    job = new_interview_job(client)
    seed(job, 3, "shortlisted", gender="woman", age_band="25_34")
    seed(job, 9, "rejected", gender="woman", age_band="25_34")
    seed(job, 9, "shortlisted", gender="man", age_band="25_34")
    seed(job, 3, "rejected", gender="man", age_band="25_34")
    seed(job, 2, "shortlisted", gender="non_binary")
    seed(job, 2, "rejected", gender="non_binary")
    seed(job, 10, "rejected", gender="prefer_not")
    seed(job, 6, "rejected")
    seed(job, 5, "screened", gender="woman")
    return job


def report(client, job):
    response = client.get(f"/api/fairness/jobs/{job}")
    assert response.status_code == 200, response.text
    return response.json()


def table(data, transition, attribute):
    step = next(t for t in data["transitions"] if t["key"] == transition)
    return next(a for a in step["attributes"] if a["attribute"] == attribute)


def group(entry, name):
    return next(g for g in entry["groups"] if g["group"] == name)


def test_the_report_flags_a_gap_at_shortlisting(client, job):
    data = report(client, job)
    gender = table(data, "applied_shortlisted", "gender")
    woman, man = group(gender, "woman"), group(gender, "man")
    assert (woman["considered"], woman["selected"], woman["rate"]) == (12, 3, 0.25)
    assert (man["considered"], man["selected"], man["rate"]) == (12, 9, 0.75)
    assert woman["impact_ratio"] == pytest.approx(1 / 3, abs=1e-4) and woman["outside_band"]
    assert man["highest"] and man["impact_ratio"] == 1.0
    assert woman["p_value"] == pytest.approx(0.0391, abs=1e-3) and woman["significant"]
    flags = [f for f in data["flags"] if f["attribute"] == "gender"]
    assert [(f["transition"], f["group"]) for f in flags] == [("applied_shortlisted", "woman")]
    assert data["flag_count"] == len(data["flags"]) >= 1


def test_small_groups_and_prefer_not_are_handled(client, job):
    gender = table(report(client, job), "applied_shortlisted", "gender")
    assert group(gender, "non_binary") == {
        "group": "non_binary",
        "suppressed": True,
        "reason": "insufficient sample",
    }
    assert gender["prefer_not"]["count"] == 10
    age = table(report(client, job), "applied_shortlisted", "age_band")
    assert age["status"] == "not enough data to compare"  # only 25_34 has 10 or more


def test_candidates_still_waiting_are_pending_not_rejected(client, job):
    step = next(t for t in report(client, job)["transitions"] if t["key"] == "applied_shortlisted")
    assert step["pending"] == 5 and step["considered"] == 44


def test_the_response_rate_counts_anyone_who_answered_one_question(client, job):
    data = report(client, job)
    # 33 of 49 applicants answered something other than prefer not to say
    assert (data["applicants"], data["respondents"]) == (49, 33)
    assert data["response_rate"] == pytest.approx(33 / 49, abs=1e-4)


def test_the_report_has_nothing_about_any_one_candidate(client, job):
    text = client.get(f"/api/fairness/jobs/{job}").text
    with SessionLocal() as db:
        applications = db.query(Application).filter_by(job_id=job).all()
        names = {a.candidate.name for a in applications}
    assert "application_id" not in text and "candidate" not in text
    assert not any(f'"{name}"' in text for name in names)


def test_the_band_check_is_part_of_the_shortlisting_step(client, job):
    gender = table(report(client, job), "applied_shortlisted", "gender")
    assert [b["band"] for b in gender["bands"]["bands"]] == ["0-40", "40-65", "65-100"]
    # every seeded candidate has the same fit (64.0): the gap is within one band
    assert gender["bands"]["verdict"] == "persists_within_bands"
    later = table(report(client, job), "interviewed_offered", "gender")
    assert "bands" not in later


def test_the_later_steps_count_invitations_interviews_and_offers(client):
    job = new_interview_job(client)
    panel = assigned_interviewer(job)
    stage = add_stage(job, [panel["id"]])
    women = seed(job, 15, "shortlisted", gender="woman")
    men = seed(job, 10, "shortlisted", gender="man")
    for application in women[:10] + men:
        invite_direct(application, stage)
    offered = men  # every man interviewed is offered, every woman interviewed is rejected
    rejected = women[:10]
    with SessionLocal() as db:
        for application in offered + rejected:
            row = db.get(Application, application)
            row.stage = row.stage.__class__("offered" if application in offered else "rejected")
            db.add(
                Decision(
                    application_id=application,
                    outcome=DecisionOutcome.offer
                    if application in offered
                    else DecisionOutcome.reject,
                    reason="Seeded for the test.",
                    proposed_by="Test",
                    proposed_at=auth.now(),
                    status=DecisionStatus.approved
                    if application in offered
                    else DecisionStatus.final,
                )
            )
        db.commit()
    data = report(client, job)
    invite = table(data, "shortlisted_interviewed", "gender")
    assert (group(invite, "woman")["considered"], group(invite, "woman")["selected"]) == (10, 10)
    assert group(invite, "man")["selected"] == 10 and invite["flags"] == []
    step = next(t for t in data["transitions"] if t["key"] == "shortlisted_interviewed")
    assert step["pending"] == 5  # shortlisted women not yet invited
    offer = table(data, "interviewed_offered", "gender")
    assert group(offer, "man")["rate"] == 1.0 and group(offer, "woman")["rate"] == 0.0
    assert [f["group"] for f in offer["flags"]] == ["woman"]
    overall = table(data, "applied_offered", "gender")
    assert group(overall, "man")["considered"] == 10
    assert group(overall, "woman")["considered"] == 10  # the 5 still waiting are not counted


def test_only_admins_see_the_report_and_the_summary(client, job):
    for role in ("recruiter", "interviewer"):
        login_as(client, role=role)
        assert client.get(f"/api/fairness/jobs/{job}").status_code == 403
        assert client.get("/api/fairness/summary").status_code == 403
    login_as(client, role="admin")
    assert client.get("/api/fairness/jobs/999999").status_code == 404


def test_viewing_is_audited(client, job):
    admin = login_as(client, role="admin")
    client.get(f"/api/fairness/jobs/{job}")
    client.get("/api/fairness/summary")
    with SessionLocal() as db:
        entries = (
            db.query(AuditLog)
            .filter_by(action="fairness_report_viewed", actor_user_id=admin["id"])
            .order_by(AuditLog.id)
            .all()
        )
    assert [(e.entity_type, e.entity_id) for e in entries] == [("job", job), ("fairness", None)]


def test_the_summary_lists_jobs_with_their_flag_counts(client, job):
    rows = client.get("/api/fairness/summary").json()
    mine = next(r for r in rows if r["job_id"] == job)
    assert mine["flag_count"] >= 1 and "Gender" in mine["flagged_attributes"]
    assert mine["applicants"] == 49


def test_the_dashboard_shows_flagged_jobs_to_admins_only(client, job):
    login_as(client, role="admin")
    attention = client.get("/api/dashboard").json()["attention"]
    assert job in {r["job_id"] for r in attention["fairness_flags"]}
    login_as(client, role="recruiter")
    assert client.get("/api/dashboard").json()["attention"]["fairness_flags"] == []


def test_the_interview_level_is_the_mean_of_the_submitted_scorecards(client):
    from backend.app.fairness.report import _outcomes
    from backend.tests.helpers import seed_interviewed

    case = seed_interviewed(client)  # levels 4 and 3 from one panelist, 4 and 4 from the other
    with SessionLocal() as db:
        (outcome,) = _outcomes(db, case["job"])
    assert outcome["interview_level"] == pytest.approx(3.75)
    assert outcome["steps"]["interviewed_offered"] == (False, False)  # no decision yet
    assert outcome["steps"]["shortlisted_interviewed"] == (True, True)
