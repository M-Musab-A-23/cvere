"""The decision packet maths: combined levels, combined fit, open issues, the panel and the
brief, all as pure functions."""

import pytest

from agents.decision.packet import (
    against_panel,
    brief,
    build_packet,
    combine,
    combined_fit,
    dimension_rows,
    open_issues,
    panel_majority,
    recommendation_counts,
)

DIMS = [
    {"key": "python", "name": "Python", "weight": 0.4, "must_have": True},
    {"key": "sql", "name": "SQL", "weight": 0.3, "must_have": False},
    {"key": "git", "name": "Git", "weight": 0.2, "must_have": False},
    {"key": "talk", "name": "Communication", "weight": 0.1, "must_have": False},
]
CV = {
    "python": {"level": 4, "confidence": 0.8, "citations": 3},
    "sql": {"level": 2, "confidence": 0.5, "citations": 1},
    "git": {"level": None, "confidence": None, "citations": 0},
    "talk": {"level": 3, "confidence": 0.6, "citations": 2},
}


def card(cid, who, ratings, recommendation="yes", lint=None, stage="Technical"):
    return {
        "id": cid,
        "interviewer": who,
        "stage": stage,
        "ratings": {
            k: {"level": v[0], "notes": v[1] if len(v) > 1 else ""} for k, v in ratings.items()
        },
        "recommendation": recommendation,
        "lint_warnings": lint or [],
    }


def row(rows, key):
    return next(r for r in rows if r["key"] == key)


# ---------- combined level ----------
def test_combined_level_mixes_interview_mean_and_cv_with_the_stated_weights():
    assert combine([5, 4], 3) == round(0.6 * 4.5 + 0.4 * 3, 1) == 3.9
    assert combine([3], 5) == 3.8
    assert combine([4], 4, interview_weight=0.5, cv_weight=0.5) == 4.0


def test_without_a_cv_level_the_interview_mean_stands_alone():
    assert combine([4, 3], None) == 3.5
    assert combine([2], None) == 2.0


def test_without_interview_levels_the_combined_level_is_the_cv_level():
    assert combine([], 3) == 3.0
    assert combine([], None) is None


def test_dimension_rows_carry_cv_each_interviewer_mean_spread_and_combined():
    cards = [
        card(1, "Ira", {"python": (5,), "sql": (4,)}),
        card(2, "Omar", {"python": (3,), "sql": (None,)}),
    ]
    rows = dimension_rows(DIMS, CV, cards)
    python = row(rows, "python")
    assert python["cv_level"] == 4 and python["cv_confidence"] == 0.8
    assert [(i["interviewer"], i["level"]) for i in python["interview"]] == [
        ("Ira", 5),
        ("Omar", 3),
    ]
    assert python["interview_mean"] == 4.0 and python["spread"] == 2 and python["disagree"]
    assert python["combined_level"] == round(0.6 * 4 + 0.4 * 4, 1) == 4.0
    assert python["combined_source"] == "interview and CV"
    sql = row(rows, "sql")  # one level, one "not assessed"
    assert len(sql["interview"]) == 1 and len(sql["not_assessed"]) == 1
    assert sql["spread"] == 0 and not sql["disagree"]
    assert sql["combined_level"] == round(0.6 * 4 + 0.4 * 2, 1) == 3.2
    git = row(rows, "git")  # nothing from either side
    assert git["combined_level"] is None and git["combined_source"] is None
    talk = row(rows, "talk")  # no interview rating: the CV level
    assert talk["combined_level"] == 3.0 and talk["combined_source"] == "CV"


def test_a_null_cv_level_with_interview_levels_uses_the_interview_mean():
    rows = dimension_rows(DIMS, CV, [card(1, "Ira", {"git": (4,)}), card(2, "Omar", {"git": (3,)})])
    git = row(rows, "git")
    assert git["combined_level"] == 3.5 and git["combined_source"] == "interview"


