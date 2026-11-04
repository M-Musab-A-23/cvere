"""Combine per-section results into one outcome per rubric dimension, plus overall fit."""

from dataclasses import dataclass, field

from .agents import SectionResult
from .fallback import FALLBACK_CONFIDENCE_CAP
from .features import HYBRID_AGREEMENT_BONUS, Features, hybrid_level

CONTRADICTED_CAP = 2
UNVERIFIABLE_PENALTY = 0.2
# A claim an outside source supported counts for at least this much, whatever the verifier's own
# confidence was. The penalty below applies only to claims that are still unverifiable after
# verification: a claim that verification supported or contradicted is never "unverifiable" here.
EXTERNAL_SUPPORT_CONFIDENCE = 0.8
CONFIDENCE_FLOOR = 0.1
BACKED_ONLY_BY_CONTRADICTED = "backed only by contradicted claims"
MUST_HAVE_GAP_MAX_LEVEL = 1
# Listing a skill is not evidence of depth. In the modes that derive levels from evidence, a
# dimension whose cited claims are all entries of the skills list (no experience, project,
# certification or publication behind it) stays at level 2 at most. An evidence-type rule, not a
# threshold fitted to any set of CVs.
SKILL_LIST_SECTION = "skills"
SKILL_ONLY_CAP = 2
SKILL_ONLY_MODES = ("checklist", "hybrid")
SKILL_ONLY_NOTE = "only listed as a skill"


@dataclass
class Evidence:
    """What aggregation needs to know about a claim."""

    verdict: str
    confidence: float
    external: bool = False  # supported by a check that read an outside source
    section: str | None = None  # the CV section the claim comes from
    flags: list[str] = field(default_factory=list)  # verifier flags such as "ownership_check"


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
    features: dict | None = None  # evidence features, in hybrid mode


@dataclass
class Aggregate:
    outcomes: list[DimensionOutcome]
    flags: list[dict]
    overall_fit: float | None  # weighted mean of the scored dimensions
    coverage: float  # share of rubric weight that was scored
    fit_adjusted: float = 0.0  # 0-100; unscored dimensions count as level 0


def _confidence(cited: list[str], evidence: dict[str, Evidence], source: str) -> float:
    values = [
        max(evidence[c].confidence, EXTERNAL_SUPPORT_CONFIDENCE)
        if evidence[c].external and evidence[c].verdict == "supported"
        else evidence[c].confidence
        for c in cited
    ]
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


MAX_LEVEL = 5


def fit_adjusted(outcomes: list[DimensionOutcome]) -> float:
    """Coverage-adjusted fit on a 0-100 scale: sum(weight x level) / 5 x 100, with an unscored
    dimension counting as 0. Unlike `overall_fit` it rewards evidence instead of ignoring gaps."""
    total = sum(o.weight for o in outcomes)
    if not total:
        return 0.0
    points = sum(o.weight * (o.level or 0) for o in outcomes)
    return round(points / total / MAX_LEVEL * 100, 1)


def apply_features(outcome: DimensionOutcome, features: Features) -> None:
    """Hybrid mode: move the checklist level at most one step toward the feature level when the
    two are two or more apart, and raise confidence when they agree."""
    outcome.features = features.to_dict()
    # Levels from keyword fallback or from contradicted claims are not the model's to adjust.
    if outcome.source == "fallback" or BACKED_ONLY_BY_CONTRADICTED in outcome.notes:
        return
    before = outcome.level
    level, relation = hybrid_level(before, features.level)
    if relation == "adjusted":
        outcome.level = level
        outcome.notes.append(
            f"hybrid: checklist level {before} moved to {level}; evidence features say "
            f"{features.level} ({'; '.join(features.reasons)})"
        )
    elif relation == "agree" and outcome.confidence is not None:
        outcome.confidence = round(min(1.0, outcome.confidence + HYBRID_AGREEMENT_BONUS), 3)
        outcome.notes.append(f"hybrid: evidence features agree (level {features.level})")
    elif relation == "close":
        outcome.notes.append(f"hybrid: evidence features say {features.level}; kept {before}")


def cap_skill_list_only(outcome: DimensionOutcome, evidence: dict[str, Evidence]) -> None:
    """Cap the level at SKILL_ONLY_CAP when every cited claim is a skills-list entry."""
    if outcome.level is None or outcome.level <= SKILL_ONLY_CAP or not outcome.cited_claims:
        return
    if all(evidence[c].section == SKILL_LIST_SECTION for c in outcome.cited_claims):
        outcome.notes.append(f"{SKILL_ONLY_NOTE}: level {outcome.level} capped at {SKILL_ONLY_CAP}")
        outcome.level = SKILL_ONLY_CAP


def aggregate(
    dimensions: list[dict],
    sections: list[SectionResult],
    evidence: dict[str, Evidence],
    features: dict[str, Features] | None = None,
    mode: str = "holistic",
) -> Aggregate:
    outcomes = [aggregate_dimension(d, sections, evidence) for d in dimensions]
    if features is not None:
        for outcome in outcomes:
            if outcome.dimension_key in features:
                apply_features(outcome, features[outcome.dimension_key])
    if mode in SKILL_ONLY_MODES:
        # After the hybrid adjustment, so a feature level cannot lift it back over the cap.
        for outcome in outcomes:
            cap_skill_list_only(outcome, evidence)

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
        elif "ownership_check" in item.flags and item.verdict != "supported":
            flags.append(
                {
                    "type": "ownership_check",
                    "claim_id": claim_id,
                    "detail": (
                        "Check with candidate: the linked repository is not listed under their "
                        "GitHub account. This does not mean the claim is false."
                    ),
                }
            )

    total = sum(o.weight for o in outcomes)
    scored = [o for o in outcomes if o.level is not None]
    scored_weight = sum(o.weight for o in scored)
    overall = (
        round(sum(o.weight * o.level for o in scored) / scored_weight, 3) if scored_weight else None
    )
    coverage = round(scored_weight / total, 3) if total else 0.0
    return Aggregate(outcomes, flags, overall, coverage, fit_adjusted(outcomes))
