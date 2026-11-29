"""Tailored interview kit: questions for one candidate and one interview stage.

Model first, deterministic fallback second, like the rubric generator.

Input (blinded: no name, contact details or other identity): the stage's dimensions with their
anchors, and the candidate's CV-based assessment of each: level, confidence, must-have gap, the
claims to check (unverifiable, partly supported or with an ownership check) and the claims that
support the level.

Output per dimension: 2 to 3 questions, each with a purpose ("verify a claim", "probe depth" or
"fill a gap"), the claim it targets if any, and what a strong answer would show, tied to the
anchors.

Validation (always, whatever the source)
    - dimensions that are not in the stage are dropped; a claim id the dimension was not given is
      removed from its question;
    - a question with no text is dropped; an unknown purpose is replaced (verify a claim when it
      targets a claim, otherwise probe depth);
    - the fairness lint of the rubric (agents/rubric/lint.py word lists) runs on the question and
      the strong answer; a question that names a protected attribute or a pedigree proxy is
      dropped and noted;
    - a question that mentions a level or a score is dropped and noted: the kit must not reveal
      the assessment to the candidate;
    - "what a strong answer would show" is written in the third person, as evidence an observer
      could see ("Describes a specific API they built"); one in the candidate's voice is replaced
      by the one built from the anchors and noted;
    - at most 3 questions per dimension; a dimension left with fewer than 2 is topped up with the
      fallback questions, and a dimension the model left out gets the fallback;
    - a mix of purposes: a dimension with a claim to check (unverifiable, partly supported or an
      ownership check) has at least one "verify a claim" question, and one with no level or a
      must-have gap has at least one "fill a gap" question. A missing one is added from a
      template (replacing a surplus question when the dimension is full) and noted.

Fallback: one question per dimension from its anchors (probe depth, or fill a gap when the
dimension has a must-have gap or no level), plus one "Tell me more about <claim>" per claim to
check (at most two); a dimension with no claim to check gets a second template question.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

from agents.rubric.lint import find_terms

logger = logging.getLogger(__name__)

PURPOSES = ("verify a claim", "probe depth", "fill a gap")
MIN_QUESTIONS = 2
MAX_QUESTIONS = 3
MAX_CLAIMS = 5  # per list per dimension, to keep the prompt short
MAX_FALLBACK_CLAIMS = 2
TEMPERATURE = 0.2
TIMEOUT_SECONDS = 600.0
MAX_TEXT = 400

# A question must not tell the candidate how they were rated.
_SCORE_WORDS = re.compile(
    r"\b(?:level\s*[1-5]|scored?|scoring|rated|rating|confidence|must[- ]have gap|"
    r"assessment says|our assessment)\b",
    re.IGNORECASE,
)

_PEDIGREE_TERMS: tuple[str, ...] = ("top university", "prestigious", "tier 1", "ivy league")
_PEDIGREE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (
        term,
        re.compile(r"\b" + r"\s+".join(map(re.escape, term.split())) + r"\b", re.IGNORECASE),
    )
    for term in _PEDIGREE_TERMS
)


@dataclass
class ClaimRef:
    id: str
    text: str
    verdict: str = "unchecked"
    reason: str | None = None


@dataclass
class KitDimension:
    key: str
    name: str
    description: str
    anchors: dict[int, str]
    level: int | None = None
    confidence: float | None = None
    must_have_gap: bool = False
    to_check: list[ClaimRef] = field(default_factory=list)
    supporting: list[ClaimRef] = field(default_factory=list)

    def claim_ids(self) -> set[str]:
        return {c.id for c in self.to_check} | {c.id for c in self.supporting}

    def claim_text(self, claim_id: str | None) -> str | None:
        for claim in [*self.to_check, *self.supporting]:
            if claim.id == claim_id:
                return claim.text
        return None


@dataclass
class KitInput:
    stage: str
    job_title: str
    duration_minutes: int
    dimensions: list[KitDimension]


@dataclass
class KitResult:
    dimensions: list[dict]
    notes: list[str]
    source: str  # "llm" or "fallback"
    dropped: list[dict] = field(default_factory=list)  # questions removed by the lint


# ---------- prompt ----------
SYSTEM_PROMPT = """You prepare structured interview questions for a hiring panel.
Rules:
- Return JSON only: {"dimensions": [{"key": ..., "questions": [{"text": ..., "purpose": ..., \
"claim_id": ..., "strong_answer": ...}]}]}. No other text.
- Give 2 or 3 questions for every dimension you are given, and only for those.
- "purpose" is one of "verify a claim", "probe depth", "fill a gap". Use "verify a claim" for a \
claim listed under "check", with its "claim_id". Use "fill a gap" when the CV shows little or no \
evidence. Otherwise "probe depth". "claim_id" is null when no claim is targeted.
- Include at least one "verify a claim" question for a dimension that lists claims under \
"check", and at least one "fill a gap" question for a dimension where "little_evidence" is true.
- "strong_answer" says what a strong answer would show, in terms of the dimension's anchors \
(levels 4 and 5). Write it in the third person as evidence an observer could see, for instance \
"Describes a specific API they built, names the framework, explains how they tested it". Never \
write it in the candidate's voice (no "I", "my" or "we").
- Questions are about the job and the work only. Never ask about or mention age, gender, family, \
marital status, religion, nationality, ethnicity, appearance, disability, pregnancy or where \
someone studied as a mark of prestige.
- Never mention levels, scores, ratings or what the assessment concluded. The candidate must not \
learn how they were rated.
- Ask open questions that let the candidate show real experience: what they did themselves, \
decisions, trade-offs, results."""


def _claims(claims: list[ClaimRef]) -> list[dict]:
    return [
        {"claim_id": c.id, "text": c.text[:MAX_TEXT], "verdict": c.verdict}
        | ({"why": c.reason[:200]} if c.reason else {})
        for c in claims[:MAX_CLAIMS]
    ]


def build_prompt(kit: KitInput) -> str:
    payload = {
        "job_title": kit.job_title,
        "stage": kit.stage,
        "minutes": kit.duration_minutes,
        "dimensions": [
            {
                "key": d.key,
                "name": d.name,
                "description": d.description,
                "anchors": {str(level): text for level, text in sorted(d.anchors.items())},
                "cv_evidence": "none found" if d.level is None else "some found",
                "little_evidence": d.must_have_gap or d.level is None or (d.level or 0) <= 2,
                "check": _claims(d.to_check),
                "supporting": _claims(d.supporting),
            }
            for d in kit.dimensions
        ],
    }
    return (
        "Write interview questions for this candidate and stage. The data below is about the "
        "candidate's CV; their identity has been removed.\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=1)
    )


# The candidate's voice: a strong answer must describe what an observer would see instead.
_FIRST_PERSON = re.compile(
    r"(?<![\w'])(?:I|I'm|I've|I'd|I'll|my|mine|me|we|our)(?![\w'])", re.IGNORECASE
)


# ---------- validation ----------
def lint_question(text: str) -> list[str]:
    """Why a question (or its strong answer) may not be used; empty if it may."""
    problems = [f"{kind} '{term}'" for term, kind in find_terms(text)]
    for term, pattern in _PEDIGREE_PATTERNS:
        if pattern.search(text):
            problems.append(f"pedigree proxy '{term}'")
    if _SCORE_WORDS.search(text):
        problems.append("mentions the assessment or a score")
    return problems


def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:MAX_TEXT]


def validate(raw: dict, kit: KitInput, source: str) -> KitResult:
    """Keep what may be used from a model answer (or the fallback) and say what was removed."""
    by_key = {d.key: d for d in kit.dimensions}
    notes: list[str] = []
    dropped: list[dict] = []
    found: dict[str, list[dict]] = {}
    for entry in raw.get("dimensions") or []:
        if not isinstance(entry, dict):
            continue
        key = entry.get("key")
        dim = by_key.get(key)
        if dim is None:
            notes.append(f"Removed questions for unknown dimension '{key}'")
            continue
        for question in entry.get("questions") or []:
            if not isinstance(question, dict):
                continue
            text = _clean(question.get("text"))
            if not text:
                continue
            claim_id = question.get("claim_id") or None
            if claim_id is not None and claim_id not in dim.claim_ids():
                notes.append(f"Removed unknown claim id '{claim_id}' from a {dim.name} question")
                claim_id = None
            purpose = question.get("purpose")
            if purpose not in PURPOSES:
                purpose = "verify a claim" if claim_id else "probe depth"
            if purpose == "verify a claim" and claim_id is None:
                purpose = "probe depth"
            strong = _clean(question.get("strong_answer")) or _strong_answer(dim)
            if _FIRST_PERSON.search(strong):
                strong = _strong_answer(dim)
                notes.append(
                    f"A {dim.name} strong answer was in the candidate's voice; "
                    "replaced by one built from the anchors"
                )
            problems = lint_question(f"{text} {strong}")
            if problems:
                dropped.append({"dimension": key, "text": text, "problems": problems})
                notes.append(
                    f"Dropped a {dim.name} question: {', '.join(problems)}. "
                    "Questions must be job-related and must not reveal the assessment."
                )
                continue
            found.setdefault(key, []).append(
                {
                    "text": text,
                    "purpose": purpose,
                    "claim_id": claim_id,
                    "claim_text": dim.claim_text(claim_id),
                    "strong_answer": strong,
                    "source": source,
                }
            )
    dimensions = []
    for dim in kit.dimensions:
        questions = _dedupe(found.get(dim.key, []))[:MAX_QUESTIONS]
        if len(questions) < MIN_QUESTIONS:
            have = {q["text"] for q in questions}
            extra = [q for q in fallback_questions(dim) if q["text"] not in have]
            missing = [
                p for p in required_purposes(dim) if p not in {q["purpose"] for q in questions}
            ]
            extra.sort(key=lambda q: q["purpose"] not in missing)  # cover what is required first
            if questions:
                questions += extra[: MIN_QUESTIONS - len(questions)]
            else:
                questions = extra[:MAX_QUESTIONS]
            notes.append(
                f"{dim.name}: {len(have)} usable question(s) from the model; "
                "template questions added"
            )
        questions = _ensure_purposes(dim, questions, notes)
        dimensions.append(_dimension_out(dim, questions))
    _number(dimensions)
    return KitResult(dimensions, list(dict.fromkeys(notes)), source, dropped)


def required_purposes(dim: KitDimension) -> list[str]:
    """The purposes a dimension's questions must include."""
    needed = []
    if dim.to_check:
        needed.append("verify a claim")
    if dim.must_have_gap or dim.level is None:
        needed.append("fill a gap")
    return needed