def test_combined_fit_is_fit_adjusted_over_the_combined_levels():
    cards = [card(1, "Ira", {"python": (5,), "sql": (4,), "git": (4,), "talk": (3,)})]
    rows = dimension_rows(DIMS, CV, cards)
    levels = {r["key"]: r["combined_level"] for r in rows}
    assert levels == {"python": 4.6, "sql": 3.2, "git": 4.0, "talk": 3.0}
    expected = (0.4 * 4.6 + 0.3 * 3.2 + 0.2 * 4.0 + 0.1 * 3.0) / 1.0 / 5 * 100
    assert combined_fit(rows) == pytest.approx(round(expected, 1))
    # without interview data it is the CV's own fit_adjusted
    cv_only = dimension_rows(DIMS, CV, [])
    assert combined_fit(cv_only) == round((0.4 * 4 + 0.3 * 2 + 0 + 0.1 * 3) / 5 * 100, 1)


# ---------- recommendations and the panel ----------
def test_recommendations_are_counted_and_the_majority_found():
    cards = [
        card(1, "A", {}, "strong_yes"),
        card(2, "B", {}, "no"),
        card(3, "C", {}, "no"),
        card(4, "D", {}, "strong_no"),
    ]
    counts = recommendation_counts(cards)
    assert counts == {"strong_yes": 1, "yes": 0, "no": 2, "strong_no": 1, "total": 4}
    assert panel_majority(counts) == "no"
    assert panel_majority({"yes": 1, "no": 1}) is None and panel_majority({}) is None
    assert panel_majority({"yes": 1, "strong_yes": 1, "no": 1}) == "yes"


def test_against_the_panel_is_an_offer_against_no_or_a_rejection_against_yes():
    assert against_panel("offer", "no") and against_panel("reject", "yes")
    assert not against_panel("offer", "yes") and not against_panel("reject", "no")
    assert not against_panel("offer", None) and not against_panel("reject", None)
    assert not against_panel("hold", "no") and not against_panel("hold", "yes")


# ---------- open issues ----------
def issues_of(cards, cv=CV, claims=(), questions=(), dims=DIMS):
    rows = dimension_rows(dims, cv, cards)
    return open_issues(rows, list(claims), list(questions), cards)


def kinds(issues):
    return [(i["type"], tuple(i["ref"].values())) for i in issues]


def test_a_must_have_gap_is_open_until_an_interview_level_of_three_resolves_it():
    weak = dict(CV, python={"level": 1, "confidence": 0.3, "citations": 1})
    assert ("must_have_gap", ("python",)) in kinds(issues_of([], weak))
    low = [card(1, "Ira", {"python": (2,)})]
    assert ("must_have_gap", ("python",)) in kinds(issues_of(low, weak))
    resolved = [card(1, "Ira", {"python": (3,)})]
    assert not [i for i in issues_of(resolved, weak) if i["type"] == "must_have_gap"]
    none_at_all = dict(CV, python={"level": None, "confidence": None, "citations": 0})
    assert ("must_have_gap", ("python",)) in kinds(issues_of([], none_at_all))
    # a strong CV level is no gap, and a gap in a dimension that is not a must-have is not either
    assert not [i for i in issues_of([], CV) if i["type"] == "must_have_gap"]
    weak_sql = dict(CV, sql={"level": 1, "confidence": 0.3, "citations": 1})
    assert not [i for i in issues_of([], weak_sql) if i["type"] == "must_have_gap"]


CLAIMS = [
    {"claim_id": "proj-0", "type": "ownership_check", "text": "Payments API"},
    {"claim_id": "exp-1", "type": "contradicted_claim", "text": "Led a team of ten"},
    {"claim_id": "exp-2", "type": "must_have_gap", "text": "not a claim flag"},
]


