"""Section agents: one model call per profile section, validated and grounded in cited claims."""

import json
import logging
import re
from dataclasses import dataclass, field

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from backend.app import llm

from .blind import prestige_mentions, protected_mentions
from .claims import SECTIONS, Claim
from .fallback import fallback_dimension
from .prompts import SYSTEM_PROMPT, build_prompt, retry_prompt

logger = logging.getLogger(__name__)

TEMPERATURE = 0.1
MAX_ATTEMPTS = 2
TIMEOUT_SECONDS = 600.0
MAX_SENTENCES = 2

# Rubric evidence sources a section can draw on. "cv" covers every section.
SECTION_SOURCES = {
    "education": {"cv"},
    "experience": {"cv"},
    "projects": {"cv", "code_repos", "links"},
    "skills": {"cv"},
    "credentials": {"cv", "links", "code_repos", "certifications", "publications"},
}
assert set(SECTION_SOURCES) == set(SECTIONS)

NO_CITATION = "no cited evidence"


def relevant_dimensions(section: str, dimensions: list[dict]) -> list[dict]:
    sources = SECTION_SOURCES[section]
    return [d for d in dimensions if sources & set(d.get("evidence_sources", []))]


@dataclass
class DimResult:
    dimension_key: str
    level: int | None
    cited_claims: list[str] = field(default_factory=list)
    rationale: str = ""
    source: str = "llm"  # "llm" or "fallback"
    notes: list[str] = field(default_factory=list)


@dataclass
class SectionResult:
    section: str
    source: str  # "llm" or "fallback"
    results: list[DimResult]
    error: str | None = None  # why the model was not used, for a fallback section
    notes: list[str] = field(default_factory=list)
    flags: list[dict] = field(default_factory=list)
    model_down: bool = False


class _Item(BaseModel):
    dimension_key: str
    level: int | None = Field(default=None, ge=1, le=5)
    cited_claims: list[str] = Field(default_factory=list)
    rationale: str = ""

    @field_validator("cited_claims", mode="before")
    @classmethod
    def _as_list(cls, value):
        if value is None:
            return []
        return [value] if isinstance(value, str) else value

    @field_validator("rationale", mode="before")
    @classmethod
    def _text(cls, value):
        return "" if value is None else value


class _Answer(BaseModel):
    dimensions: list[_Item]

    @model_validator(mode="before")
    @classmethod
    def _accept_bare_list(cls, data):
        return {"dimensions": data} if isinstance(data, list) else data


def shorten(rationale: str) -> str:
    """Keep at most two sentences."""
    sentences = re.split(r"(?<=[.!?])\s+", rationale.strip())
    return " ".join(sentences[:MAX_SENTENCES]).strip()


def validate_answer(
    raw: str, claim_ids: set[str], dimension_keys: list[str]
) -> tuple[list[DimResult], list[str]]:
    """Parse a model answer and enforce grounding. Raises ValidationError or ValueError for an
    answer that is malformed (the caller retries); fixes anything it can repair itself.

    Returns the results (one per allowed dimension) and section-level notes.
    """
    answer = _Answer.model_validate(json.loads(raw))
    notes: list[str] = []
    by_key: dict[str, DimResult] = {}
    for item in answer.dimensions:
        if item.dimension_key not in dimension_keys:
            notes.append(f"Dropped unknown dimension '{item.dimension_key}'")
            continue
        if item.dimension_key in by_key:
            continue
        result = DimResult(item.dimension_key, item.level, rationale=shorten(item.rationale))
        cited = list(dict.fromkeys(item.cited_claims))
        result.cited_claims = [c for c in cited if c in claim_ids]
        if dropped := [c for c in cited if c not in claim_ids]:
            result.notes.append(f"Removed unknown claim ids: {', '.join(dropped)}")
        if result.level is not None and not result.cited_claims:
            result.level = None
            result.notes.append(NO_CITATION)
        if protected := protected_mentions(result.rationale):
            result.notes.append(f"Rationale mentions a protected attribute: {', '.join(protected)}")
        if prestige := prestige_mentions(result.rationale):
            result.notes.append(f"Rationale mentions institution prestige: {', '.join(prestige)}")
        by_key[item.dimension_key] = result

    results = []
    for key in dimension_keys:
        results.append(by_key.get(key) or DimResult(key, None, notes=["Not returned by the model"]))
    return results, notes


def _flags(results: list[DimResult], section: str) -> list[dict]:
    flags = []
    for result in results:
        for note in result.notes:
            if note.startswith("Rationale mentions"):
                flags.append(
                    {
                        "type": "rationale_flagged",
                        "section": section,
                        "dimension_key": result.dimension_key,
                        "detail": note,
                    }
                )
    return flags


def _fallback_section(
    section: str, claims: list[Claim], verdicts: dict[str, str], dimensions: list[dict], error: str
) -> SectionResult:
    results = []
    for dim in dimensions:
        raw = fallback_dimension(dim, claims, verdicts)
        results.append(
            DimResult(
                raw["dimension_key"],
                raw["level"],
                raw["cited_claims"],
                raw["rationale"],
                source="fallback",
                notes=raw["notes"],
            )
        )
    return SectionResult(section, "fallback", results, error=error)


def run_section(
    section: str,
    claims: list[Claim],
    verdicts: dict[str, str],
    dimensions: list[dict],
    model_down: bool = False,
) -> SectionResult | None:
    """Assess one section. `claims` are already blinded; `verdicts` maps claim id to verdict.

    Returns None when the section has no claims or no relevant dimensions (no call is made).
    With `model_down` the model is not called at all. The result's `model_down` is set when the
    server could not be reached, so the caller can skip it for the remaining sections.
    """
    dims = relevant_dimensions(section, dimensions)
    if not claims or not dims:
        return None
    if model_down:
        result = _fallback_section(section, claims, verdicts, dims, "Model unavailable")
        result.model_down = True
        return result

    claim_ids = {c.id for c in claims}
    keys = [d["key"] for d in dims]
    base = build_prompt(
        section, [{"id": c.id, "text": c.text, "verdict": verdicts[c.id]} for c in claims], dims
    )
    prompt, last_error = base, "no answer"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            raw = llm.generate_json(
                prompt, system=SYSTEM_PROMPT, temperature=TEMPERATURE, timeout=TIMEOUT_SECONDS
            )
            results, notes = validate_answer(raw, claim_ids, keys)
            return SectionResult(
                section, "llm", results, notes=notes, flags=_flags(results, section)
            )
        except (ValidationError, ValueError) as exc:  # includes bad JSON
            last_error = f"Invalid answer: {exc}"
            logger.warning("Section %s answer invalid (attempt %d): %s", section, attempt, exc)
            prompt = retry_prompt(base, str(exc))
        except Exception as exc:  # server down, timeout, bad response
            last_error = f"Model call failed: {type(exc).__name__}: {exc}"
            logger.warning("Section %s model call failed: %s", section, exc)
            result = _fallback_section(section, claims, verdicts, dims, last_error)
            result.model_down = isinstance(exc, httpx.ConnectError)
            return result
    return _fallback_section(section, claims, verdicts, dims, last_error)