def _template_for(dim: KitDimension, purpose: str, used_claims: set) -> dict:
    """A fallback question with the given purpose."""
    options = [q for q in fallback_questions(dim) if q["purpose"] == purpose]
    if purpose == "verify a claim":
        options = [q for q in options if q["claim_id"] not in used_claims] or options
    if options:
        return options[0]
    # a dimension with a level and no claim never asks for these; build the plain template
    gap_dim = KitDimension(dim.key, dim.name, dim.description, dim.anchors, level=None)
    return next(q for q in fallback_questions(gap_dim) if q["purpose"] == "fill a gap")


def _ensure_purposes(dim: KitDimension, questions: list[dict], notes: list[str]) -> list[dict]:
    """Add a template question for each required purpose the questions do not cover."""
    questions = list(questions)
    required = required_purposes(dim)
    for purpose in required:
        if any(q["purpose"] == purpose for q in questions):
            continue
        used = {q["claim_id"] for q in questions if q["claim_id"]}
        new = _template_for(dim, purpose, used)
        if len(questions) >= MAX_QUESTIONS:
            counts = {p: sum(q["purpose"] == p for q in questions) for p in PURPOSES}
            # replace a question whose purpose is surplus: not the only one of a required kind
            spare = [
                i
                for i, q in enumerate(questions)
                if q["purpose"] not in required or counts[q["purpose"]] > 1
            ]
            questions.pop(spare[-1] if spare else len(questions) - 1)
        questions.append(new)
        notes.append(f'{dim.name}: no "{purpose}" question from the model; template question added')
    return questions


