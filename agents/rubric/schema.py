"""Scoring rubric: weighted dimensions, each with five evidence anchors."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

EvidenceSource = Literal["cv", "links", "code_repos", "publications", "certifications", "interview"]

MIN_DIMENSIONS = 3
MAX_DIMENSIONS = 8
LEVELS = (1, 2, 3, 4, 5)

GENERIC_ANCHORS = {
    1: "No relevant evidence is found.",
    2: "Weak or indirect evidence; claims are stated without detail.",
    3: "Some relevant evidence with limited depth or scope.",
    4: "Clear, specific evidence of solid work in this area.",
    5: "Strong, specific and verifiable evidence of sustained, high-quality work in this area.",
}


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


class ScoringAnchor(BaseModel):
    level: int = Field(ge=1, le=5)
    description: str = Field(min_length=1)  # what evidence earns this level


class Dimension(BaseModel):
    key: str
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    weight: float = Field(gt=0)
    must_have: bool = False  # a missing must-have is reported, never an automatic rejection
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
    def _unique_sources(cls, sources: list[str]) -> list[str]:
        return list(dict.fromkeys(sources))


def repair_anchors(raw: dict) -> bool:
    """Fill missing levels of a raw dimension dict with generic text; True if anything changed.

    Only repairs a pure gap: three or four anchors, each with a distinct level from 1 to 5.
    Anything else (out-of-range or repeated levels) is left for validation to reject.
    """
    anchors = raw.get("anchors")
    if not isinstance(anchors, list) or not 3 <= len(anchors) <= 4:
        return False
    levels = [a.get("level") if isinstance(a, dict) else None for a in anchors]
    if not all(isinstance(v, int) and v in LEVELS for v in levels) or len(set(levels)) != len(
        levels
    ):
        return False
    by_level = {a["level"]: a for a in anchors}
    raw["anchors"] = [
        by_level.get(level, {"level": level, "description": GENERIC_ANCHORS[level]})
        for level in LEVELS
    ]
    return True


class RubricDraft(BaseModel):
    dimensions: list[Dimension]
    notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source: Literal["llm", "fallback"] = "llm"  # set by the generator, not by the model

    @model_validator(mode="before")
    @classmethod
    def _repair(cls, data):
        if not isinstance(data, dict) or not isinstance(data.get("dimensions"), list):
            return data
        data = dict(data)
        warnings = list(data.get("warnings") or [])
        dimensions = []
        for raw in data["dimensions"]:
            if isinstance(raw, dict):
                raw = dict(raw)
                if repair_anchors(raw):
                    warnings.append(f"Dimension '{raw.get('key')}': missing anchor levels filled")
            dimensions.append(raw)
        data["dimensions"] = dimensions
        data["warnings"] = warnings
        return data

    @model_validator(mode="after")
    def _normalise(self):
        kept, keys, names = [], set(), set()
        for dim in self.dimensions:
            name = dim.name.strip().casefold()
            if dim.key in keys or name in names:
                self.warnings.append(f"Duplicate dimension '{dim.key}' removed")
                continue
            keys.add(dim.key)
            names.add(name)
            kept.append(dim)
        if not MIN_DIMENSIONS <= len(kept) <= MAX_DIMENSIONS:
            raise ValueError(
                f"a rubric needs {MIN_DIMENSIONS} to {MAX_DIMENSIONS} distinct dimensions, "
                f"got {len(kept)}"
            )
        total = sum(d.weight for d in kept)
        for dim in kept:
            dim.weight = round(dim.weight / total, 3)
        kept[-1].weight = round(1.0 - sum(d.weight for d in kept[:-1]), 3)
        if kept[-1].weight <= 0:
            raise ValueError("weights are too uneven to normalise")
        self.dimensions = kept
        return self
