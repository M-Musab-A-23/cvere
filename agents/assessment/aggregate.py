"""Combine per-section results into one outcome per rubric dimension, plus overall fit."""

from dataclasses import dataclass, field

from .agents import SectionResult
from .fallback import FALLBACK_CONFIDENCE_CAP

CONTRADICTED_CAP = 2
UNVERIFIABLE_PENALTY = 0.2
CONFIDENCE_FLOOR = 0.1
BACKED_ONLY_BY_CONTRADICTED = "backed only by contradicted claims"
MUST_HAVE_GAP_MAX_LEVEL = 1


@dataclass
class Evidence:
    """What aggregation needs to know about a claim."""

    verdict: str
    confidence: float


@dataclass
class DimensionOutcome:
    dimension_key: str
    name: str
    weight: float
    must_have: bool
    level: int | None  # None means insufficient evidence, never level 1
    confidence: float | None
    cited_claims: list[str] = field(default_factory=list)
    rationales: dict[str, str] = field(default_factory=dict)  # section -> rationale
    source: str = "llm"
    notes: list[str] = field(default_factory=list)


@dataclass
class Aggregate:
    outcomes: list[DimensionOutcome]
    flags: list[dict]
    overall_fit: float | None
    coverage: float


def _confidence(cited: list[str], evidence: dict[str, Evidence], source: str) -> float:
    values = [evidence[c].confidence for c in cited]
    value = sum(values) / len(values)
    if all(evidence[c].verdict == "unverifiable" for c in cited):
        value -= UNVERIFIABLE_PENALTY
    value = max(CONFIDENCE_FLOOR, value)
    return min(value, FALLBACK_CONFIDENCE_CAP) if source == "fallback" else value


def aggregate_dimension(
    dimension: dict, sections: list[SectionResult], evidence: dict[str, Evidence]
) -> DimensionOutcome:
    outcome = DimensionOutcome(
        dimension_key=dimension["key"],
        name=dimension["name"],
        weight=dimension["weight"],
        must_have=dimension.get("must_have", False),
        level=None,
        confidence=None,
    )
    scored = []  # (section, DimResult) with a level and at least one valid citation
    for section in sections:
        for result in section.results:
            if result.dimension_key != dimension["key"]:
                continue
            if result.rationale:
                outcome.rationales[section.section] = result.rationale
            for note in result.notes:
                outcome.notes.append(f"{section.section}: {note}")
            if result.level is not None and any(c in evidence for c in result.cited_claims):
                scored.append((section.section, result))

    if not scored:
        return outcome

    eligible, capped = [], []
    for _, result in scored:
        cited = [c for c in result.cited_claims if c in evidence]
        if any(evidence[c].verdict != "contradicted" for c in cited):
            eligible.append(result.level)
        else:
            capped.append(min(result.level, CONTRADICTED_CAP))
    if eligible:
        outcome.level = max(eligible)
    else:
        outcome.level = max(capped)
        outcome.notes.append(BACKED_ONLY_BY_CONTRADICTED)

    outcome.cited_claims = list(
        dict.fromkeys(c for _, r in scored for c in r.cited_claims if c in evidence)
    )
    outcome.source = "fallback" if all(r.source == "fallback" for _, r in scored) else "llm"
    outcome.confidence = round(_confidence(outcome.cited_claims, evidence, outcome.source), 3)
    return outcome


def aggregate(
    dimensions: list[dict], sections: list[SectionResult], evidence: dict[str, Evidence]
) -> Aggregate:
    outcomes = [aggregate_dimension(d, sections, evidence) for d in dimensions]

    flags = []
    for section in sections:
        flags.extend(section.flags)
    for outcome in outcomes:
        if outcome.must_have and (
            outcome.level is None or outcome.level <= MUST_HAVE_GAP_MAX_LEVEL
        ):
            flags.append(
                {
                    "type": "must_have_gap",
                    "dimension_key": outcome.dimension_key,
                    "detail": (
                        f"Must-have '{outcome.name}': "
                        + ("insufficient evidence" if outcome.level is None else "level 1")
                        + ". A signal for the recruiter, not a rejection."
                    ),
                }
            )
    for claim_id, item in evidence.items():
        if item.verdict == "contradicted":
            flags.append(
                {
                    "type": "contradicted_claim",
                    "claim_id": claim_id,
                    "detail": "The CV contradicts itself on this entry.",
                }
            )

    total = sum(o.weight for o in outcomes)
    scored = [o for o in outcomes if o.level is not None]
    scored_weight = sum(o.weight for o in scored)
    overall = (
        round(sum(o.weight * o.level for o in scored) / scored_weight, 3) if scored_weight else None
    )
    coverage = round(scored_weight / total, 3) if total else 0.0
    return Aggregate(outcomes, flags, overall, coverage)