def _dedupe(questions: list[dict]) -> list[dict]:
    seen, out = set(), []
    for q in questions:
        key = q["text"].casefold()
        if key not in seen:
            seen.add(key)
            out.append(q)
    return out


def _dimension_out(dim: KitDimension, questions: list[dict]) -> dict:
    return {
        "key": dim.key,
        "name": dim.name,
        "anchors": {str(k): v for k, v in sorted(dim.anchors.items())},
        "questions": questions,
    }


def _number(dimensions: list[dict]) -> None:
    """Stable ids, so an edited kit and a scorecard can point at a question."""
    for dim in dimensions:
        for i, question in enumerate(dim["questions"], start=1):
            question["id"] = f"{dim['key']}-q{i}"


# ---------- fallback ----------
def _strong_answer(dim: KitDimension) -> str:
    top = dim.anchors.get(4) or dim.anchors.get(5) or dim.description
    best = dim.anchors.get(5)
    text = f"Shows {top[0].lower() + top[1:] if top else 'clear evidence'}"
    if best and best != top:
        text += f" At best: {best[0].lower() + best[1:]}"
    return _clean(text)


def fallback_questions(dim: KitDimension) -> list[dict]:
    gap = dim.must_have_gap or dim.level is None
    name = dim.name
    first = (
        {
            "text": f"The role needs {name.lower()}. Describe any work, study or project where "
            f"you used it. What did you do yourself, and what was the result?",
            "purpose": "fill a gap",
        }
        if gap
        else {
            "text": f"Walk me through a piece of work that shows your {name.lower()}. What was "
            "your part, which decisions did you make, and what would you do differently?",
            "purpose": "probe depth",
        }
    )
    questions = [{**first, "claim_id": None, "claim_text": None}]
    for claim in dim.to_check[:MAX_FALLBACK_CLAIMS]:
        questions.append(
            {
                "text": f"Tell me more about {_claim_phrase(claim.text)}",
                "purpose": "verify a claim",
                "claim_id": claim.id,
                "claim_text": claim.text,
            }
        )
    if len(questions) < MIN_QUESTIONS:
        questions.append(
            {
                "text": f"What is the hardest problem you have solved in {name.lower()}? How did "
                "you know your solution worked?",
                "purpose": "probe depth",
                "claim_id": None,
                "claim_text": None,
            }
        )
    strong = _strong_answer(dim)
    return [{**q, "strong_answer": strong, "source": "fallback"} for q in questions]


