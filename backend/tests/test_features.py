from datetime import date

from agents.assessment.aggregate import DimensionOutcome, apply_features
from agents.assessment.claims import Claim
from agents.assessment.features import (
    Features,
    extract_features,
    feature_level,
    hybrid_level,
    job_span,
    months_covered,
    relevant_claims,
)

TODAY = date(2026, 11, 1)
PYTHON = {"key": "python_proficiency", "name": "Python proficiency"}
TEAM = {"key": "teamwork", "name": "Teamwork"}


def job(cid, start, end, description="Wrote Python services."):
    text = f"Worked as Engineer at Acme from {start} to {end}. Described work: {description}"
    return Claim(cid, "experience", "experience", text, meta={"start": start, "end": end})


def project(cid, text, tech=("Python",)):
    return Claim(cid, "project", "projects", text, meta={"technologies": list(tech)})


def skill(name):
    return Claim(f"skill-{name.lower()}", "skill", "skills", f"Lists the skill {name}.")


def verdicts(*claims, value="unverifiable"):
    return {c.id: value for c in claims}


# ---------- dates ----------
def test_months_count_both_end_months():
    assert job_span(job("a", "Mar 2022", "Aug 2026"), TODAY) == (2022 * 12 + 3, 2026 * 12 + 8)
    assert months_covered([job_span(job("a", "Jan 2024", "Jun 2024"), TODAY)]) == 6


def test_present_runs_to_today():
    first, last = job_span(job("a", "Jan 2026", "Present"), TODAY)
    assert last - first + 1 == 11  # Jan to Nov 2026


def test_year_only_dates():
    assert months_covered([job_span(job("a", "2022", "2025"), TODAY)]) == 36
    assert months_covered([job_span(job("a", "Jun 2022", "2023"), TODAY)]) == 19  # to Dec 2023


def test_unreadable_or_reversed_dates_give_no_span():
    assert job_span(job("a", "soon", "later"), TODAY) is None
    assert job_span(job("a", "Mar 2024", "Mar 2021"), TODAY) is None


def test_overlapping_jobs_are_counted_once():
    spans = [job_span(job("a", "Jan 2020", "Dec 2020"), TODAY)]
    spans.append(job_span(job("b", "Jul 2020", "Dec 2021"), TODAY))
    spans.append(job_span(job("c", "Jan 2023", "Jan 2023"), TODAY))
    assert months_covered(spans) == 24 + 1


# ---------- extraction ----------
def test_months_only_from_jobs_that_mention_the_dimension():
    claims = [
        job("exp-0", "Jan 2020", "Dec 2020"),
        job("exp-1", "Jan 2021", "Dec 2022", description="Answered the phone."),
        job("exp-2", "Jan 2023", "Jun 2023"),
    ]
    f = extract_features(PYTHON, claims, verdicts(*claims), TODAY)
    assert f.months == 18 and f.n_claims == 2 and f.n_sections == 1
    assert f.level == 4


def test_projects_are_counted_and_substantial_ones_need_tests_or_users():
    claims = [
        project("proj-0", "Built a project called A using Python. Described work: 40 tests."),
        project("proj-1", "Built a project called B using Python. Described work: no tests."),
        project("proj-2", "Built a project called C using Python. Described work: used by firms."),
        project("proj-3", "Built a project called D using Go.", tech=("Go",)),
    ]
    f = extract_features(PYTHON, claims, verdicts(*claims), TODAY)
    assert (f.n_projects, f.n_substantial_projects) == (3, 2)
    assert f.level == 4


def test_skills_only_is_level_one():
    claims = [skill("Python")]
    f = extract_features(PYTHON, claims, verdicts(*claims), TODAY)
    assert f.skills_only and f.level == 1


def test_no_relevant_claim_is_no_level():
    claims = [skill("Excel")]
    f = extract_features(PYTHON, claims, verdicts(*claims), TODAY)
    assert f.n_claims == 0 and f.level is None and not f.contradicted_only


def test_contradicted_claims_do_not_count():
    claims = [job("exp-0", "Mar 2024", "Mar 2021")]
    f = extract_features(PYTHON, claims, verdicts(*claims, value="contradicted"), TODAY)
    assert f.contradicted_only and f.n_claims == 0 and f.level is None


def test_supported_share():
    claims = [job("exp-0", "Jan 2020", "Dec 2020"), skill("Python")]
    marks = {"exp-0": "supported", "skill-python": "unverifiable"}
    assert extract_features(PYTHON, claims, marks, TODAY).supported_share == 0.5


def test_soft_skill_vocabulary_matches_teamwork():
    claims = [job("exp-0", "Jan 2023", "Dec 2024", description="Worked in a team of five.")]
    assert [c.id for c in relevant_claims(TEAM, claims)] == ["exp-0"]
    assert extract_features(TEAM, claims, verdicts(*claims), TODAY).level == 4


def test_present_in_a_date_does_not_count_as_a_presentation():
    comm = {"key": "communication", "name": "Communication"}
    claims = [job("exp-0", "Jan 2025", "Present", description="Fixed bugs.")]
    assert relevant_claims(comm, claims) == []


# ---------- level table ----------
def feats(**kw):
    return Features(n_claims=1, **kw)


def test_rule_table():
    assert feature_level(feats(months=5))[0] == 2
    assert feature_level(feats(months=6))[0] == 3
    assert feature_level(feats(months=18))[0] == 4
    assert feature_level(feats(months=40))[0] == 4  # long service alone is not the top level
    assert feature_level(feats(n_substantial_projects=1))[0] == 3
    assert feature_level(feats(n_substantial_projects=2))[0] == 4
    assert feature_level(feats(n_projects=1))[0] == 2
    assert feature_level(feats(n_course_claims=1))[0] == 2
    assert feature_level(feats(months=36, n_substantial_projects=2))[0] == 5
    assert feature_level(feats())[0] == 1
    assert feature_level(Features())[0] is None


# ---------- hybrid rule ----------
def test_hybrid_rule():
    assert hybrid_level(3, 3) == (3, "agree")
    assert hybrid_level(3, 4) == (3, "close")
    assert hybrid_level(3, 2) == (3, "close")
    assert hybrid_level(2, 4) == (3, "adjusted")
    assert hybrid_level(5, 2) == (4, "adjusted")  # at most one step, even when far apart
    assert hybrid_level(1, 5) == (2, "adjusted")
    assert hybrid_level(None, 4) == (None, "unchecked")
    assert hybrid_level(3, None) == (3, "unchecked")


def outcome(level, source="llm", notes=(), confidence=0.5):
    return DimensionOutcome(
        "k", "K", 0.5, False, level, confidence, source=source, notes=list(notes)
    )


def test_apply_features_adjusts_and_records_the_reason():
    o = outcome(2)
    apply_features(o, Features(n_claims=2, months=24, level=4, reasons=["24 months in jobs"]))
    assert o.level == 3 and o.confidence == 0.5
    assert "moved to 3" in o.notes[0] and "24 months in jobs" in o.notes[0]


def test_apply_features_raises_confidence_on_agreement():
    o = outcome(4)
    apply_features(o, Features(n_claims=1, level=4))
    assert o.level == 4 and o.confidence == 0.6


def test_apply_features_leaves_fallback_and_contradicted_levels_alone():
    contradicted = outcome(2, notes=["backed only by contradicted claims"])
    for o in (outcome(2, source="fallback"), contradicted):
        apply_features(o, Features(n_claims=1, level=5))
        assert o.level == 2
