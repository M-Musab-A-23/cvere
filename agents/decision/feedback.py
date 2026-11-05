"""Feedback for a candidate who was not selected, built from the decision packet without a model.

Two strengths (the best combined dimensions) and two development areas (the lowest of the rest),
each named by its dimension and phrased from the rubric's anchors: a strength quotes the anchor
at the level the candidate reached, a development area the anchor one level above it.

What the text never contains: a score or level number, a rank, another candidate, an interviewer's
name, or a protected-attribute or pedigree term (the fairness lint of the rubric). A phrase that
fails the lint is replaced by a plain one built from the dimension's name, or left out.

The recruiter edits the result and approves it; nothing is shown to the candidate before that
(backend/app/feedback_service.py).
"""

from __future__ import annotations

import re

from agents.rubric.lint import find_terms

STRENGTHS = 2
DEVELOPMENT = 2
MAX_ITEM_CHARS = 500
MAX_LEVEL = 5

_NUMBERS = re.compile(
    r"\b(?:level|score[sd]?|scoring|rating|rated|rank(?:ed|ing)?|percentile|out of \d+)\b|"
    r"\b\d+(?:\.\d+)?\s*/\s*\d+\b",
    re.IGNORECASE,
)


def lint_feedback(text: str, names: tuple[str, ...] = ()) -> list[str]:
    """Why a piece of feedback may not be shown; empty if it may."""
    problems = [f"{kind} '{term}'" for term, kind in find_terms(text)]
    if _NUMBERS.search(text):
        problems.append("mentions a score, level or rank")
    lowered = text.casefold()
    for name in names:
        for part in {name, *name.split()}:
            if len(part) >= 3 and re.search(rf"\b{re.escape(part.casefold())}\b", lowered):
                problems.append("names an interviewer")
                break
    return problems


def _phrase(anchor: str) -> str:
    text = re.sub(r"\s+", " ", anchor or "").strip().rstrip(".")
    return text[:1].lower() + text[1:] if text else ""


def _anchor(dim: dict, level: int) -> str:
    level = min(max(level, 1), MAX_LEVEL)
    for entry in dim.get("anchors") or []:
        if entry.get("level") == level:
            return _phrase(entry.get("description", ""))
    return ""


def _strength(name: str, anchor: str) -> str:
    if anchor:
        return f"{name}: your application and interviews showed evidence of {anchor}."
    return f"{name}: your application and interviews showed relevant evidence."


def _development(name: str, anchor: str) -> str:
    if anchor:
        return f"{name}: we would have liked to see more evidence of {anchor}."
    return f"{name}: we would have liked to see more evidence in this area."


def _safe(make, name: str, anchor: str, names: tuple[str, ...]) -> str | None:
    """The sentence, or a plainer one if the anchor fails the lint, or None."""
    for candidate in (make(name, anchor), make(name, "")):
        if not lint_feedback(candidate, names):
            return candidate[:MAX_ITEM_CHARS]
    return None


def generate(packet: dict, dimensions: list[dict], names: tuple[str, ...] = ()) -> dict:
    """{"strengths": [{"dimension_key", "name", "text"}], "development": [...]}.

    `packet` is a decision packet, `dimensions` the rubric's dimensions (with anchors), `names`
    the interviewers' names, kept out of the text."""
    by_key = {d["key"]: d for d in dimensions}
    rows = [r for r in packet.get("dimensions", []) if r.get("combined_level") is not None]
    order = {r["key"]: i for i, r in enumerate(packet.get("dimensions", []))}
    best = sorted(rows, key=lambda r: (-r["combined_level"], -r.get("weight", 0), order[r["key"]]))
    strong = best[:STRENGTHS]
    taken = {r["key"] for r in strong}
    rest = sorted(
        (r for r in rows if r["key"] not in taken),
        key=lambda r: (r["combined_level"], -r.get("weight", 0), order[r["key"]]),
    )[:DEVELOPMENT]

    def items(chosen, make, step):
        out = []
        for row in chosen:
            dim = by_key.get(row["key"], {"name": row["name"]})
            level = round(row["combined_level"]) + step
            text = _safe(make, row["name"], _anchor(dim, level), names)
            if text:
                out.append({"dimension_key": row["key"], "name": row["name"], "text": text})
        return out

    return {
        "strengths": items(strong, _strength, 0),
        "development": items(rest, _development, 1),
    }
