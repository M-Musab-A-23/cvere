"""Initial verdicts for each claim, using only the CV itself. No model, no network.

All rules live in RULES, one function per claim kind. External checks (agents/verification)
add their results afterwards; `agents.verification.merge.merge` combines them with these verdicts
using one documented table. Unverifiable never means false and is never scored low.

Date checks are not here any more: they are a verifier (agents/verification/dates.py) that runs in
every verification mode except "off". Without them an education or experience entry starts as
unverifiable.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from .claims import Claim

VERIFIED_BY = "cv_internal"

# Confidence in the verdict itself, 0 to 1. One place to tune.
CONFIDENCE = {
    "skill_mentioned": 0.6,
    "skill_mentioned_often": 0.7,
    "skill_unmentioned": 0.3,
    "entry_unchecked": 0.3,
    "link_present": 0.5,
    "no_link": 0.3,
    "link_claim": 0.3,
}


@dataclass
class Corroboration:
    verdict: str
    confidence: float
    reason: str
    notes: list[str] = field(default_factory=list)
    # Everyone who looked at the claim: "cv_internal" first, then each verifier that ran.
    verified_by: list[str] = field(default_factory=lambda: [VERIFIED_BY])
    # One dict per verifier result (agents.verification.base.VerificationResult.to_dict).
    verifications: list[dict] = field(default_factory=list)
    # True when a check that read an outside source supported the claim.
    externally_supported: bool = False


@dataclass
class Context:
    claims: list[Claim]
    today: date


def _dated_entry(claim: Claim, ctx: Context) -> Corroboration:
    return Corroboration(
        "unverifiable",
        CONFIDENCE["entry_unchecked"],
        "Nothing in the CV can confirm the entry; an external check is needed.",
    )


# ---------- other kinds ----------
def _mentions(skill: str, text: str) -> bool:
    flags = 0 if len(skill) <= 3 else re.IGNORECASE
    return re.search(rf"(?<![\w+#.]){re.escape(skill)}(?![\w+#])", text, flags) is not None


def _skill(claim: Claim, ctx: Context) -> Corroboration:
    skill = claim.meta["skill"]
    # "JS" in the skills list is mentioned by a project that says "JavaScript": the parser's
    # canonical name is searched too.
    names = [name for name in (skill, claim.meta.get("canonical")) if name]
    where = []
    for other in ctx.claims:
        if other.kind == "experience":
            haystack = f"{other.meta.get('title', '')} {other.meta.get('description', '')}"
        elif other.kind == "project":
            techs = " ".join(other.meta.get("technologies", []))
            haystack = f"{other.meta.get('description', '')} {techs}"
        else:
            continue
        if any(_mentions(name, haystack) for name in names):
            where.append(other.id)
    if where:
        key = "skill_mentioned_often" if len(where) > 1 else "skill_mentioned"
        return Corroboration(
            "supported",
            CONFIDENCE[key],
            f"The skill is mentioned in {', '.join(where)}.",
            [f"Mentioned in: {', '.join(where)}"],
        )
    return Corroboration(
        "unverifiable",
        CONFIDENCE["skill_unmentioned"],
        "The skill is listed but not mentioned in any experience or project description.",
    )


def _linked(claim: Claim, ctx: Context) -> Corroboration:
    if claim.meta.get("link"):
        return Corroboration(
            "partly_supported",
            CONFIDENCE["link_present"],
            "A link is given; its content has not been checked.",
        )
    return Corroboration(
        "unverifiable", CONFIDENCE["no_link"], "No link or other evidence is given in the CV."
    )


def _link(claim: Claim, ctx: Context) -> Corroboration:
    return Corroboration(
        "unverifiable",
        CONFIDENCE["link_claim"],
        "A link listed in the CV; whether it exists and what it holds is checked externally.",
    )


# Claim kind -> rule. Add or replace entries here; nothing else decides a verdict.
RULES: dict[str, Callable[[Claim, Context], Corroboration]] = {
    "skill": _skill,
    "education": _dated_entry,
    "experience": _dated_entry,
    "project": _linked,
    "certification": _linked,
    "publication": _linked,
    "link": _link,
}


def corroborate(claims: list[Claim], today: date | None = None) -> dict[str, Corroboration]:
    """Initial verdict per claim id."""
    ctx = Context(claims=claims, today=today or date.today())
    return {claim.id: RULES[claim.kind](claim, ctx) for claim in claims}
