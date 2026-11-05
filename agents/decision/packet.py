"""The decision packet: the CV-based assessment and the interview evidence side by side.

Pure functions over plain data; nothing here reads the database or calls a model. The service
(backend/app/decision_service.py) gathers the inputs and stores the result as a snapshot with
the decision.

Combined level of a dimension
    With interview levels:  round(INTERVIEW_WEIGHT x interview mean + CV_WEIGHT x CV level, 1)
    With interview levels and no CV level:  the interview mean alone
    Without interview levels:  the CV level (None when there is none either)
The weights (0.6 interview, 0.4 CV) are settings (`decision_interview_weight`,
`decision_cv_weight`): a structured interview is a stronger signal of what a person can do than
a CV, but the CV still carries what the interview did not cover. They are shown in the packet.

combined_fit is the assessment's own `fit_adjusted` formula (weight x level over the rubric,
0-100, an unscored dimension counting as 0) applied to the combined levels.

Open issues (what a human should look at before deciding)
    must_have_gap        a must-have dimension with no CV level or level 1 and no interview level
                         of 3 or more (an interview level of 3 or more resolves it);
    unaddressed_claim    a contradicted or ownership-check claim that no interview kit question
                         targeted, or that was targeted but no submitted scorecard has notes on
                         that question's dimension;
    interviewers_disagree  interviewers' levels for a dimension are 2 or more apart;
    bias_lint            a scorecard's notes or summary matched the fairness word lists.

The brief is built from these by rule, with no model: strengths are the top 3 combined
dimensions, concerns are the open issues and the lowest 2 combined dimensions (not already
strengths). Every line carries `refs` naming the dimension, claim or scorecard it comes from.
"""

from __future__ import annotations

from statistics import mean

from agents.assessment.aggregate import DimensionOutcome, fit_adjusted

INTERVIEW_WEIGHT = 0.6
CV_WEIGHT = 0.4
DISAGREEMENT = 2
GAP_RESOLVED_LEVEL = 3
MUST_HAVE_GAP_MAX_LEVEL = 1
STRENGTHS = 3
LOWEST = 2
RECOMMENDATIONS = ("strong_yes", "yes", "no", "strong_no")
POSITIVE = ("yes", "strong_yes")
NEGATIVE = ("no", "strong_no")


# ---------- levels ----------
def combine(
    interview_levels: list[int],
    cv_level: int | None,
    interview_weight: float = INTERVIEW_WEIGHT,
    cv_weight: float = CV_WEIGHT,
) -> float | None:
    """The combined level of one dimension (see the module docstring)."""
    if not interview_levels:
        return None if cv_level is None else float(cv_level)
    avg = mean(interview_levels)
    if cv_level is None:
        return round(avg, 1)
    return round(interview_weight * avg + cv_weight * cv_level, 1)


def _interview_ratings(key: str, cards: list[dict]) -> tuple[list[dict], list[dict]]:
    given, skipped = [], []
    for card in cards:
        rating = (card.get("ratings") or {}).get(key)
        if rating is None:
            continue
        entry = {
            "scorecard_id": card["id"],
            "interviewer": card["interviewer"],
            "stage": card.get("stage"),
            "level": rating.get("level"),
        }
        (given if rating.get("level") is not None else skipped).append(entry)
    return given, skipped


def _source(levels: list[int], cv_level: int | None, combined: float | None) -> str | None:
    if combined is None:
        return None
    if not levels:
        return "CV"
    return "interview and CV" if cv_level is not None else "interview"


def dimension_rows(
    dimensions: list[dict],
    cv: dict[str, dict],
    cards: list[dict],
    interview_weight: float = INTERVIEW_WEIGHT,
    cv_weight: float = CV_WEIGHT,
) -> list[dict]:
    """One row per rubric dimension: CV level and confidence, each interviewer's level and the
    mean, the spread and the combined level."""
    rows = []
    for dim in dimensions:
        key = dim["key"]
        given, skipped = _interview_ratings(key, cards)
        levels = [g["level"] for g in given]
        spread = (max(levels) - min(levels)) if len(levels) >= 2 else 0
        cv_row = cv.get(key) or {}
        cv_level = cv_row.get("level")
        combined = combine(levels, cv_level, interview_weight, cv_weight)
        rows.append(
            {
                "key": key,
                "name": dim.get("name", key),
                "weight": dim.get("weight", 0),
                "must_have": bool(dim.get("must_have")),
                "cv_level": cv_level,
                "cv_confidence": cv_row.get("confidence"),
                "cv_citations": cv_row.get("citations", 0),
                "interview": given,
                "not_assessed": skipped,
                "interview_mean": round(mean(levels), 2) if levels else None,
                "spread": spread,
                "disagree": spread >= DISAGREEMENT,
                "combined_level": combined,
                "combined_source": _source(levels, cv_level, combined),
            }
        )
    return rows


def combined_fit(rows: list[dict]) -> float:
    """fit_adjusted over the combined levels."""
    outcomes = [
        DimensionOutcome(
            dimension_key=r["key"],
            name=r["name"],
            weight=r["weight"],
            must_have=r["must_have"],
            level=r["combined_level"],  # a float here; the formula only multiplies it
            confidence=None,
        )
        for r in rows
    ]
    return fit_adjusted(outcomes)


# ---------- recommendations and the panel ----------
def recommendation_counts(cards: list[dict]) -> dict:
    counts = {r: 0 for r in RECOMMENDATIONS}
    for card in cards:
        if card.get("recommendation") in counts:
            counts[card["recommendation"]] += 1
    counts["total"] = sum(counts[r] for r in RECOMMENDATIONS)
    return counts


