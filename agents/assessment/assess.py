"""Run a full assessment of one profile: claims, corroboration, blinding, agents, aggregation."""

from dataclasses import dataclass
from datetime import date

from agents.verification.merge import merge

from .agents import SectionResult, run_section
from .aggregate import Aggregate, Evidence, aggregate
from .blind import Identity, blind_claims
from .checklist import run_section_checklist
from .claims import SECTIONS, Claim, extract_claims
from .corroborate import Corroboration, corroborate
from .features import compute_features

# holistic: the model picks a level per dimension. checklist: the model answers yes/no questions
# about each anchor and code derives the level. hybrid: checklist, checked against features
# counted from the claims.
MODES = ("holistic", "checklist", "hybrid")
DEFAULT_MODE = "holistic"


@dataclass
class AssessmentResult:
    claims: list[Claim]
    corroboration: dict[str, Corroboration]
    sections: list[SectionResult]
    aggregate: Aggregate


def assess_profile(
    profile: dict,
    dimensions: list[dict],
    links: list[dict] | None = None,
    account_name: str | None = None,
    account_email: str | None = None,
    phone: str | None = None,
    today: date | None = None,
    mode: str = DEFAULT_MODE,
    verifications: dict | None = None,
) -> AssessmentResult:
    """`verifications` maps claim id to the verifier results (agents.verification); each claim's
    CV-only verdict is merged with them before anything is scored. None means no verification."""
    if mode not in MODES:
        raise ValueError(f"Unknown assessment mode '{mode}'; expected one of {', '.join(MODES)}")
    claims = extract_claims(profile, links)
    corroboration = corroborate(claims, today)
    for claim_id, results in (verifications or {}).items():
        if claim_id in corroboration:
            corroboration[claim_id] = merge(corroboration[claim_id], results)
    verdicts = {claim_id: c.verdict for claim_id, c in corroboration.items()}

    identity = Identity.from_profile(profile, account_name, account_email, phone)
    blinded = blind_claims(claims, identity)

    today = today or date.today()
    sections, model_down = [], False
    for section in SECTIONS:
        in_section = [c for c in blinded if c.section == section]
        if mode == "holistic":
            result = run_section(section, in_section, verdicts, dimensions, model_down)
        else:
            result = run_section_checklist(
                section, in_section, verdicts, dimensions, model_down, today
            )
        if result is None:
            continue
        model_down = model_down or result.model_down
        sections.append(result)

    section_of = {c.id: c.section for c in claims}
    evidence = {
        cid: Evidence(
            c.verdict,
            c.confidence,
            c.externally_supported,
            section=section_of.get(cid),
            flags=sorted({f for v in c.verifications for f in v.get("flags", [])}),
        )
        for cid, c in corroboration.items()
    }
    features = compute_features(dimensions, blinded, verdicts, today) if mode == "hybrid" else None
    return AssessmentResult(
        claims,
        corroboration,
        sections,
        aggregate(dimensions, sections, evidence, features, mode),
    )
