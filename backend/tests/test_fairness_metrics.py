"""The fairness statistics (backend/app/fairness/metrics.py): pure functions."""

from fractions import Fraction

import pytest

from backend.app.fairness import metrics as m
from backend.app.fairness.metrics import Record

GROUPS = ["woman", "man", "non_binary", "self_describe"]


def people(group, considered, selected, fit=None, level=None):
    return [Record(group, i < selected, fit=fit, interview_level=level) for i in range(considered)]


def row(table, group):
    return next(r for r in table["groups"] if r["group"] == group)


# ---------- rates and impact ratios ----------
def test_selection_rate_is_selected_over_considered():
    assert m.selection_rate(3, 12) == Fraction(1, 4)
    assert m.selection_rate(0, 10) == 0
    assert m.selection_rate(0, 0) is None


def test_impact_ratio_is_the_rate_over_the_highest_rate():
    assert m.impact_ratio(Fraction(2, 5), Fraction(1, 2)) == Fraction(4, 5)
    assert m.impact_ratio(Fraction(1, 2), Fraction(1, 2)) == 1
    assert m.impact_ratio(Fraction(0), Fraction(0)) is None  # nobody selected: no ratio
    assert m.impact_ratio(None, Fraction(1, 2)) is None


@pytest.mark.parametrize(
    "ratio,flagged",
    [
        (Fraction(4, 5), False),  # exactly 0.8 is inside
        (Fraction(5, 4), False),  # exactly 1.25 is inside
        (1, False),
        (Fraction(799, 1000), True),
        (Fraction(7999, 10000), True),
        (Fraction(1251, 1000), True),
        (0, True),
        (None, False),
        (0.8, False),
        (1.25, False),
    ],
)
def test_the_four_fifths_band_at_its_boundaries(ratio, flagged):
    assert m.outside_band(ratio) is flagged


def test_a_ratio_of_exactly_four_fifths_from_real_counts_is_not_flagged():
    # 8 of 20 (0.4) against 10 of 20 (0.5): 0.8 exactly, which floats would get wrong
    table = m.compare(people("woman", 20, 8) + people("man", 20, 10), GROUPS)
    assert row(table, "woman")["impact_ratio"] == 0.8 and not row(table, "woman")["outside_band"]
    table = m.compare(people("woman", 20, 7) + people("man", 20, 10), GROUPS)
    assert row(table, "woman")["outside_band"] and table["flags"][0]["group"] == "woman"


# ---------- Fisher's exact test ----------
@pytest.mark.parametrize(
    "table,expected",
    [
        ((3, 1, 1, 3), 0.4857142857142857),  # the lady tasting tea: 17/35
        ((8, 2, 1, 5), 0.03496503496503497),  # SciPy's documented example
        ((1, 9, 11, 3), 0.0027594561852200836),  # the dieting example on Wikipedia
        ((0, 10, 10, 0), 2 / 184756),  # the two most extreme tables of 20
        ((5, 5, 5, 5), 1.0),
        ((0, 0, 0, 0), 1.0),
    ],
)
def test_fisher_against_known_values(table, expected):
    assert m.fisher_exact(*table) == pytest.approx(expected, rel=1e-12)


def test_fisher_is_symmetric_and_a_probability():
    assert m.fisher_exact(2, 7, 9, 4) == pytest.approx(m.fisher_exact(9, 4, 2, 7))
    assert m.fisher_exact(2, 7, 9, 4) == pytest.approx(m.fisher_exact(2, 9, 7, 4))
    assert 0 < m.fisher_exact(12, 30, 25, 18) <= 1


def test_fisher_refuses_negative_counts():
    with pytest.raises(ValueError):
        m.fisher_exact(-1, 2, 3, 4)


def test_each_group_is_tested_against_all_other_reported_groups():
    records = people("woman", 20, 4) + people("man", 20, 12) + people("non_binary", 10, 6)
    table = m.compare(records, GROUPS)
    # woman: 4 of 20 against 18 of 30
    assert row(table, "woman")["p_value"] == pytest.approx(m.fisher_exact(4, 16, 18, 12), abs=1e-6)
    assert row(table, "woman")["significant"] is True
    assert row(table, "non_binary")["p_value"] == pytest.approx(
        m.fisher_exact(6, 4, 16, 24), abs=1e-6
    )


# ---------- suppression and prefer_not ----------
def test_a_group_under_ten_is_suppressed_and_left_out_of_every_comparison():
    records = people("woman", 20, 4) + people("man", 20, 12) + people("non_binary", 9, 9)
    table = m.compare(records, GROUPS)
    small = row(table, "non_binary")
    assert small == {"group": "non_binary", "suppressed": True, "reason": "insufficient sample"}
    # the highest rate is the men's 0.6, not the suppressed group's 1.0
    assert row(table, "man")["highest"] and row(table, "woman")["impact_ratio"] == pytest.approx(
        0.3333, abs=1e-4
    )
    # and the small group is not in the "others" of Fisher's test
    assert row(table, "woman")["p_value"] == pytest.approx(m.fisher_exact(4, 16, 12, 8), abs=1e-6)
    assert row(table, "self_describe")["suppressed"]  # nobody at all is suppressed too


