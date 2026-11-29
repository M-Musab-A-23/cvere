"""Deterministic scoring for a section when the model is unavailable or keeps failing."""

import re

from .claims import Claim

FALLBACK_CONFIDENCE_CAP = 0.4
_GENERIC = {
    "and",
    "the",
    "of",
    "for",
    "with",
    "in",
    "to",
    "a",
    "an",
    "or",
    "skills",
    "skill",
    "experience",
    "knowledge",
    "basic",
    "basics",
    "development",
    "ability",
    "understanding",
    "proficiency",
    "working",
    "good",
    "strong",
    "general",
    "relevant",
}


def key_terms(dimension: dict) -> list[str]:
    """Words from the dimension's name and key that say what it is about."""
    words = re.findall(r"[a-z0-9+#.]+", f"{dimension['name']} {dimension['key']}".lower())
    terms = []
    for word in words:
        word = word.strip(".")
        if len(word) < 2 or word in _GENERIC:
            continue
        if word not in terms:
            terms.append(word)
    return terms


def _matches(term: str, text: str) -> bool:
    stem = term[:-1] if len(term) > 4 and term.endswith("s") else term
    return re.search(rf"(?<![\w+#]){re.escape(stem)}\w{{0,2}}(?![\w+#])", text) is not None


def fallback_dimension(dimension: dict, claims: list[Claim], verdicts: dict[str, str]) -> dict:
    """Level 3 if a supported claim matches the dimension, 2 if only unverifiable ones do, else
    null. Contradicted claims never count. Returns a dict shaped like a model result."""
    terms = key_terms(dimension)
    supported, unverifiable = [], []
    for claim in claims:
        verdict = verdicts.get(claim.id)
        if verdict == "contradicted":
            continue
        text = claim.text.lower()
        if any(_matches(term, text) for term in terms):
            (unverifiable if verdict == "unverifiable" else supported).append(claim.id)
    if supported:
        level, cited = 3, supported
    elif unverifiable:
        level, cited = 2, unverifiable
    else:
        level, cited = None, []
    return {
        "dimension_key": dimension["key"],
        "level": level,
        "cited_claims": cited,
        "rationale": (
            "Scored by keyword matching because the model was unavailable."
            if level
            else "No claim in this section matches the dimension."
        ),
        "notes": ["fallback: keyword match"],
    }
