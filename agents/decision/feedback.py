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


# ---- anchors as phrases -------------------------------------------------------------------
# A rubric anchor is written as a sentence ("Built and deployed containerised services.", "Has
# used Python to build software for 6 or more months in a job, or built at least one project.",
# "Works daily with designers"), or as a noun phrase ("a deployed Python service with tests").
# "evidence of <anchor>" only reads right for a noun phrase, so a sentence is turned into one
# (a verb-initial sentence into a gerund phrase: "evidence of building and deploying ..."). A
# sentence that cannot be turned into one ("No collaboration described.", "X appears only in a
# skills list") is quoted instead, which reads right with any wording.
_IRREGULAR = {  # form -> gerund (irregular forms and the verbs whose gerund doubles a letter)
    "wrote": "writing", "written": "writing", "write": "writing", "writes": "writing",
    "built": "building", "build": "building", "builds": "building",
    "led": "leading", "lead": "leading", "leads": "leading",
    "ran": "running", "run": "running", "runs": "running",
    "made": "making", "make": "making", "makes": "making",
    "took": "taking", "taken": "taking", "take": "taking", "takes": "taking",
    "gave": "giving", "given": "giving", "give": "giving", "gives": "giving",
    "kept": "keeping", "keep": "keeping", "keeps": "keeping",
    "held": "holding", "hold": "holding", "holds": "holding",
    "set": "setting", "sets": "setting", "put": "putting", "puts": "putting",
    "got": "getting", "get": "getting", "gets": "getting",
    "did": "doing", "done": "doing", "do": "doing", "does": "doing",
    "taught": "teaching", "teach": "teaching", "teaches": "teaching",
    "found": "finding", "find": "finding", "finds": "finding",
    "spoke": "speaking", "speak": "speaking", "speaks": "speaking",
    "showed": "showing", "show": "showing", "shows": "showing",
    "shipped": "shipping", "ship": "shipping", "ships": "shipping",
    "planned": "planning", "plan": "planning", "plans": "planning",
    "committed": "committing", "commit": "committing", "commits": "committing",
    "debugged": "debugging", "debug": "debugging", "debugs": "debugging",
    "modelled": "modelling", "modeled": "modelling", "model": "modelling",
    "models": "modelling",
    "stopped": "stopping", "mapped": "mapping", "tagged": "tagging", "logged": "logging",
}  # fmt: skip
# Present-tense verbs an anchor may start with ("Works daily with ...", "Designs the API ...").
_PRESENT = {
    "use", "work", "shape", "design", "deploy", "own", "maintain", "manage", "create", "develop",
    "implement", "operate", "test", "review", "document", "present", "collaborate", "contribute",
    "monitor", "configure", "handle", "apply", "explain", "communicate", "coordinate", "deliver",
    "analyse", "analyze", "optimise", "optimize", "query", "receive", "mentor", "publish",
    "demonstrate", "package", "containerise", "containerize", "automate", "migrate", "tune",
    "support", "improve", "organise", "organize", "troubleshoot", "scale", "secure",
}  # fmt: skip
# Irregular past forms; after "and" / "or" only these and regular -ed forms are read as verbs, so
# "tests and documents" keeps its nouns.
_PAST = {
    "wrote", "written", "built", "led", "ran", "made", "took", "taken", "gave", "given", "kept",
    "held", "got", "did", "done", "taught", "found", "spoke", "showed", "shipped", "planned",
    "committed", "debugged", "modelled", "modeled", "stopped", "mapped", "tagged", "logged",
}  # fmt: skip
# Words ending in -ed that are adjectives ("Advanced Python skills", "related tools"), and, at the
# start of an anchor only, words that open a noun phrase more often than a sentence.
_ADJECTIVES = {
    "advanced", "limited", "experienced", "related", "proven", "certified", "skilled", "qualified",
    "detailed", "required", "needed", "unsupervised",
}  # fmt: skip
_LEADING_ADJECTIVES = {
    "integrated", "distributed", "isolated", "embedded", "structured", "unstructured",
    "containerised", "containerized", "applied", "supervised",
}  # fmt: skip
_FINITE = re.compile(r"\b(?:appears?|is|are|was|were|described|listed|claimed|mentioned)\b", re.I)
_CONJUNCTION = re.compile(r"\b(and|or)\s+(\w+)\b", re.IGNORECASE)
_FOR_LEADING = re.compile(r"^for\s+(.+?),\s+(?:(\w+ly)\s+)?(\w+)\s+(.*)$", re.IGNORECASE)