def test_ten_is_enough():
    table = m.compare(people("woman", 10, 5) + people("man", 10, 5), GROUPS)
    assert table["status"] == "ok" and not row(table, "woman")["suppressed"]


def test_with_fewer_than_two_groups_left_there_is_nothing_to_compare():
    table = m.compare(people("woman", 30, 5) + people("man", 4, 4), GROUPS)
    assert table["status"] == "not enough data to compare"
    assert table["flags"] == []
    woman = row(table, "woman")
    assert woman["rate"] == pytest.approx(5 / 30, abs=1e-4)
    assert woman["impact_ratio"] is None and woman["p_value"] is None
    assert m.compare([], GROUPS)["status"] == "not enough data to compare"


def test_prefer_not_is_a_count_and_never_a_comparison_group():
    records = (
        people("woman", 20, 2)
        + people("man", 20, 10)
        + people("prefer_not", 15, 15)
        + people(None, 30, 30)
    )
    table = m.compare(records, GROUPS)
    assert table["prefer_not"] == {"count": 15, "suppressed": False, "reason": None}
    assert "prefer_not" not in {r["group"] for r in table["groups"]}
    # neither prefer_not nor the unanswered change the men's place as the highest group
    assert row(table, "man")["highest"]
    assert row(table, "woman")["p_value"] == pytest.approx(m.fisher_exact(2, 18, 10, 10), abs=1e-6)


def test_a_small_prefer_not_count_is_suppressed_too():
    table = m.compare(people("woman", 10, 2) + people("prefer_not", 3, 1), GROUPS)
    assert table["prefer_not"] == {
        "count": None,
        "suppressed": True,
        "reason": "insufficient sample",
    }
    assert m.compare(people("woman", 10, 2), GROUPS)["prefer_not"]["count"] == 0


def test_no_one_selected_anywhere_gives_no_ratio_and_no_flag():
    table = m.compare(people("woman", 12, 0) + people("man", 12, 0), GROUPS)
    assert row(table, "woman")["impact_ratio"] is None and table["flags"] == []
    assert row(table, "woman")["p_value"] == 1.0


# ---------- context: fit and interview level ----------
def test_mean_fit_and_interview_level_per_group_with_counts():
    records = (
        people("woman", 10, 5, fit=60.0, level=3.5)
        + people("man", 5, 3, fit=40.0)
        + people("man", 5, 2, fit=None, level=4.0)
    )
    table = m.compare(records, GROUPS)
    assert (row(table, "woman")["mean_fit"], row(table, "woman")["fit_count"]) == (60.0, 10)
    assert (row(table, "man")["mean_fit"], row(table, "man")["fit_count"]) == (40.0, 5)
    assert row(table, "man")["mean_interview_level"] == 4.0
    assert row(table, "man")["interview_count"] == 5
    assert m.mean_of([None, None]) == (None, 0)


# ---------- the conditional band check ----------
@pytest.mark.parametrize(
    "fit,band",
    [(0, "0-40"), (39.9, "0-40"), (40, "40-65"), (64.9, "40-65"), (65, "65-100"), (100, "65-100")],
)
def test_band_edges(fit, band):
    assert m.band_of(fit) == band
    assert m.band_of(None) is None


def test_a_gap_the_fit_explains():
    """Group B has lower fit, so fewer are shortlisted overall; within each band the rates are
    the same."""
    records = (
        people("woman", 10, 1, fit=30.0)
        + people("woman", 30, 24, fit=75.0)
        + people("man", 30, 3, fit=30.0)
        + people("man", 10, 8, fit=75.0)
    )
    overall = m.compare(records, GROUPS)
    assert row(overall, "man")["outside_band"]
    check = m.conditional_bands(records, GROUPS)
    assert check["verdict"] == "explained_by_fit"
    low, middle, high = check["bands"]
    assert row(low, "woman")["rate"] == row(low, "man")["rate"] == 0.1
    assert middle["status"] == "not enough data to compare"
    assert row(high, "woman")["rate"] == row(high, "man")["rate"] == 0.8


def test_a_gap_that_persists_between_candidates_of_similar_fit():
    records = (
        people("woman", 20, 4, fit=55.0)
        + people("man", 20, 14, fit=55.0)
        + people("woman", 5, 5, fit=80.0)
    )
    check = m.conditional_bands(records, GROUPS)
    assert check["verdict"] == "persists_within_bands"
    assert row(check["bands"][1], "woman")["outside_band"]
    assert row(check["bands"][2], "woman")["suppressed"]


def test_no_gap_and_cannot_tell():
    even = people("woman", 20, 10, fit=50.0) + people("man", 20, 10, fit=50.0)
    assert m.conditional_bands(even, GROUPS)["verdict"] == "no_gap"
    spread = (
        people("woman", 6, 1, fit=20.0)
        + people("woman", 6, 1, fit=50.0)
        + people("man", 6, 5, fit=20.0)
        + people("man", 6, 5, fit=50.0)
        + people("woman", 1, 0, fit=None)
    )
    check = m.conditional_bands(spread, GROUPS)
    assert check["verdict"] == "cannot_tell" and check["without_fit"] == 1
