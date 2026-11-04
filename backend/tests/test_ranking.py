"""Pure ranking functions: bands, tiers, order, ties, sensitivity, explanations, suggestions."""

from agents.ranking.rank import (
    CONFIG,
    INSUFFICIENT,
    POSSIBLE,
    STRONG,
    UNLIKELY,
    CandidateInput,
    DimInput,
    assign_tie_groups,
    assign_tier,
    dimension_range,
    rank_candidates,
    uncertainty_band,
)

WEIGHTS = {"a": 0.4, "b": 0.3, "c": 0.2, "d": 0.1}


def make(app_id, levels, conf=0.8, flags=None, must=("b",)):
    """levels: dict key -> level (None = no evidence). conf: one value or a dict by key."""
    dims = []
    for key, weight in WEIGHTS.items():
        level = levels[key]
        c = conf.get(key, 0.8) if isinstance(conf, dict) else conf
        dims.append(
            DimInput(key, key.upper(), weight, level, None if level is None else c, key in must)
        )
    total = sum(d.weight for d in dims)
    fit = round(sum(d.weight * (d.level or 0) for d in dims) / total / 5 * 100, 1)
    coverage = round(sum(d.weight for d in dims if d.level is not None) / total, 3)
    return CandidateInput(app_id, fit, coverage, dims, flags or [])


def lv(a, b, c, d):
    return {"a": a, "b": b, "c": c, "d": d}


# ---------- bands ----------
def test_confident_scored_dimension_has_no_range():
    assert dimension_range(DimInput("a", "A", 1, 3, 0.5)) == (3, 3)


def test_low_confidence_widens_by_one_each_way():
    assert dimension_range(DimInput("a", "A", 1, 3, 0.49)) == (2, 4)


def test_widening_is_clamped_to_the_level_scale():
    assert dimension_range(DimInput("a", "A", 1, 5, 0.1)) == (4, 5)
    assert dimension_range(DimInput("a", "A", 1, 1, 0.1)) == (0, 2)


def test_null_dimension_ranges_from_zero_to_two():
    assert dimension_range(DimInput("a", "A", 1, None)) == (0, 2)


def test_band_for_confident_candidate_is_a_point():
    c = make(1, lv(4, 4, 4, 4))
    assert uncertainty_band(c.dimensions, c.fit_adjusted) == (80.0, 80.0)


def test_band_uses_weights():
    c = make(1, lv(4, 4, 4, 4), conf={"a": 0.2})  # a (weight 0.4) is 3-5: plus or minus 8 points
    low, high = uncertainty_band(c.dimensions, c.fit_adjusted)
    assert (low, high) == (72.0, 88.0)


def test_band_with_null_dimension():
    c = make(1, lv(5, 5, 5, None))  # d (weight 0.1) is 0-2
    low, high = uncertainty_band(c.dimensions, c.fit_adjusted)
    assert (low, high) == (90.0, 94.0)


def test_band_is_clamped_to_0_100_and_contains_the_fit():
    c = make(1, lv(5, 5, 5, 5), conf=0.1)
    low, high = uncertainty_band(c.dimensions, c.fit_adjusted)
    assert high == 100.0 and low <= c.fit_adjusted <= high
    zero = make(2, lv(None, None, None, None))
    assert uncertainty_band(zero.dimensions, zero.fit_adjusted)[0] == 0.0


# ---------- tiers ----------
def test_tier_rules():
    assert assign_tier(70, 80, 1.0, []) == STRONG
    assert assign_tier(64.9, 80, 1.0, []) == POSSIBLE
    assert assign_tier(40, 50, 1.0, []) == POSSIBLE
    assert assign_tier(30, 49.9, 1.0, []) == UNLIKELY


def test_must_have_gap_blocks_strong_but_not_possible():
    assert assign_tier(80, 90, 1.0, [{"type": "must_have_gap"}]) == POSSIBLE


def test_low_coverage_overrides_other_tiers():
    assert assign_tier(70, 90, 0.49, []) == INSUFFICIENT
    assert assign_tier(0, 10, 0.3, []) == INSUFFICIENT
    assert assign_tier(70, 90, 0.5, []) == STRONG


# ---------- order and ties ----------
def test_order_is_by_tier_then_fit_then_coverage_then_id():
    strong = make(5, lv(5, 5, 5, 5))
    possible = make(3, lv(3, 3, 3, 3))
    unlikely = make(4, lv(1, 1, 1, 1))
    thin = make(2, lv(5, None, None, None))
    ranked = rank_candidates([unlikely, possible, thin, strong])
    assert [r["application_id"] for r in ranked] == [5, 3, 2, 4]
    assert [r["tier"] for r in ranked] == [STRONG, POSSIBLE, INSUFFICIENT, UNLIKELY]
    assert [r["rank"] for r in ranked] == [1, 2, 3, 4]


