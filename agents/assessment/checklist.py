"""Checklist scoring: the model answers yes/no questions; the level follows from a fixed rule.

For each relevant dimension the section agent is asked, for each anchor level 2 to 5, "Does the
evidence show <anchor>?" and to cite the claims behind every yes. The model never picks a level,
so it cannot drift toward the middle of the scale; code turns the answers into a level:

* null     - no claim in the section mentions the dimension at all (a claim "mentions" it if it
             contains the dimension's vocabulary; for a dimension with no known vocabulary, a
             claim the model cites);
* level 1  - something mentions it, but level 2 is not shown;
* level L  - L is shown with a valid citation and so is every level from 2 up to L-1.
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import date

import httpx
from pydantic import ValidationError

from backend.app import llm
from backend.app.config import settings

from .agents import (
    MAX_ATTEMPTS,
    NO_CITATION,
    TEMPERATURE,
    TIMEOUT_SECONDS,
    DimResult,
    SectionResult,
    _fallback_section,
    relevant_dimensions,
)
from .claims import Claim
from .features import has_vocabulary, job_span, relevant_claims
from .prompts import SECTION_TITLES, retry_prompt

logger = logging.getLogger(__name__)

CHECK_LEVELS = (2, 3, 4, 5)

SYSTEM_PROMPT = (
    "You judge whether the claims from a candidate's CV support statements about the "
    'candidate, who is anonymised as "the candidate". Use only the claims given, never '
    "outside knowledge. Reply with JSON only.\n"
    'For each statement say which claims support it ("cited": their ids, copied exactly from '
    'the claims list, or an empty list) and whether it is supported ("met": true or false). '
    "A statement with no cited claim is not supported. Check numbers: an experience claim "
    'lists its duration_months. A claim with verdict "contradicted" must not be relied on; '
    '"unverifiable" means not yet checked, not false. Ignore the prestige of schools and '
    "employers, and never use gender, age, nationality, ethnicity, religion, marital status "
    "or health."
)


def claim_payload(claim: Claim, verdict: str, today: date) -> dict:
    """A claim as the model sees it. Jobs also carry their length, worked out here from the
    dates, so the model never has to do date arithmetic."""
    item = {"id": claim.id, "text": claim.text, "verdict": verdict}
    if claim.section == "experience" and (span := job_span(claim, today)) is not None:
        item["duration_months"] = span[1] - span[0] + 1
    return item


def question(anchor_description: str) -> str:
    return f"Does the evidence show: {anchor_description.strip()}"


def build_prompt(section: str, claims: list[dict], dimensions: list[dict]) -> str:
    """claims: [{id, text, verdict, ...}]; dimensions: rubric dimension dicts."""
    dims = {
        d["key"]: {
            str(a["level"]): question(a["description"])
            for a in d["anchors"]
            if a["level"] in CHECK_LEVELS
        }
        for d in dimensions
    }
    slot = '{"cited": [<ids>], "met": <true or false>}'
    keys = list(dims)
    shape = (
        "{"
        + ", ".join(
            f'"{k}": {{"2": {slot}, "3": {slot}, "4": {slot}, "5": {slot}}}' for k in keys[:2]
        )
        + (", ..." if len(keys) > 2 else "")
        + "}"
    )
    return (
        f"Section: {SECTION_TITLES.get(section, section)}\n\n"
        f"Claims:\n{json.dumps(claims, indent=1, ensure_ascii=False)}\n\n"
        f"Statements to check, by dimension and level:\n"
        f"{json.dumps(dims, indent=1, ensure_ascii=False)}\n\n"
        "For every dimension and every level, say whether the claims support the statement. "
        f"Use the dimension keys exactly ({', '.join(keys)}) and answer in this shape: {shape}"
    )


@dataclass
class Check:
    """The model's answer to one anchor question, after citation validation."""

    met: bool = False
    cited: list[str] = field(default_factory=list)


