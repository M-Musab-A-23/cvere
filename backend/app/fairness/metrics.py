"""Fairness statistics: pure functions, no database (docs/fairness.md explains every formula).

The input is one `Record` per candidate who was considered at a step of the pipeline: the
candidate's answer to one question (the group), whether they were selected at the step, and
their CV fit and interview level for context. Everything else here is arithmetic on those.

Rules that hold in every output:
- a group with fewer than MIN_GROUP people is "insufficient sample": no numbers are shown for
  it and it takes part in no comparison;
- "prefer_not" and "no answer" are never comparison groups; prefer_not is reported as a count
  (itself suppressed under MIN_GROUP);
- with fewer than two groups left there is nothing to compare: "not enough data to compare".
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction

MIN_GROUP = 10
IMPACT_LOW = Fraction(4, 5)  # the four-fifths rule
IMPACT_HIGH = Fraction(5, 4)
P_THRESHOLD = 0.05
PREFER_NOT = "prefer_not"
INSUFFICIENT = "insufficient sample"
NOT_ENOUGH = "not enough data to compare"
# fit_adjusted bands for the conditional check: [low, high), the last one includes 100
BANDS = (("0-40", 0.0, 40.0), ("40-65", 40.0, 65.0), ("65-100", 65.0, 100.0))
# Relative tolerance when collecting the tables "at least as extreme" in Fisher's test, so that
# tables with the same probability are not lost to rounding (as R and SciPy do).
_FISHER_TOLERANCE = 1 + 1e-7


@dataclass(frozen=True)
class Record:
    group: str | None  # the answer; None when the candidate did not answer
    selected: bool
    fit: float | None = None  # Assessment.fit_adjusted, 0-100
    interview_level: float | None = None  # mean level of the submitted scorecards, 1-5


# ---------- the building blocks ----------
def selection_rate(selected: int, considered: int) -> Fraction | None:
    """selected / considered, exactly. None when nobody was considered."""
    if considered <= 0:
        return None
    return Fraction(selected, considered)


def impact_ratio(rate: Fraction | None, highest: Fraction | None) -> Fraction | None:
    """A group's rate over the highest group's rate. None when it cannot be formed (nobody in any
    group was selected, so there is no gap to measure)."""
    if rate is None or not highest:
        return None
    return rate / highest


def outside_band(ratio: Fraction | float | None) -> bool:
    """True when the impact ratio is outside 0.8 to 1.25. The bounds themselves are inside."""
    if ratio is None:
        return False
    ratio = Fraction(ratio)
    return ratio < IMPACT_LOW or ratio > IMPACT_HIGH


def _hypergeometric(x: int, row: int, column: int, total: int) -> Fraction:
    """P(X = x) for the top-left cell of a 2x2 table with the given margins."""
    return Fraction(
        math.comb(column, x) * math.comb(total - column, row - x), math.comb(total, row)
    )


def fisher_exact(a: int, b: int, c: int, d: int) -> float:
    """Two-sided p-value of Fisher's exact test for the table [[a, b], [c, d]]: the probability,
    with the margins fixed, of a table at least as unlikely as the one observed. Exact integer
    arithmetic with math.comb; no SciPy."""
    if min(a, b, c, d) < 0:
        raise ValueError("cell counts cannot be negative")
    row, column, total = a + b, a + c, a + b + c + d
    if total == 0:
        return 1.0
    observed = _hypergeometric(a, row, column, total)
    low, high = max(0, row + column - total), min(row, column)
    p = sum(
        (
            prob
            for x in range(low, high + 1)
            if (prob := _hypergeometric(x, row, column, total)) <= observed * _FISHER_TOLERANCE
        ),
        Fraction(0),
    )
    return min(1.0, float(p))


def mean_of(values: Iterable[float | None]) -> tuple[float | None, int]:
    """(mean, count) of the values that are not None."""
    present = [v for v in values if v is not None]
    if not present:
        return None, 0
    return sum(present) / len(present), len(present)


def band_of(fit: float | None) -> str | None:
    if fit is None:
        return None
    for label, low, high in BANDS:
        if low <= fit < high or (high == 100.0 and fit == 100.0):
            return label
    return None


def _round(value: Fraction | float | None, places: int) -> float | None:
    return None if value is None else round(float(value), places)


def _prefer_not(count: int) -> dict:
    """The prefer_not count, suppressed like any group when it is under MIN_GROUP."""
    if 0 < count < MIN_GROUP:
        return {"count": None, "suppressed": True, "reason": INSUFFICIENT}
    return {"count": count, "suppressed": False, "reason": None}


# ---------- comparing the groups of one question at one step ----------
def compare(records: Sequence[Record], groups: Sequence[str]) -> dict:
    """The table for one question at one step.

    `groups` are the question's answer categories other than prefer_not, in display order.
    Returns {"status", "groups": [row per group], "prefer_not": {...}, "flags": [...]}; status is
    "ok" or NOT_ENOUGH."""
    by_group: dict[str, list[Record]] = {g: [] for g in groups}
    prefer_not = 0
    for record in records:
        if record.group == PREFER_NOT:
            prefer_not += 1
        elif record.group in by_group:
            by_group[record.group].append(record)

    reported = [g for g in groups if len(by_group[g]) >= MIN_GROUP]
    rates = {
        g: selection_rate(sum(r.selected for r in by_group[g]), len(by_group[g])) for g in reported
    }
    comparable = len(reported) >= 2
    highest = max(rates.values()) if comparable else None
    total_selected = sum(sum(r.selected for r in by_group[g]) for g in reported)
    total_considered = sum(len(by_group[g]) for g in reported)

    rows, flags = [], []
    for group in groups:
        members = by_group[group]
        if group not in rates:
            rows.append({"group": group, "suppressed": True, "reason": INSUFFICIENT})
            continue
        considered = len(members)
        selected = sum(r.selected for r in members)
        rate = rates[group]
        ratio = impact_ratio(rate, highest) if comparable else None
        p_value = (
            fisher_exact(
                selected,
                considered - selected,
                total_selected - selected,
                (total_considered - considered) - (total_selected - selected),
            )
            if comparable
            else None
        )
        fit, fit_n = mean_of(r.fit for r in members)
        level, level_n = mean_of(r.interview_level for r in members)
        row = {
            "group": group,
            "suppressed": False,
            "reason": None,
            "considered": considered,
            "selected": selected,
            "rate": _round(rate, 4),
            "impact_ratio": _round(ratio, 4),
            "highest": comparable and rate == highest,
            "outside_band": outside_band(ratio),
            "p_value": _round(p_value, 6),
            "significant": p_value is not None and p_value < P_THRESHOLD,
            "mean_fit": _round(fit, 1),
            "fit_count": fit_n,
            "mean_interview_level": _round(level, 2),
            "interview_count": level_n,
        }
        rows.append(row)
        if row["outside_band"]:
            flags.append(
                {
                    "group": group,
                    "impact_ratio": row["impact_ratio"],
                    "p_value": row["p_value"],
                    "significant": row["significant"],
                }
            )
    return {
        "status": "ok" if comparable else NOT_ENOUGH,
        "groups": rows,
        "prefer_not": _prefer_not(prefer_not),
        "flags": flags,
    }


def conditional_bands(records: Sequence[Record], groups: Sequence[str]) -> dict:
    """The same comparison within each fit_adjusted band, to tell a gap that the evidence
    explains (candidates of one group had lower fit, and within a band the rates are alike) from
    one it does not (the gap is there between candidates of similar fit).

    verdict:
    - "no_gap": the overall comparison raised no flag;
    - "persists_within_bands": a band raised a flag;
    - "explained_by_fit": flagged overall, at least one band could be compared and none raised a
      flag;
    - "cannot_tell": flagged overall but no band has two groups of MIN_GROUP or more.
    """
    overall = compare(records, groups)
    bands = []
    for label, _low, _high in BANDS:
        inside = [r for r in records if band_of(r.fit) == label]
        bands.append({"band": label, **compare(inside, groups)})
    compared = [b for b in bands if b["status"] == "ok"]
    if not overall["flags"]:
        verdict = "no_gap"
    elif any(b["flags"] for b in compared):
        verdict = "persists_within_bands"
    elif compared:
        verdict = "explained_by_fit"
    else:
        verdict = "cannot_tell"
    no_fit = sum(1 for r in records if r.fit is None)
    return {"verdict": verdict, "bands": bands, "without_fit": no_fit}
