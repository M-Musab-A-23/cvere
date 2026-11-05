"""The fairness demo seed (scripts/seed_fairness_demo.py), on a throwaway SQLite database."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.fairness import metrics
from backend.app.fairness.report import job_report
from backend.app.migrate import upgrade_to_head
from backend.app.models import Application, Candidate, Job, JobStatus
from scripts import seed_fairness_demo as demo


@pytest.fixture
def session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'demo.db'}")
    upgrade_to_head(engine)
    make = sessionmaker(bind=engine)
    with make() as db:
        yield db
    engine.dispose()


def test_the_plan_has_about_sixty_applicants_and_the_intended_pattern():
    people = demo.plan()
    assert len(people) == 66
    records = [
        metrics.Record(p.gender, p.shortlisted, fit=demo._fit(p, i)) for i, p in enumerate(people)
    ]
    gender = metrics.conditional_bands(records, ["woman", "man", "non_binary", "self_describe"])
    assert gender["verdict"] == "persists_within_bands"
    first = [
        metrics.Record(p.first_gen, p.shortlisted, fit=demo._fit(p, i))
        for i, p in enumerate(people)
    ]
    assert metrics.conditional_bands(first, ["yes", "no"])["verdict"] == "explained_by_fit"
    assert sum(p.gender == "non_binary" for p in people) < metrics.MIN_GROUP
    answered = [p for p in people if p.gender is not None]
    assert sum(p.disability == "yes" for p in answered) < metrics.MIN_GROUP


def test_the_seeded_job_shows_a_flag_a_gap_fit_explains_and_suppression(session):
    result = demo.seed(session)
    session.commit()
    assert result["created"] and result["applications"] == 66
    report = job_report(session, session.get(Job, result["job_id"]))
    shortlisting = report["transitions"][0]
    by_attribute = {a["attribute"]: a for a in shortlisting["attributes"]}
    gender = by_attribute["gender"]
    assert [f["group"] for f in gender["flags"]] == ["woman"]
    assert gender["bands"]["verdict"] == "persists_within_bands"
    nonbinary = next(g for g in gender["groups"] if g["group"] == "non_binary")
    assert nonbinary["suppressed"] and nonbinary["reason"] == "insufficient sample"
    first = by_attribute["first_generation_graduate"]
    assert [f["group"] for f in first["flags"]] == ["yes"]
    assert first["bands"]["verdict"] == "explained_by_fit"
    assert by_attribute["age_band"]["flags"] == []
    assert by_attribute["disability"]["status"] == "not enough data to compare"
    later = {t["key"]: t for t in report["transitions"]}
    assert later["shortlisted_interviewed"]["considered"] > 0
    assert later["interviewed_offered"]["considered"] > 0
    man = next(g for g in gender["groups"] if g["group"] == "man")
    assert man["mean_interview_level"] is not None  # scorecards were written


def test_everything_is_marked_synthetic(session):
    result = demo.seed(session)
    session.commit()
    job = session.get(Job, result["job_id"])
    assert job.title.startswith("[Synthetic demo]") and "SYNTHETIC DEMO DATA" in job.description
    assert job.status == JobStatus.open and demo.is_demo_job(job)
    candidates = session.query(Candidate).join(Application).filter(Application.job_id == job.id)
    assert all(c.name.startswith("Synthetic Candidate") for c in candidates)
    assert all(c.email.endswith("@example.invalid") for c in candidates)


def test_seeding_twice_writes_nothing_the_second_time(session):
    first = demo.seed(session)
    session.commit()
    again = demo.seed(session)
    assert again == {"job_id": first["job_id"], "created": False}
    assert session.query(Job).count() == 1


def test_the_guard_refuses_a_database_with_real_jobs_unless_forced(session):
    assert demo.guard(session, force=False) is None  # empty
    session.add(Job(title="Real job", description="Real."))
    session.commit()
    assert "not synthetic demo jobs" in demo.guard(session, force=False)
    assert demo.guard(session, force=True) is None
    demo.seed(session)
    session.commit()
    assert "1 job(s)" in demo.guard(session, force=False)  # the demo job does not count


def test_main_needs_yes_and_refuses_the_test_database(capsys):
    assert demo.main([]) == 2
    assert "--yes" in capsys.readouterr().out
    # the test database has the jobs of the other tests in it
    from backend.app.db import SessionLocal

    with SessionLocal() as db:
        db.add(Job(title="A real job", description="Real."))
        db.commit()
    assert demo.main(["--yes"]) == 1
    assert "not synthetic demo jobs" in capsys.readouterr().out
