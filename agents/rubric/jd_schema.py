"""Pydantic v2 schema models for parsed job descriptions."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .grounding import align_span, parse_raw_span
from .jd_normalizers import (
    coerce_bool,
    coerce_null_or_int,
    normalize_category,
    normalize_degree,
    normalize_optional_text,
    normalize_seniority,
)

SeniorityLiteral = Literal[
    "intern", "entry", "mid", "senior", "lead", "principal", "academic", "executive"
]
DegreeLiteral = Literal["PhD", "Master's", "Bachelor's", "Associate's", "High School"]
CategoryLiteral = Literal["technical_skill", "experience", "degree", "certification", "other"]

MIN_CHARS_FOR_COMPLETENESS = 150


def _validate_span_bounds(
    span: tuple[int, int] | None, info: ValidationInfo
) -> tuple[int, int] | None:
    if span is None:
        return None
    source_text = (info.context or {}).get("source_text")
    if isinstance(source_text, str) and source_text and span[1] > len(source_text):
        raise ValueError(
            f"source_span end ({span[1]}) exceeds source_text length ({len(source_text)})"
        )
    return span


class ExtractedItem(BaseModel):
    """Extracted responsibility or qualification with character-level grounding."""

    model_config = ConfigDict(str_strip_whitespace=True)

    id: str = ""
    text: str = Field(min_length=3)
    raw_quote: str = Field(min_length=1)
    source_span: tuple[int, int] | None = None
    category: CategoryLiteral = "technical_skill"

    @field_validator("category", mode="before")
    @classmethod
    def _cat(cls, value: Any) -> Any:
        return normalize_category(value)

    @field_validator("source_span", mode="before")
    @classmethod
    def _span(cls, value: Any) -> tuple[int, int] | None:
        return parse_raw_span(value)


class JobMetadata(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1)
    seniority: SeniorityLiteral = "mid"
    domain: str = Field(default="general", min_length=1)
    source_span: tuple[int, int] | None = None

    @field_validator("seniority", mode="before")
    @classmethod
    def _sen(cls, value: Any) -> Any:
        return normalize_seniority(value)

    @field_validator("source_span", mode="before")
    @classmethod
    def _span(cls, value: Any) -> tuple[int, int] | None:
        return parse_raw_span(value)


class ExperienceRequirement(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    min_years: int | None = Field(default=None, ge=0, le=30)
    max_years: int | None = Field(default=None, ge=0, le=40)
    raw_quote: str = ""
    source_span: tuple[int, int] | None = None

    @field_validator("min_years", "max_years", mode="before")
    @classmethod
    def _years(cls, value: Any) -> int | None:
        return coerce_null_or_int(value)

    @field_validator("raw_quote", mode="before")
    @classmethod
    def _quote(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator("source_span", mode="before")
    @classmethod
    def _span(cls, value: Any) -> tuple[int, int] | None:
        return parse_raw_span(value)

    @model_validator(mode="after")
    def _check_year_range(self) -> ExperienceRequirement:
        if (
            self.min_years is not None
            and self.max_years is not None
            and self.max_years < self.min_years
        ):
            raise ValueError(
                f"max_years ({self.max_years}) cannot be less than min_years ({self.min_years})"
            )
        return self


class DegreeRequirement(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, populate_by_name=True)

    level: DegreeLiteral | None = None
    field_of_study: str | None = Field(
        default=None, validation_alias=AliasChoices("field_of_study", "field")
    )
    is_mandatory: bool = True
    raw_quote: str = ""
    source_span: tuple[int, int] | None = None

    @field_validator("level", mode="before")
    @classmethod
    def _lvl(cls, value: Any) -> str | None:
        return normalize_degree(value)

    @field_validator("field_of_study", mode="before")
    @classmethod
    def _fld(cls, value: Any) -> str | None:
        return normalize_optional_text(value)

    @field_validator("is_mandatory", mode="before")
    @classmethod
    def _mand(cls, value: Any) -> bool:
        return True if value is None else coerce_bool(value)

    @field_validator("raw_quote", mode="before")
    @classmethod
    def _quote(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator("source_span", mode="before")
    @classmethod
    def _span(cls, value: Any) -> tuple[int, int] | None:
        return parse_raw_span(value)


class CertificationItem(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1)
    is_mandatory: bool = False
    raw_quote: str = ""
    source_span: tuple[int, int] | None = None

    @field_validator("is_mandatory", mode="before")
    @classmethod
    def _mand(cls, value: Any) -> bool:
        return False if value is None else coerce_bool(value)

    @field_validator("raw_quote", mode="before")
    @classmethod
    def _quote(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator("source_span", mode="before")
    @classmethod
    def _span(cls, value: Any) -> tuple[int, int] | None:
        return parse_raw_span(value)


class ExtractionMetadata(BaseModel):
    method: Literal["llm", "rule_based_fallback"] = "llm"
    parser_version: str = "2.1"
    is_fallback: bool = False
    attempts: int = Field(default=1, ge=1)
    validation_errors: list[str] = Field(default_factory=list)
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)
    source_text_length: int = Field(default=0, ge=0)


class FaithfulnessReport(BaseModel):
    """Audit report verifying whether extracted items match source text spans."""

    total_items_checked: int = Field(default=0, ge=0)
    grounded_items: int = Field(default=0, ge=0)
    unaligned_spans: list[dict[str, Any]] = Field(default_factory=list)
    faithfulness_score: float = Field(default=0.0, ge=0.0, le=1.0)
    is_faithful: bool = True


class ParsedJobDescription(BaseModel):
    """Complete structured deconstruction of a job posting, validated by Pydantic v2."""

    model_config = ConfigDict(str_strip_whitespace=True)

    job_metadata: JobMetadata
    experience_requirement: ExperienceRequirement = Field(default_factory=ExperienceRequirement)
    degree_requirement: DegreeRequirement = Field(default_factory=DegreeRequirement)
    certifications: list[CertificationItem] = Field(default_factory=list)
    responsibilities: list[ExtractedItem] = Field(default_factory=list)
    minimum_qualifications: list[ExtractedItem] = Field(default_factory=list)
    preferred_qualifications: list[ExtractedItem] = Field(default_factory=list)
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)
    source_text: str = ""

    @model_validator(mode="after")
    def _finalize_and_validate(self, info: ValidationInfo) -> ParsedJobDescription:
        ctx = info.context or {}
        source_text = (
            ctx.get("source_text")
            if isinstance(ctx.get("source_text"), str)
            else self.source_text
        )
        title_override = ctx.get("title_override")

        if source_text:
            self.source_text = source_text
            if self.extraction_metadata.source_text_length == 0:
                self.extraction_metadata.source_text_length = len(source_text)

        if isinstance(title_override, str) and title_override.strip():
            self.job_metadata.title = title_override.strip()

        if source_text:
            self.job_metadata.source_span = _validate_span_bounds(
                align_span(source_text, self.job_metadata.title, self.job_metadata.source_span),
                info,
            )
            if self.experience_requirement.raw_quote:
                self.experience_requirement.source_span = _validate_span_bounds(
                    align_span(
                        source_text,
                        self.experience_requirement.raw_quote,
                        self.experience_requirement.source_span,
                    ),
                    info,
                )
            if self.degree_requirement.raw_quote:
                self.degree_requirement.source_span = _validate_span_bounds(
                    align_span(
                        source_text,
                        self.degree_requirement.raw_quote,
                        self.degree_requirement.source_span,
                    ),
                    info,
                )
            for cert in self.certifications:
                cert.source_span = _validate_span_bounds(
                    align_span(source_text, cert.raw_quote or cert.name, cert.source_span), info
                )

        self.responsibilities = self._dedupe_and_align(
            self.responsibilities, "resp", source_text, info
        )
        self.minimum_qualifications = self._dedupe_and_align(
            self.minimum_qualifications, "min", source_text, info
        )
        self.preferred_qualifications = self._dedupe_and_align(
            self.preferred_qualifications, "pref", source_text, info
        )

        if (
            ctx.get("enforce_completeness", False)
            and len(source_text.strip()) > MIN_CHARS_FOR_COMPLETENESS
            and not (
                self.responsibilities
                or self.minimum_qualifications
                or self.preferred_qualifications
            )
        ):
            raise ValueError(
                "No responsibilities or qualifications were extracted from a substantive "
                "job description"
            )

        return self

    @staticmethod
    def _dedupe_and_align(
        items: list[ExtractedItem], prefix: str, source_text: str, info: ValidationInfo
    ) -> list[ExtractedItem]:
        seen = set()
        kept: list[ExtractedItem] = []
        for item in items:
            key = (" ".join(item.raw_quote.split()).lower(), " ".join(item.text.split()).lower())
            if key in seen:
                continue
            seen.add(key)
            if source_text:
                item.source_span = _validate_span_bounds(
                    align_span(source_text, item.raw_quote, item.source_span), info
                )
            item.id = f"{prefix}_{len(kept) + 1:02d}"
            kept.append(item)
        return kept

    def to_dict(self) -> dict[str, Any]:
        """Serialize parsed JD to dictionary."""
        return self.model_dump()
