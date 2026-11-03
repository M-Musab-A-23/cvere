"""Fairness lint for rubrics and job postings. Produces warnings only; it never blocks."""

import re

from .schema import RubricDraft

PROTECTED_TERMS = [
    "age",
    "young",
    "gender",
    "male",
    "female",
    "married",
    "marital",
    "religion",
    "nationality",
    "native speaker",
    "ethnicity",
    "photo",
    "appearance",
    "disability",
    "pregnancy",
]
PEDIGREE_TERMS = ["top university", "prestigious", "tier 1", "ivy league"]

MAX_WEIGHT = 0.4
MAX_MUST_HAVE = 3
FAIRNESS_PREFIX = "fairness: "
POSTING_PREFIX = "posting: "


# Terms where a few words may sit between the two parts ("native English speaker").
_GAPPED = {"native speaker": r"native[\s-]+(?:[\w-]+\s+){0,2}speaker"}


def _pattern(term: str) -> re.Pattern:
    body = _GAPPED.get(term) or r"\s+".join(map(re.escape, term.split()))
    return re.compile(r"\b" + body + r"\b", re.IGNORECASE)


_PATTERNS = {
    term: (_pattern(term), kind)
    for terms, kind in (
        (PROTECTED_TERMS, "protected attribute"),
        (PEDIGREE_TERMS, "pedigree proxy"),
    )
    for term in terms
}


def find_terms(text: str) -> list[tuple[str, str]]:
    """Return (term, kind) for every listed term that appears in the text as a whole word."""
    return [(term, kind) for term, (pattern, kind) in _PATTERNS.items() if pattern.search(text)]


def lint_rubric(draft: RubricDraft) -> list[str]:
    warnings = []
    for dim in draft.dimensions:
        fields = {
            "name": dim.name,
            "description": dim.description,
            **{f"anchor {a.level}": a.description for a in dim.anchors},
        }
        for where, text in fields.items():
            for term, kind in find_terms(text):
                warnings.append(
                    f"{FAIRNESS_PREFIX}dimension '{dim.key}' {where} contains {kind} '{term}'"
                )
        if dim.weight > MAX_WEIGHT:
            warnings.append(
                f"{FAIRNESS_PREFIX}dimension '{dim.key}' weight {dim.weight} exceeds {MAX_WEIGHT}"
            )
    must_have = [d.key for d in draft.dimensions if d.must_have]
    if len(must_have) > MAX_MUST_HAVE:
        warnings.append(
            f"{FAIRNESS_PREFIX}{len(must_have)} must-have dimensions (more than {MAX_MUST_HAVE}): "
            + ", ".join(f"'{k}'" for k in must_have)
        )
    return warnings


def lint_posting(title: str, description: str, requirements: str = "") -> list[str]:
    warnings = []
    for where, text in (
        ("title", title),
        ("description", description),
        ("requirements", requirements),
    ):
        for term, kind in find_terms(text):
            warnings.append(f"{POSTING_PREFIX}{where} contains {kind} '{term}'")
    return warnings