def _claim_phrase(text: str) -> str:
    text = _clean(text).rstrip(".")
    if len(text) > 160:
        text = text[:157].rstrip() + "..."
    return f'"{text}": what you did, how, and what came of it.'


def fallback_kit(kit: KitInput) -> KitResult:
    raw = {
        "dimensions": [{"key": d.key, "questions": fallback_questions(d)} for d in kit.dimensions]
    }
    result = validate(raw, kit, "fallback")
    result.notes.insert(0, "Template questions: the model was not used")
    return result


# ---------- the generator ----------
def generate_kit(kit: KitInput, call=None) -> KitResult:
    """Questions for the kit. `call(prompt, system)` returns the model's JSON text; by default
    the local model. Any failure of the model gives the fallback."""
    if call is None:
        from backend.app import llm

        def call(prompt, system):
            return llm.generate_json(
                prompt, system=system, temperature=TEMPERATURE, timeout=TIMEOUT_SECONDS
            )

    try:
        raw = json.loads(call(build_prompt(kit), SYSTEM_PROMPT))
        if not isinstance(raw, dict):
            raise ValueError("the answer is not a JSON object")
    except Exception as exc:  # model server down, timeout, bad JSON
        logger.warning("Interview kit model call failed: %s", exc)
        result = fallback_kit(kit)
        result.notes.append(f"Model unavailable or unusable: {type(exc).__name__}")
        return result
    return validate(raw, kit, "llm")