def test_equal_scores_break_by_application_id():
    a, b = make(9, lv(4, 4, 4, 4)), make(2, lv(4, 4, 4, 4))
    assert [r["application_id"] for r in rank_candidates([a, b])] == [2, 9]


def test_order_is_deterministic():
    cands = [make(i, lv(1 + i % 5, 2 + i % 4, 3, 1 + i % 3)) for i in range(1, 9)]
    first = rank_candidates(cands)
    assert rank_candidates(list(reversed(cands))) == first


def test_overlapping_bands_in_one_tier_share_a_tie_group():
    items = [
        {"tier": STRONG, "band": [80, 90]},
        {"tier": STRONG, "band": [70, 82]},
        {"tier": STRONG, "band": [50, 60]},
    ]
    assign_tie_groups(items)
    assert items[0]["tie_group"] == items[1]["tie_group"] is not None
    assert items[2]["tie_group"] is None


def test_chain_of_overlaps_forms_one_group_and_groups_get_distinct_ids():
    items = [
        {"tier": POSSIBLE, "band": [80, 90]},
        {"tier": POSSIBLE, "band": [70, 82]},
        {"tier": POSSIBLE, "band": [60, 72]},
        {"tier": POSSIBLE, "band": [20, 30]},
        {"tier": POSSIBLE, "band": [10, 22]},
    ]
    assign_tie_groups(items)
    assert [i["tie_group"] for i in items] == [1, 1, 1, 2, 2]


def test_tiers_never_tie_across_each_other():
    items = [{"tier": STRONG, "band": [70, 90]}, {"tier": POSSIBLE, "band": [60, 80]}]
    assign_tie_groups(items)
    assert items[0]["tie_group"] is None and items[1]["tie_group"] is None


def test_near_identical_candidates_are_tied_in_ranking():
    a = make(1, lv(4, 4, 4, 4), conf=0.3)
    b = make(2, lv(4, 4, 4, 3), conf=0.3)
    ranked = rank_candidates([a, b])
    assert ranked[0]["tie_group"] == ranked[1]["tie_group"] is not None


# ---------- sensitivity ----------
def _field():
    return [
        make(1, lv(5, 5, 5, 5)),
        make(2, lv(5, 5, 4, 4)),
        make(3, lv(3, 4, 3, 2)),
        make(4, lv(4, 3, 3, 5)),
        make(5, lv(2, 2, 2, 2)),
    ]


def test_sensitivity_is_repeatable_for_the_same_input():
    first = [(r["application_id"], r["stability"]) for r in rank_candidates(_field())]
    second = [(r["application_id"], r["stability"]) for r in rank_candidates(_field())]
    assert first == second


def test_stability_range_contains_the_baseline_rank_and_label_matches_spread():
    for item in rank_candidates(_field()):
        s = item["stability"]
        assert s["min_rank"] <= item["rank"] <= s["max_rank"]
        spread = s["max_rank"] - s["min_rank"]
        expected = "stable" if spread <= 1 else "moderate" if spread <= 3 else "sensitive"
        assert s["label"] == expected


def test_clear_leader_and_trailer_are_stable():
    ranked = {r["application_id"]: r for r in rank_candidates(_field())}
    assert ranked[1]["stability"]["label"] == "stable"
    assert ranked[5]["stability"]["label"] == "stable"


def test_candidates_that_trade_places_under_reweighting_are_not_stable():
    # a beats b on dimension a (weight .4), b beats a on c and d; only a nudge decides the order
    a = make(1, lv(5, 3, 2, 2))
    b = make(2, lv(4, 3, 3, 3))
    cfg = {**CONFIG, "sensitivity_jitter": 0.6}
    ranked = rank_candidates([a, b], config=cfg)
    assert any(r["stability"]["max_rank"] != r["stability"]["min_rank"] for r in ranked)


# ---------- explanations ----------
def test_top_contributors_are_weight_times_level():
    c = make(1, lv(2, 5, 5, 5))  # contributions: a .8, b 1.5, c 1.0, d .5
    item = rank_candidates([c])[0]
    names = [t["key"] for t in item["explanation"]["top_contributors"]]
    assert names == ["b", "c", "a"]


def test_separating_dimensions_against_the_candidate_above():
    top = make(1, lv(5, 5, 5, 5))
    second = make(2, lv(5, 2, 4, 5))  # differs on b (-3 x .3 = -.9) and c (-1 x .2 = -.2)
    ranked = rank_candidates([top, second])
    assert ranked[0]["explanation"]["separating_dimensions"] == []
    sep = ranked[1]["explanation"]["separating_dimensions"]
    assert [s["key"] for s in sep] == ["b", "c"]
    assert sep[0]["weighted_difference"] < 0
    assert sep[0]["level"] == 2 and sep[0]["level_above"] == 5


