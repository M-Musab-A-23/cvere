"""Rubric generation package: modular JD ingestion, parsing, and grounding."""

from .boilerplate import BoilerplateStripper, strip_boilerplate
from .grounding import align_span, check_faithfulness, extract_json_object
from .ingest import DocumentExtractor, ingest_document
from .jd_schema import (
    CertificationItem,
    DegreeRequirement,
    ExperienceRequirement,
    ExtractedItem,
    ExtractionMetadata,
    FaithfulnessReport,
    JobMetadata,
    ParsedJobDescription,
)
from .lint import find_terms, lint_posting, lint_rubric
from .parser import (
    JobDescriptionParsingEngine,
    build_retry_prompt,
    format_validation_errors,
    parse_job_description,
    validate_parsed_jd,
)
from .receiver import ReceivedJobDescription, receive_job_description
from .rule_fallback import RuleBasedFallbackParser
from .schema import Dimension, RubricDraft, ScoringAnchor

__all__ = [
    "BoilerplateStripper",
    "CertificationItem",
    "DegreeRequirement",
    "Dimension",
    "DocumentExtractor",
    "ExperienceRequirement",
    "ExtractedItem",
    "ExtractionMetadata",
    "FaithfulnessReport",
    "JobDescriptionParsingEngine",
    "JobMetadata",
    "ParsedJobDescription",
    "ReceivedJobDescription",
    "RubricDraft",
    "RuleBasedFallbackParser",
    "ScoringAnchor",
    "align_span",
    "build_retry_prompt",
    "check_faithfulness",
    "extract_json_object",
    "find_terms",
    "format_validation_errors",
    "ingest_document",
    "lint_posting",
    "lint_rubric",
    "parse_job_description",
    "receive_job_description",
    "strip_boilerplate",
    "validate_parsed_jd",
]