def test_a_claim_needs_a_kit_question_and_a_scorecard_note_to_count_as_addressed():
    questions = [
        {"claim_id": "proj-0", "dimension_key": "python"},
        {"claim_id": "exp-1", "dimension_key": "talk"},
    ]
    silent = [card(1, "Ira", {"python": (4, ""), "talk": (3, "")})]
    unaddressed = [
        i
        for i in issues_of(silent, claims=CLAIMS, questions=questions)
        if i["type"] == "unaddressed_claim"
    ]
    assert kinds(unaddressed) == [
        ("unaddressed_claim", ("proj-0",)),
        ("unaddressed_claim", ("exp-1",)),
    ]
    assert "no scorecard note answers it" in unaddressed[0]["detail"]
    noted = [card(1, "Ira", {"python": (4, "Walked through the API design."), "talk": (3, "")})]
    left = [
        i
        for i in issues_of(noted, claims=CLAIMS, questions=questions)
        if i["type"] == "unaddressed_claim"
    ]
    assert kinds(left) == [("unaddressed_claim", ("exp-1",))]
    # a claim no question targeted is open whatever the notes say
    untargeted = [
        i for i in issues_of(noted, claims=CLAIMS, questions=[]) if i["type"] == "unaddressed_claim"
    ]
    assert len(untargeted) == 2
    assert all("no interview question targeted it" in i["detail"] for i in untargeted)


def test_disagreement_and_bias_warnings_become_issues():
    cards = [
        card(1, "Ira", {"sql": (5,)}, lint=[{"term": "young", "kind": "protected attribute"}]),
        card(2, "Omar", {"sql": (2,)}),
    ]
    found = issues_of(cards)
    assert ("interviewers_disagree", ("sql",)) in kinds(found)
    assert ("bias_lint", (1,)) in kinds(found)
    assert "young" in next(i for i in found if i["type"] == "bias_lint")["detail"]
    close = issues_of([card(1, "Ira", {"sql": (4,)}), card(2, "O", {"sql": (3,)})])
    assert not [i for i in close if i["type"] == "interviewers_disagree"]


# ---------- the brief ----------
def test_the_brief_has_three_strengths_and_the_lowest_others_each_with_a_source():
    cards = [card(1, "Ira", {"python": (5,), "sql": (4,), "git": (4,), "talk": (3,)})]
    packet = build_packet(DIMS, CV, cards, [], [])
    strengths = packet["brief"]["strengths"]
    assert [s["refs"][0]["dimension"] for s in strengths] == ["python", "git", "sql"]
    assert "Python: combined level 4.6" in strengths[0]["text"]
    assert "1 interview rating(s)" in strengths[0]["text"]
    assert "3 cited claim(s)" in strengths[0]["text"]
    low = [c for c in packet["brief"]["concerns"] if c["kind"] == "low_dimension"]
    assert [c["refs"][0]["dimension"] for c in low] == ["talk"]  # only one dimension is left
    for line in strengths + packet["brief"]["concerns"]:
        assert line["refs"] and all(len(r) == 1 for r in line["refs"])


def test_concerns_are_the_open_issues_then_the_two_lowest_dimensions():
    dims = DIMS + [{"key": "design", "name": "Design", "weight": 0.1, "must_have": False}]
    cv = dict(CV, design={"level": 1, "confidence": 0.4, "citations": 1})
    cards = [card(1, "Ira", {"python": (5,), "sql": (4,), "git": (5,), "talk": (5,)})]
    packet = build_packet(dims, cv, cards, CLAIMS[:1], [])
    concerns = packet["brief"]["concerns"]
    assert concerns[0]["kind"] == "unaddressed_claim"
    assert concerns[0]["refs"] == [{"claim": "proj-0"}]
    lowest = [c for c in concerns if c["kind"] == "low_dimension"]
    assert len(lowest) == 2 and lowest[0]["refs"] == [{"dimension": "design"}]


def test_a_dimension_without_any_level_is_left_out_of_the_brief():
    packet = build_packet(DIMS, CV, [], [], [])
    named = [
        r["dimension"]
        for line in packet["brief"]["strengths"] + packet["brief"]["concerns"]
        for r in line["refs"]
        if "dimension" in r
    ]
    assert "git" not in named


def test_brief_is_deterministic_and_the_packet_names_its_weights():
    cards = [card(1, "Ira", {"python": (4,)})]
    a = build_packet(DIMS, CV, cards, [], [], interview_weight=0.5, cv_weight=0.5)
    b = build_packet(DIMS, CV, cards, [], [], interview_weight=0.5, cv_weight=0.5)
    assert a == b and a["weights"] == {"interview": 0.5, "cv": 0.5}
    assert brief(a["dimensions"], a["open_issues"]) == a["brief"]