def test_explanation_lists_gaps_and_contradicted_claims():
    flags = [
        {"type": "must_have_gap", "dimension_key": "b", "detail": "gap"},
        {"type": "contradicted_claim", "claim_id": "exp-0", "detail": "x"},
    ]
    item = rank_candidates([make(1, lv(5, 1, 5, 5), flags=flags)])[0]
    assert len(item["explanation"]["must_have_gaps"]) == 1
    assert len(item["explanation"]["contradicted_claims"]) == 1
    assert item["explanation"]["coverage"] == 1.0


def test_ownership_checks_are_explained_and_do_not_change_the_tier():
    flag = {"type": "ownership_check", "claim_id": "proj-0", "detail": "Check with candidate"}
    plain = rank_candidates([make(1, lv(5, 5, 5, 5))])[0]
    flagged = rank_candidates([make(1, lv(5, 5, 5, 5), flags=[flag])])[0]
    assert flagged["tier"] == plain["tier"] and flagged["band"] == plain["band"]
    assert len(flagged["explanation"]["ownership_checks"]) == 1
    assert flagged["explanation"]["contradicted_claims"] == []
    assert any("Check with candidate" in r for r in flagged["suggestion_reasons"])


# ---------- suggested shortlist ----------
def test_all_strong_matches_are_suggested_even_beyond_the_target():
    cands = [make(i, lv(5, 5, 5, 5)) for i in range(1, 5)]
    ranked = rank_candidates(cands, shortlist_target=2)
    assert sum(r["suggested"] for r in ranked) == 4


def test_possible_matches_fill_up_to_the_target_in_rank_order():
    cands = [make(1, lv(5, 5, 5, 5))] + [make(i, lv(3, 3, 3, 3 - i % 2)) for i in range(2, 8)]
    ranked = rank_candidates(cands, shortlist_target=3)
    suggested = [r["application_id"] for r in ranked if r["suggested"]]
    assert len(suggested) == 3 and suggested[0] == 1
    assert suggested == [r["application_id"] for r in ranked][:3]


def test_unlikely_and_insufficient_are_never_suggested():
    ranked = rank_candidates([make(1, lv(1, 1, 1, 1)), make(2, lv(5, None, None, None))])
    assert not any(r["suggested"] for r in ranked)


def test_contradicted_flag_is_given_as_a_reason_to_check():
    flag = [{"type": "contradicted_claim", "claim_id": "exp-1", "detail": "x"}]
    ranked = rank_candidates([make(1, lv(5, 5, 5, 5), flags=flag), make(2, lv(5, 5, 5, 5))])
    flagged = next(r for r in ranked if r["application_id"] == 1)
    clean = next(r for r in ranked if r["application_id"] == 2)
    assert flagged["suggested"] and any(
        s.startswith("Check:") for s in flagged["suggestion_reasons"]
    )
    assert not any(s.startswith("Check:") for s in clean["suggestion_reasons"])


GAP = [{"type": "must_have_gap", "dimension_key": "b", "detail": "Must-have 'B': level 1"}]


def test_a_candidate_with_a_must_have_gap_is_never_suggested():
    # possible match with a gap, alone: the target is not met, so they go to the consider group
    gap = make(1, lv(4, 1, 4, 4), flags=GAP)
    ranked = rank_candidates([gap], shortlist_target=3)
    assert ranked[0]["tier"] == POSSIBLE
    assert ranked[0]["suggested"] is False
    assert ranked[0]["consider_with_gaps"] is True
    assert ranked[0]["gaps"] == ["B"]
    assert any("Consider, with gaps" in r and "B" in r for r in ranked[0]["suggestion_reasons"])


def test_gap_candidates_are_not_listed_when_the_target_is_met_without_them():
    cands = [make(1, lv(4, 1, 4, 4), flags=GAP)] + [make(i, lv(3, 3, 3, 3)) for i in (2, 3)]
    ranked = rank_candidates(cands, shortlist_target=2)
    by_id = {r["application_id"]: r for r in ranked}
    assert [i for i, r in by_id.items() if r["suggested"]] == [2, 3]
    assert not by_id[1]["consider_with_gaps"] and not by_id[1]["suggested"]


def test_gap_candidates_fill_only_the_shortfall_in_rank_order():
    gap_cands = [make(i, lv(5 - i % 2, 1, 4, 4), flags=GAP) for i in (1, 2, 3)]
    ranked = rank_candidates([make(9, lv(3, 3, 3, 3)), *gap_cands], shortlist_target=3)
    suggested = [r["application_id"] for r in ranked if r["suggested"]]
    consider = [r["application_id"] for r in ranked if r["consider_with_gaps"]]
    assert suggested == [9]
    assert len(consider) == 2
    order = [r["application_id"] for r in ranked if r["application_id"] != 9]
    assert consider == order[:2]


def test_empty_input_gives_empty_ranking():
    assert rank_candidates([]) == []


def test_summarise_matches_the_stored_fit_and_coverage():
    from agents.ranking.rank import summarise

    c = make(1, lv(4, None, 3, 5))
    assert summarise(c.dimensions) == (c.fit_adjusted, c.coverage)
    assert summarise([]) == (0.0, 0.0)
