"""Run a full assessment of one profile: claims, corroboration, blinding, agents, aggregation."""

from dataclasses import dataclass
from datetime import date

from .agents import SectionResult, run_section
from .aggregate import Aggregate, Evidence, aggregate
from .blind import Identity, blind_claims
from .claims import SECTIONS, Claim, extract_claims
from .corroborate import Corroboration, corroborate

MODES = ("holistic",)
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
) -> AssessmentResult:
    if mode not in MODES:
        raise ValueError(f"Unknown assessment mode '{mode}'; expected one of {', '.join(MODES)}")
    claims = extract_claims(profile, links)
    corroboration = corroborate(claims, today)
    verdicts = {claim_id: c.verdict for claim_id, c in corroboration.items()}

    identity = Identity.from_profile(profile, account_name, account_email, phone)
    blinded = blind_claims(claims, identity)

    today = today or date.today()
    sections, model_down = [], False
    for section in SECTIONS:
        in_section = [c for c in blinded if c.section == section]
        result = run_section(section, in_section, verdicts, dimensions, model_down)
        if result is None:
            continue
        model_down = model_down or result.model_down
        sections.append(result)

    evidence = {cid: Evidence(c.verdict, c.confidence) for cid, c in corroboration.items()}
    return AssessmentResult(
        claims, corroboration, sections, aggregate(dimensions, sections, evidence)
    )
