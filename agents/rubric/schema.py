"""Pydantic v2 schema and normalisation rules for scoring rubrics."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EvidenceSource = Literal[
    "cv",
    "links",
    "code_repos",
    "publications",
    "certifications",
    "interview",
]

MIN_DIMENSIONS = 3
MAX_DIMENSIONS = 8
MAX_TRACE_ENTRIES = 64
MAX_TRACE_ISSUE_CODES = 16
LEVELS = (1, 2, 3, 4, 5)

GENERIC_ANCHORS: dict[int, str] = {
    1: "No relevant evidence is found.",
    2: "Weak or indirect evidence; claims are stated without detail.",
    3: "Some relevant evidence with limited depth or scope.",
    4: "Clear, specific evidence of solid work in this area.",
    5: "Strong, specific and verifiable evidence of sustained, high-quality work in this area.",
}


def slugify(value: str) -> str:
    """Convert an arbitrary label into a lowercase snake_case identifier."""
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


class ScoringAnchor(BaseModel):
    """Single scoring level anchor (1 through 5) for a rubric dimension."""

    model_config = ConfigDict(str_strip_whitespace=True)

    level: int = Field(ge=1, le=5)
    description: str = Field(min_length=1)

    @field_validator("level", mode="before")
    @classmethod
    def _reject_bool_level(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("level must be an integer, not a boolean")
        return value


class Dimension(BaseModel):
    """Single scored dimension with strictly 7 serialized fields."""

    model_config = ConfigDict(str_strip_whitespace=True)

    key: str
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    weight: float = Field(gt=0, allow_inf_nan=False)
    must_have: bool = False
    evidence_sources: list[EvidenceSource] = Field(min_length=1)
    anchors: list[ScoringAnchor]

    @field_validator("key")
    @classmethod
    def _snake_case(cls, value: str) -> str:
        slug = slugify(value)
        if not slug:
            raise ValueError("key must contain letters or digits")
        return slug

    @field_validator("anchors")
    @classmethod
    def _five_levels(cls, anchors: list[ScoringAnchor]) -> list[ScoringAnchor]:
        if sorted(a.level for a in anchors) != list(LEVELS):
            raise ValueError("anchors must be exactly one per level, levels 1 to 5")
        return sorted(anchors, key=lambda a: a.level)

    @field_validator("evidence_sources")
    @classmethod
    def _unique_sources(cls, sources: list[EvidenceSource]) -> list[EvidenceSource]:
        return list(dict.fromkeys(sources))


def repair_anchors(raw: dict[str, Any]) -> bool:
    """Fill missing anchor levels from GENERIC_ANCHORS when 3 or 4 valid distinct levels exist."""
    anchors = raw.get("anchors")
    if not isinstance(anchors, list) or not (3 <= len(anchors) <= 4):
        return False
    if not all(isinstance(a, dict) for a in anchors):
        return False
    levels = [a.get("level") for a in anchors]
    if not all(isinstance(v, int) and not isinstance(v, bool) and v in LEVELS for v in levels):
        return False
    if len(set(levels)) != len(levels):
        return False

    by_level = {a["level"]: a for a in anchors}
    raw["anchors"] = [
        by_level.get(level, {"level": level, "description": GENERIC_ANCHORS[level]})
        for level in LEVELS
    ]
    return True


class TraceEntry(BaseModel):
    """Compact, raw-JD-free execution audit record for one rubric pipeline step."""

    model_config = ConfigDict(str_strip_whitespace=True)

    stage: str = Field(min_length=1, max_length=64)
    iteration: int = Field(default=0, ge=0)
    action: str = Field(min_length=1, max_length=64)
    outcome: str = Field(min_length=1, max_length=64)
    issue_codes: list[str] = Field(default_factory=list)
    duration_ms: int = Field(default=0, ge=0)
    llm_calls: int = Field(default=0, ge=0)

    @field_validator("issue_codes")
    @classmethod
    def _clean_issue_codes(cls, codes: list[str]) -> list[str]:
        cleaned = [c.strip()[:64] for c in codes if isinstance(c, str) and c.strip()]
        return list(dict.fromkeys(cleaned))[:MAX_TRACE_ISSUE_CODES]


class RubricDraft(BaseModel):
    """Validated, deduplicated, and weight-normalised rubric draft."""

    dimensions: list[Dimension]
    notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source: Literal["llm", "fallback"] = "llm"
    is_sparse_posting: bool = False
    clarification_requests: list[str] = Field(default_factory=list)
    trace: list[TraceEntry] = Field(default_factory=list)

    @field_validator("trace")
    @classmethod
    def _bound_trace(cls, entries: list[TraceEntry]) -> list[TraceEntry]:
        return list(entries)[:MAX_TRACE_ENTRIES]

    @model_validator(mode="before")
    @classmethod
    def _repair(cls, data: Any) -> Any:
        if not isinstance(data, dict) or not isinstance(data.get("dimensions"), list):
            return data
        copied = dict(data)
        warnings = list(copied.get("warnings") or [])
        seen_keys: set[str] = set()
        seen_names: set[str] = set()
        dims: list[Any] = []
        for item in copied["dimensions"]:
            if isinstance(item, dict):
                raw = dict(item)
                repaired = repair_anchors(raw)
                raw_key = raw.get("key")
                raw_name = raw.get("name")
                key_label = slugify(raw_key) if isinstance(raw_key, str) else None
                norm_name = raw_name.strip().casefold() if isinstance(raw_name, str) else None
                is_duplicate = (bool(key_label) and key_label in seen_keys) or (
                    bool(norm_name) and norm_name in seen_names
                )
                if not is_duplicate:
                    if key_label:
                        seen_keys.add(key_label)
                    if norm_name:
                        seen_names.add(norm_name)
                    if repaired:
                        label = key_label or raw_key
                        warnings.append(f"Dimension '{label}': missing anchor levels filled")
                dims.append(raw)
            else:
                if isinstance(item, Dimension):
                    seen_keys.add(item.key)
                    seen_names.add(item.name.strip().casefold())
                dims.append(item)
        copied["dimensions"] = dims
        copied["warnings"] = warnings
        return copied

    @model_validator(mode="after")
    def _normalise(self) -> RubricDraft:
        seen_keys: set[str] = set()
        seen_names: set[str] = set()
        kept: list[Dimension] = []
        for dim in self.dimensions:
            norm_name = dim.name.strip().casefold()
            if dim.key in seen_keys or norm_name in seen_names:
                self.warnings.append(f"Duplicate dimension '{dim.key}' removed")
                continue
            seen_keys.add(dim.key)
            seen_names.add(norm_name)
            kept.append(dim.model_copy())

        if not MIN_DIMENSIONS <= len(kept) <= MAX_DIMENSIONS:
            raise ValueError(
                f"a rubric needs {MIN_DIMENSIONS} to {MAX_DIMENSIONS} distinct dimensions, "
                f"got {len(kept)}"
            )

        total = sum(d.weight for d in kept)
        for dim in kept:
            dim.weight = round(dim.weight / total, 3)
        kept[-1].weight = round(1.0 - sum(d.weight for d in kept[:-1]), 3)
        if any(d.weight <= 0 for d in kept):
            raise ValueError("weights are too uneven to normalise")

        self.warnings = list(dict.fromkeys(self.warnings))
        self.dimensions = kept
        return self


class SkeletonDimension(BaseModel):
    """Outline of a single rubric dimension before scoring anchors are authored."""

    model_config = ConfigDict(str_strip_whitespace=True)

    key: str
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    weight: float = Field(gt=0, allow_inf_nan=False)
    must_have: bool = False
    evidence_sources: list[EvidenceSource] = Field(min_length=1)

    @field_validator("key")
    @classmethod
    def _snake_case(cls, value: str) -> str:
        slug = slugify(value)
        if not slug:
            raise ValueError("key must contain letters or digits")
        return slug

    @field_validator("evidence_sources")
    @classmethod
    def _unique_sources(cls, sources: list[EvidenceSource]) -> list[EvidenceSource]:
        return list(dict.fromkeys(sources))


class RubricSkeleton(BaseModel):
    """Validated, deduplicated, and weight-normalised rubric outline (3 to 8 dimensions)."""

    dimensions: list[SkeletonDimension]
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _normalise(self) -> RubricSkeleton:
        seen_keys: set[str] = set()
        seen_names: set[str] = set()
        kept: list[SkeletonDimension] = []
        for dim in self.dimensions:
            norm_name = dim.name.strip().casefold()
            if dim.key in seen_keys or norm_name in seen_names:
                continue
            seen_keys.add(dim.key)
            seen_names.add(norm_name)
            kept.append(dim.model_copy())

        if not MIN_DIMENSIONS <= len(kept) <= MAX_DIMENSIONS:
            raise ValueError(
                f"a rubric skeleton needs {MIN_DIMENSIONS} to {MAX_DIMENSIONS} distinct "
                f"dimensions, got {len(kept)}"
            )

        total = sum(d.weight for d in kept)
        for dim in kept:
            dim.weight = round(dim.weight / total, 3)
        kept[-1].weight = round(1.0 - sum(d.weight for d in kept[:-1]), 3)
        if any(d.weight <= 0 for d in kept):
            raise ValueError("weights are too uneven to normalise")

        self.dimensions = kept
        return self