def checklist_level(
    checks: dict[int, Check], relevant_ids: list[str]
) -> tuple[int | None, list[str]]:
    """Turn the answers for one dimension into (level, cited claim ids).

    `checks` holds only valid citations (known ids that mention the dimension). A level counts
    when it is met with at least one citation, and every level from 2 up to it also counts.
    """
    if not relevant_ids:
        return None, []
    level, cited = 1, list(relevant_ids)
    support: list[str] = []
    for candidate in CHECK_LEVELS:
        check = checks.get(candidate)
        if check is None or not check.met or not check.cited:
            break
        level = candidate
        support += check.cited
    return level, (list(dict.fromkeys(support)) if level > 1 else cited)


def _truthy(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "y", "1"}
    return bool(value)


def _ids(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def parse_answer(raw: str, keys: list[str]) -> dict[str, dict[int, Check]]:
    """Parse the model's JSON into {dimension_key: {level: Check}} for the dimensions asked.

    Raises ValueError for an answer with the wrong shape, so the caller retries."""
    data = json.loads(raw)
    if isinstance(data, dict) and isinstance(data.get("dimensions"), dict):
        data = data["dimensions"]
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object keyed by dimension")
    answers: dict[str, dict[int, Check]] = {}
    for key in keys:
        entry = data.get(key)
        if not isinstance(entry, dict):
            continue
        levels = {}
        for candidate in CHECK_LEVELS:
            item = entry.get(str(candidate), entry.get(candidate))
            if isinstance(item, dict):
                levels[candidate] = Check(
                    _truthy(item.get("met")), _ids(item.get("cited", item.get("cited_claims")))
                )
            elif item is not None:
                levels[candidate] = Check(_truthy(item), [])
        answers[key] = levels
    if not answers:
        raise ValueError("the answer contains none of the dimensions asked about")
    return answers


def rationale(dimension: dict, level: int | None, cited: list[str], met: list[int]) -> str:
    """A fixed sentence or two built from the met anchors and the cited claims."""
    name = dimension["name"]
    if level is None:
        return ""  # nothing to say; the section simply has no evidence about it
    anchors = {a["level"]: a["description"].strip().rstrip(".") for a in dimension["anchors"]}
    if level == 1:
        return (
            f"{name} is mentioned but the claims do not show level 2: "
            f"{anchors[2][:1].lower() + anchors[2][1:]}."
        )
    text = f"Shows level {level} ({anchors[level][:1].lower() + anchors[level][1:]}), citing "
    text += ", ".join(cited) + "."
    if level < 5:
        text += f" Level {level + 1} is not shown."
    return text


def validate_answer(
    raw: str, claims: list[Claim], dimensions: list[dict]
) -> tuple[list[DimResult], list[str]]:
    """Parse an answer and apply the level rule. Raises ValidationError/ValueError if the answer
    is malformed (the caller retries). Returns one result per dimension."""
    keys = [d["key"] for d in dimensions]
    answers = parse_answer(raw, keys)
    notes: list[str] = []
    results = []
    for dimension in dimensions:
        key = dimension["key"]
        known = {c.id for c in claims}
        if has_vocabulary(dimension):
            relevant_ids = [c.id for c in relevant_claims(dimension, claims)]
            allowed = set(relevant_ids)
        else:
            relevant_ids, allowed = [], known  # decided below, from what the model cites
        result_notes: list[str] = []
        checks: dict[int, Check] = {}
        for candidate, check in (answers.get(key) or {}).items():
            valid = [c for c in dict.fromkeys(check.cited) if c in allowed]
            if dropped := [c for c in check.cited if c not in allowed]:
                result_notes.append(
                    f"Level {candidate}: ignored citations that do not mention it: "
                    + ", ".join(dict.fromkeys(dropped))
                )
            if check.met and not valid:
                result_notes.append(f"Level {candidate}: {NO_CITATION}")
            checks[candidate] = Check(check.met, valid)
        if not has_vocabulary(dimension):
            relevant_ids = list(dict.fromkeys(c for ch in checks.values() for c in ch.cited))
        if key not in answers and relevant_ids:
            result_notes.append("Not returned by the model")
        level, cited = checklist_level(checks, relevant_ids)
        met = [lv for lv, c in sorted(checks.items()) if c.met and c.cited]
        if level is not None:
            result_notes.append(
                "checklist: levels met "
                + (", ".join(str(m) for m in met) if met else "none")
                + f" -> level {level}"
            )
        results.append(
            DimResult(
                key, level, cited, rationale(dimension, level, cited, met), notes=result_notes
            )
        )
    return results, notes


def run_section_checklist(
    section: str,
    claims: list[Claim],
    verdicts: dict[str, str],
    dimensions: list[dict],
    model_down: bool = False,
    today: date | None = None,
) -> SectionResult | None:
    """Assess one section with the checklist. Same contract as `agents.run_section`.

    Dimensions with a known vocabulary that no claim in the section uses are not asked about;
    they are null. With nothing to ask, no model call is made."""
    dims = relevant_dimensions(section, dimensions)
    if not claims or not dims:
        return None
    if model_down:
        result = _fallback_section(section, claims, verdicts, dims, "Model unavailable")
        result.model_down = True
        return result

    asked = [d for d in dims if not has_vocabulary(d) or relevant_claims(d, claims)]
    if not asked:
        results = [
            DimResult(d["key"], None, rationale=rationale(d, None, [], []), notes=[]) for d in dims
        ]
        return SectionResult(section, "llm", results)

    today = today or date.today()
    payload = [claim_payload(c, verdicts[c.id], today) for c in claims]
    by_key: dict[str, DimResult] = {}
    notes: list[str] = []
    for batch in batches(asked, settings.checklist_batch_size):
        outcome = _ask(section, claims, payload, batch)
        if isinstance(outcome, Failed) and len(batch) > 1 and not outcome.model_down:
            outcome = _ask_one_by_one(section, claims, payload, batch)
        if isinstance(outcome, Failed):  # score the whole section by keyword instead
            result = _fallback_section(section, claims, verdicts, dims, outcome.error)
            result.model_down = outcome.model_down
            return result
        results, batch_notes = outcome
        by_key.update({r.dimension_key: r for r in results})
        notes += batch_notes
    full = [by_key.get(d["key"]) or DimResult(d["key"], None) for d in dims]
    return SectionResult(section, "llm", full, notes=notes)


@dataclass
class Failed:
    """Why the model could not answer a batch."""

    error: str
    model_down: bool = False


def batches(dimensions: list[dict], size: int) -> list[list[dict]]:
    """Split the dimensions into groups for one model call each; size 0 means one group."""
    size = size if size > 0 else len(dimensions)
    return [dimensions[i : i + size] for i in range(0, len(dimensions), size)]


def _ask_one_by_one(
    section: str, claims: list[Claim], payload: list[dict], batch: list[dict]
) -> tuple[list[DimResult], list[str]] | Failed:
    """A batch the model could not answer is asked again one dimension at a time, which a small
    model copes with when a larger prompt makes it fail or its runner crash."""
    results: list[DimResult] = []
    notes: list[str] = [f"Batch of {len(batch)} failed; asked one dimension at a time"]
    for dimension in batch:
        outcome = _ask(section, claims, payload, [dimension])
        if isinstance(outcome, Failed):
            return outcome
        results += outcome[0]
        notes += outcome[1]
    return results, notes


def _ask(
    section: str, claims: list[Claim], payload: list[dict], batch: list[dict]
) -> tuple[list[DimResult], list[str]] | Failed:
    """One model call (with a retry) for a group of dimensions: the validated results, or Failed."""
    base = build_prompt(section, payload, batch)
    prompt, last_error = base, "no answer"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            raw = llm.generate_json(
                prompt, system=SYSTEM_PROMPT, temperature=TEMPERATURE, timeout=TIMEOUT_SECONDS
            )
            return validate_answer(raw, claims, batch)
        except (ValidationError, ValueError) as exc:  # includes bad JSON
            last_error = f"Invalid answer: {exc}"
            logger.warning("Section %s checklist invalid (attempt %d): %s", section, attempt, exc)
            prompt = retry_prompt(base, str(exc))
        except Exception as exc:  # server down, timeout, bad response
            logger.warning("Section %s model call failed: %s", section, exc)
            error = f"Model call failed: {type(exc).__name__}: {exc}"
            return Failed(error, model_down=isinstance(exc, httpx.ConnectError))
    return Failed(last_error)