def _gerund(word: str, leading: bool = False, present: bool = False) -> str | None:
    """The -ing form of a verb form ("built", "wrote", "works", "used"), or None if the word
    does not look like a verb. `leading` is the first word of an anchor: there present-tense
    forms count as verbs and a few -ed words are read as adjectives. `present` says the anchor
    is written in the present tense, so later verbs after "and" are present-tense forms too."""
    w = word.casefold()
    if w in _IRREGULAR and (leading or present or w in _PAST):
        return _IRREGULAR[w]
    # present-tense forms only start an anchor ("Works daily with ..."); after "and" they could be
    # plural nouns
    bases = [w, w[:-1], w[:-2], w[:-3] + "y"] if leading or present else []
    for base in bases:
        if base in _PRESENT and (base == w or w.endswith(("s", "es", "ies"))):
            return (
                base[:-1] + "ing"
                if base.endswith("e") and not base.endswith("ee")
                else base + "ing"
            )
    if w.endswith("ed") and len(w) >= 4 and w not in _ADJECTIVES:
        if leading and w in _LEADING_ADJECTIVES:
            return None
        return w[:-3] + "ying" if w.endswith("ied") else w[:-2] + "ing"
    return None


def _noun_phrase(text: str, name: str = "") -> str | None:
    """The anchor as a phrase that can follow "of", or None if it is a sentence that cannot be
    turned into one. A noun phrase is returned as it is (first word in lower case unless it is the
    skill's own name)."""
    text = re.sub(r"\s+", " ", text or "").strip().rstrip(".")
    if not text:
        return None
    first, _, rest = text.partition(" ")
    if _FINITE.search(text) or first.casefold() in ("no", "not", "nothing", "none"):
        return None
    tail, present = "", False
    if (m := _FOR_LEADING.match(text)) and _gerund(m.group(3), True):
        adverb = f"{m.group(2).lower()} " if m.group(2) else ""
        text, tail = f"{adverb}{_gerund(m.group(3), True)} {m.group(4)}", f" for {m.group(1)}"
    elif first.casefold() in ("has", "have", "had"):
        word, _, after = rest.partition(" ")
        verb = _gerund(word, True)
        if not verb:
            return None
        text = f"{verb} {after}".strip()
    elif verb := _gerund(first, True):
        text = f"{verb} {rest}".strip()
        present = first.casefold() not in _PAST and not first.casefold().endswith("ed")
    else:
        skill_words = {w.casefold() for w in re.findall(r"\w+", name)}
        if first.casefold() not in skill_words and (first[1:].islower() or len(first) == 1):
            text = first.lower() + text[len(first) :]
    # later verbs joined by "and" / "or" take the same form: "..., or built at least one project"
    text = _CONJUNCTION.sub(
        lambda m: f"{m.group(1)} {_gerund(m.group(2), present=present) or m.group(2)}", text
    )
    return text + tail


def _anchor(dim: dict, level: int) -> str:
    """The rubric's anchor text at this level (a sentence or a noun phrase), or ''."""
    level = min(max(level, 1), MAX_LEVEL)
    for entry in dim.get("anchors") or []:
        if entry.get("level") == level:
            return re.sub(r"\s+", " ", entry.get("description", "")).strip()
    return ""


def _strength(name: str, anchor: str) -> str:
    if phrase := _noun_phrase(anchor, name):
        return f"{name}: your application and interviews showed evidence of {phrase}."
    if anchor:
        return (
            f"{name}: your application and interviews matched this description: "
            f'"{anchor.rstrip(".")}".'
        )
    return f"{name}: your application and interviews showed relevant evidence."


def _development(name: str, anchor: str) -> str:
    if phrase := _noun_phrase(anchor, name):
        return f"{name}: we would have liked to see more evidence of {phrase}."
    if anchor:
        return (
            f"{name}: we would have liked to see evidence matching this description: "
            f'"{anchor.rstrip(".")}".'
        )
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