def panel_majority(counts: dict) -> str | None:
    """ "yes" or "no" when more interviewers recommended one side than the other; None on a tie
    or without scorecards."""
    positive = sum(counts.get(r, 0) for r in POSITIVE)
    negative = sum(counts.get(r, 0) for r in NEGATIVE)
    if positive > negative:
        return "yes"
    if negative > positive:
        return "no"
    return None


def against_panel(outcome: str, majority: str | None) -> bool:
    """An offer when most interviewers said no, or a rejection when most said yes. A hold never
    goes against the panel."""
    return (outcome == "offer" and majority == "no") or (outcome == "reject" and majority == "yes")


# ---------- open issues ----------
def _noted_dimensions(cards: list[dict]) -> set[str]:
    """Dimensions on which at least one submitted scorecard wrote a note."""
    return {
        key
        for card in cards
        for key, rating in (card.get("ratings") or {}).items()
        if (rating.get("notes") or "").strip()
    }


def open_issues(
    rows: list[dict],
    claims: list[dict],
    kit_questions: list[dict],
    cards: list[dict],
) -> list[dict]:
    """The unresolved matters, each with the dimension, claim or scorecard it refers to.

    `claims`: [{"claim_id", "type": "ownership_check" | "contradicted_claim", "text"}];
    `kit_questions`: [{"claim_id", "dimension_key"}] from the kits the interviews used."""
    issues = []
    for row in rows:
        if not row["must_have"]:
            continue
        gap = row["cv_level"] is None or row["cv_level"] <= MUST_HAVE_GAP_MAX_LEVEL
        resolved = any(i["level"] >= GAP_RESOLVED_LEVEL for i in row["interview"])
        if gap and not resolved:
            issues.append(
                {
                    "type": "must_have_gap",
                    "ref": {"dimension": row["key"]},
                    "detail": f"Must-have '{row['name']}' has no evidence of level "
                    f"{GAP_RESOLVED_LEVEL} or more from the CV or the interviews.",
                }
            )
    noted = _noted_dimensions(cards)
    for claim in claims:
        if claim.get("type") not in ("ownership_check", "contradicted_claim"):
            continue
        asked = [q for q in kit_questions if q.get("claim_id") == claim["claim_id"]]
        if any(q["dimension_key"] in noted for q in asked):
            continue
        why = "no interview question targeted it" if not asked else "no scorecard note answers it"
        label = "contradicted" if claim["type"] == "contradicted_claim" else "ownership check"
        issues.append(
            {
                "type": "unaddressed_claim",
                "ref": {"claim": claim["claim_id"]},
                "detail": f"Claim {claim['claim_id']} ({label}): {why}. "
                f"“{(claim.get('text') or '')[:120]}”",
            }
        )
    for row in rows:
        if row["disagree"]:
            levels = [i["level"] for i in row["interview"]]
            issues.append(
                {
                    "type": "interviewers_disagree",
                    "ref": {"dimension": row["key"]},
                    "detail": f"Interviewers disagree on '{row['name']}': levels "
                    f"{min(levels)} to {max(levels)}.",
                }
            )
    for card in cards:
        warnings = card.get("lint_warnings") or []
        if warnings:
            terms = ", ".join(sorted({w.get("term", "") for w in warnings}))
            issues.append(
                {
                    "type": "bias_lint",
                    "ref": {"scorecard": card["id"]},
                    "detail": f"A scorecard by {card['interviewer']} was submitted with "
                    f"bias-check warnings ({terms}).",
                }
            )
    return issues


# ---------- the brief ----------
def _evidence(row: dict) -> str:
    parts = [f"{len(row['interview'])} interview rating(s)"]
    if row["cv_level"] is not None:
        parts.append(f"CV level {row['cv_level']} from {row['cv_citations']} cited claim(s)")
    else:
        parts.append("no CV level")
    return ", ".join(parts)


def _dimension_line(row: dict) -> str:
    return f"{row['name']}: combined level {row['combined_level']:g} ({_evidence(row)})"


def brief(rows: list[dict], issues: list[dict]) -> dict:
    """Strengths and concerns as lines of {"text", "refs", "kind"}. Deterministic."""
    scored = [r for r in rows if r["combined_level"] is not None]
    order = {r["key"]: i for i, r in enumerate(rows)}
    best = sorted(scored, key=lambda r: (-r["combined_level"], -r["weight"], order[r["key"]]))
    strengths = best[:STRENGTHS]
    taken = {r["key"] for r in strengths}
    worst = sorted(
        (r for r in scored if r["key"] not in taken),
        key=lambda r: (r["combined_level"], -r["weight"], order[r["key"]]),
    )[:LOWEST]
    concerns = [{"text": i["detail"], "refs": [i["ref"]], "kind": i["type"]} for i in issues]
    concerns += [
        {"text": _dimension_line(r), "refs": [{"dimension": r["key"]}], "kind": "low_dimension"}
        for r in worst
    ]
    return {
        "strengths": [
            {"text": _dimension_line(r), "refs": [{"dimension": r["key"]}], "kind": "strength"}
            for r in strengths
        ],
        "concerns": concerns,
    }


def build_packet(
    dimensions: list[dict],
    cv: dict[str, dict],
    cards: list[dict],
    claims: list[dict],
    kit_questions: list[dict],
    interview_weight: float = INTERVIEW_WEIGHT,
    cv_weight: float = CV_WEIGHT,
) -> dict:
    rows = dimension_rows(dimensions, cv, cards, interview_weight, cv_weight)
    issues = open_issues(rows, claims, kit_questions, cards)
    counts = recommendation_counts(cards)
    return {
        "weights": {"interview": interview_weight, "cv": cv_weight},
        "dimensions": rows,
        "combined_fit": combined_fit(rows),
        "open_issues": issues,
        "recommendations": counts,
        "panel_majority": panel_majority(counts),
        "brief": brief(rows, issues),
    }
