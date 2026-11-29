"""Rank the assessed candidates of one job and say how much the ranking can be trusted.

Pure functions: no database, no model. The input is what assessment stored; the output is plain
data the backend stores as a snapshot.

Uncertainty band
    A band [low, high] on `fit_adjusted` (0-100). Each rubric dimension has a level L
    (1-5, or None). Its effective range is:
      - scored, confidence >= 0.5: [L, L]
      - scored, confidence < 0.5 (or not recorded): [L - 1, L + 1], clamped to 0-5
      - null (no evidence found; the CV may simply not show it): [0, 2]
    low and high are the weighted sums of those ranges, scaled like fit_adjusted
    (sum(weight x level) / total weight / 5 x 100) and clamped to 0-100. The band always contains
    `fit_adjusted`.

Tiers (thresholds in CONFIG)
    insufficient_evidence  coverage < 0.5. Checked first and overrides every other tier.
    strong_match           low >= 65 and no must_have_gap flag
    possible_match         high >= 50 and not strong_match
    unlikely_match         everything else
    Tiers are ordered strong, possible, insufficient, unlikely: a candidate we could not read
    well deserves a look before one we read well and who does not fit.

Order
    tier, then fit_adjusted descending, then coverage descending, then application id.

Tie groups
    Adjacent candidates in the same tier whose bands overlap share a tie_group id, so the UI shows
    them as tied. Overlap is checked between neighbours, so a chain A-B-C can form one group
    although A and C do not overlap each other.

Weight sensitivity
    The ranking is recomputed `sensitivity_runs` times with every rubric weight multiplied by a
    random factor in [0.85, 1.15] and renormalised (fixed seed, so the result is repeatable).
    Per candidate: the lowest and highest rank seen (the unperturbed ranking is included) and a
    label: stable (spread <= 1), moderate (<= 3), sensitive (more).

Suggested shortlist
    Every strong_match, then possible_match candidates without a must_have_gap flag in rank order
    until `shortlist_target` people are suggested. A candidate with a must-have gap is never
    suggested automatically. If the target is still not met, possible_match candidates with a gap
    fill the remaining places in a separate group, "Consider, with gaps" (`consider_with_gaps`),
    each with the gap named. A suggested candidate with a contradicted-claim flag carries that
    flag as a reason to check.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

MAX_LEVEL = 5

CONFIG = {
    "low_confidence": 0.5,  # below this a scored level is widened by one step each way
    "low_confidence_step": 1,
    "null_high_level": 2,  # a dimension without evidence might be this good
    "strong_low_bound": 65.0,
    "possible_high_bound": 50.0,
    "insufficient_coverage": 0.5,
    "sensitivity_runs": 50,
    "sensitivity_jitter": 0.15,
    "sensitivity_seed": 6,
    "stable_spread": 1,
    "moderate_spread": 3,
    "explain_top": 3,
    "explain_separating": 2,
    "default_shortlist_target": 5,
}

STRONG = "strong_match"
POSSIBLE = "possible_match"
INSUFFICIENT = "insufficient_evidence"
UNLIKELY = "unlikely_match"
TIER_ORDER = {STRONG: 0, POSSIBLE: 1, INSUFFICIENT: 2, UNLIKELY: 3}


@dataclass
class DimInput:
    key: str
    name: str
    weight: float
    level: int | None
    confidence: float | None = None
    must_have: bool = False


@dataclass
class CandidateInput:
    application_id: int
    fit_adjusted: float
    coverage: float
    dimensions: list[DimInput]
    flags: list[dict] = field(default_factory=list)
    fit: float | None = None  # weighted mean of scored dimensions, shown for reference


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def dimension_range(dim: DimInput, config: dict = CONFIG) -> tuple[float, float]:
    """The lowest and highest level this dimension could plausibly have."""
    if dim.level is None:
        return 0.0, float(config["null_high_level"])
    unsure = dim.confidence is None or dim.confidence < config["low_confidence"]
    step = config["low_confidence_step"] if unsure else 0
    return _clamp(dim.level - step, 0, MAX_LEVEL), _clamp(dim.level + step, 0, MAX_LEVEL)


def _scaled(points: float, total: float) -> float:
    return _clamp(points / total / MAX_LEVEL * 100, 0.0, 100.0) if total else 0.0


def uncertainty_band(
    dims: list[DimInput], fit_adjusted: float, config: dict = CONFIG
) -> tuple[float, float]:
    total = sum(d.weight for d in dims)
    ranges = [dimension_range(d, config) for d in dims]
    low = _scaled(sum(d.weight * r[0] for d, r in zip(dims, ranges, strict=True)), total)
    high = _scaled(sum(d.weight * r[1] for d, r in zip(dims, ranges, strict=True)), total)
    return round(min(low, fit_adjusted), 1), round(max(high, fit_adjusted), 1)


def has_flag(flags: list[dict], kind: str) -> bool:
    return any(f.get("type") == kind for f in flags)


def assign_tier(low: float, high: float, coverage: float, flags: list[dict], config=CONFIG) -> str:
    if coverage < config["insufficient_coverage"]:
        return INSUFFICIENT
    if low >= config["strong_low_bound"] and not has_flag(flags, "must_have_gap"):
        return STRONG
    if high >= config["possible_high_bound"]:
        return POSSIBLE
    return UNLIKELY


def _sort_key(item: dict):
    return (
        TIER_ORDER[item["tier"]],
        -item["fit_adjusted"],
        -item["coverage"],
        item["application_id"],
    )


def _score(candidate: CandidateInput, weights: dict[str, float] | None, config: dict) -> dict:
    """Score one candidate; `weights` (by dimension key) replaces the stored weights."""
    if weights is None:
        dims = candidate.dimensions
        fit_adjusted, coverage = candidate.fit_adjusted, candidate.coverage
    else:
        dims = [
            DimInput(
                d.key, d.name, weights.get(d.key, d.weight), d.level, d.confidence, d.must_have
            )
            for d in candidate.dimensions
        ]
        total = sum(d.weight for d in dims)
        fit_adjusted = round(_scaled(sum(d.weight * (d.level or 0) for d in dims), total), 1)
        scored = sum(d.weight for d in dims if d.level is not None)
        coverage = round(scored / total, 3) if total else 0.0
    low, high = uncertainty_band(dims, fit_adjusted, config)
    return {
        "application_id": candidate.application_id,
        "fit_adjusted": fit_adjusted,
        "coverage": coverage,
        "band": [low, high],
        "tier": assign_tier(low, high, coverage, candidate.flags, config),
    }


def order_candidates(scored: list[dict]) -> list[dict]:
    return sorted(scored, key=_sort_key)


def assign_tie_groups(ordered: list[dict]) -> None:
    """Mark neighbours in one tier with overlapping bands with a shared tie_group id."""
    for item in ordered:
        item["tie_group"] = None
    group = 0
    for previous, current in zip(ordered, ordered[1:], strict=False):
        same_tier = previous["tier"] == current["tier"]
        overlap = (
            previous["band"][0] <= current["band"][1] and current["band"][0] <= previous["band"][1]
        )
        if same_tier and overlap:
            if previous["tie_group"] is None:
                group += 1
                previous["tie_group"] = group
            current["tie_group"] = previous["tie_group"]


def weight_sensitivity(
    candidates: list[CandidateInput], baseline: dict[int, int], config: dict = CONFIG
) -> dict[int, dict]:
    """Min and max rank per application id over perturbed-weight re-rankings."""
    rng = random.Random(config["sensitivity_seed"])
    base_weights: dict[str, float] = {}
    for c in candidates:
        for d in c.dimensions:
            base_weights.setdefault(d.key, d.weight)
    keys = sorted(base_weights)
    low = dict(baseline)
    high = dict(baseline)
    jitter = config["sensitivity_jitter"]
    for _ in range(config["sensitivity_runs"]):
        raw = {k: base_weights[k] * rng.uniform(1 - jitter, 1 + jitter) for k in keys}
        total = sum(raw.values()) or 1.0
        weights = {k: v / total for k, v in raw.items()}
        scored = [_score(c, weights, config) for c in candidates]
        for position, item in enumerate(order_candidates(scored), start=1):
            app_id = item["application_id"]
            low[app_id] = min(low[app_id], position)
            high[app_id] = max(high[app_id], position)
    out = {}
    for app_id in baseline:
        spread = high[app_id] - low[app_id]
        if spread <= config["stable_spread"]:
            label = "stable"
        elif spread <= config["moderate_spread"]:
            label = "moderate"
        else:
            label = "sensitive"
        out[app_id] = {"min_rank": low[app_id], "max_rank": high[app_id], "label": label}
    return out


def summarise(dims: list[DimInput]) -> tuple[float, float]:
    """fit_adjusted and coverage from the levels, for assessments that never stored them."""
    total = sum(d.weight for d in dims)
    scored = sum(d.weight for d in dims if d.level is not None)
    fit = round(_scaled(sum(d.weight * (d.level or 0) for d in dims), total), 1)
    return fit, (round(scored / total, 3) if total else 0.0)


def _contribution(dim: DimInput) -> float:
    return dim.weight * (dim.level or 0)


def explain(candidate: CandidateInput, above: CandidateInput | None, config: dict = CONFIG) -> dict:
    """Why this candidate sits where it does, and what separates them from the one above."""
    top = sorted(candidate.dimensions, key=lambda d: (-_contribution(d), d.key))
    top = [d for d in top if d.level][: config["explain_top"]]
    separating = []
    if above is not None:
        theirs = {d.key: d for d in above.dimensions}
        diffs = []
        for d in candidate.dimensions:
            other = theirs.get(d.key)
            other_level = (other.level or 0) if other else 0
            delta = d.weight * ((d.level or 0) - other_level)
            if delta:
                diffs.append((abs(delta), d, other_level, delta))
        diffs.sort(key=lambda t: (-t[0], t[1].key))
        for _, d, other_level, delta in diffs[: config["explain_separating"]]:
            separating.append(
                {
                    "key": d.key,
                    "name": d.name,
                    "level": d.level,
                    "level_above": other_level or None,
                    "weighted_difference": round(delta, 3),
                }
            )
    gaps = [f for f in candidate.flags if f.get("type") == "must_have_gap"]
    names = {d.key: d.name for d in candidate.dimensions}
    return {
        "top_contributors": [
            {
                "key": d.key,
                "name": d.name,
                "level": d.level,
                "weight": d.weight,
                "contribution": round(_contribution(d), 3),
            }
            for d in top
        ],
        "separating_dimensions": separating,
        "must_have_gaps": gaps,
        "gap_dimensions": [
            names.get(f.get("dimension_key")) or f.get("dimension_key") or "a must-have"
            for f in gaps
        ],
        "contradicted_claims": [
            f for f in candidate.flags if f.get("type") == "contradicted_claim"
        ],
        "ownership_checks": [f for f in candidate.flags if f.get("type") == "ownership_check"],
        "coverage": candidate.coverage,
    }


def suggest(ordered: list[dict], target: int) -> None:
    """Set `suggested`, `suggestion_reasons`, `consider_with_gaps` and `gaps` on each item."""
    suggested = 0
    for item in ordered:
        item["suggested"] = False
        item["suggestion_reasons"] = []
        item["consider_with_gaps"] = False
        item["gaps"] = item["explanation"]["gap_dimensions"]
        if item["gaps"]:
            continue
        pick = item["tier"] == STRONG or (item["tier"] == POSSIBLE and suggested < target)
        if not pick:
            continue
        item["suggested"] = True
        suggested += 1
        if item["tier"] == STRONG:
            item["suggestion_reasons"].append("Strong match: even the cautious estimate is high")
        else:
            item["suggestion_reasons"].append("Possible match: filling the shortlist target")
        contradicted = item["explanation"]["contradicted_claims"]
        if contradicted:
            item["suggestion_reasons"].append(
                f"Check: the CV contradicts itself on {len(contradicted)} claim(s)"
            )
        ownership = item["explanation"]["ownership_checks"]
        if ownership:
            item["suggestion_reasons"].append(
                f"Check with candidate: ownership of {len(ownership)} linked repository(ies) "
                "is not confirmed"
            )
    for item in ordered:
        if suggested >= target:
            break
        if item["gaps"] and item["tier"] == POSSIBLE:
            item["consider_with_gaps"] = True
            suggested += 1
            item["suggestion_reasons"].append(
                "Consider, with gaps: must-have gap on " + ", ".join(item["gaps"])
            )


def rank_candidates(
    candidates: list[CandidateInput],
    shortlist_target: int | None = None,
    config: dict = CONFIG,
) -> list[dict]:
    """The ranked list, best first. Each item is a plain dict ready to store as JSON."""
    target = config["default_shortlist_target"] if shortlist_target is None else shortlist_target
    by_id = {c.application_id: c for c in candidates}
    ordered = order_candidates([_score(c, None, config) for c in candidates])
    for position, item in enumerate(ordered, start=1):
        item["rank"] = position
    assign_tie_groups(ordered)
    stability = weight_sensitivity(
        candidates, {i["application_id"]: i["rank"] for i in ordered}, config
    )
    for index, item in enumerate(ordered):
        candidate = by_id[item["application_id"]]
        above = by_id[ordered[index - 1]["application_id"]] if index else None
        item["stability"] = stability[item["application_id"]]
        item["flags"] = candidate.flags
        item["fit"] = candidate.fit
        item["explanation"] = explain(candidate, above, config)
    suggest(ordered, target)
    return ordered
