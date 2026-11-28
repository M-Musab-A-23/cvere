"""Rubric generation package: modular JD ingestion, parsing, synthesis, and lint."""

from .boilerplate import BoilerplateStripper, strip_boilerplate
from .fallback import FALLBACK_WARNING, fallback_rubric
from .generate import (
    apply_lint,
    enforce_must_have_cap,
    generate_rubric,
    strip_soft_skill_must_haves,
)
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
from .prompt import SYSTEM_PROMPT, build_prompt, build_synthesis_prompt, retry_prompt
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
    "FALLBACK_WARNING",
    "FaithfulnessReport",
    "JobDescriptionParsingEngine",
    "JobMetadata",
    "ParsedJobDescription",
    "ReceivedJobDescription",
    "RubricDraft",
    "RuleBasedFallbackParser",
    "SYSTEM_PROMPT",
    "ScoringAnchor",
    "align_span",
    "apply_lint",
    "build_prompt",
    "build_retry_prompt",
    "build_synthesis_prompt",
    "check_faithfulness",
    "enforce_must_have_cap",
    "extract_json_object",
    "fallback_rubric",
    "find_terms",
    "format_validation_errors",
    "generate_rubric",
    "ingest_document",
    "lint_posting",
    "lint_rubric",
    "parse_job_description",
    "receive_job_description",
    "retry_prompt",
    "strip_boilerplate",
    "strip_soft_skill_must_haves",
    "validate_parsed_jd",
]
