"""Sparse job-description gate and recruiter clarification request builder (Phase 3)."""

from __future__ import annotations

from dataclasses import dataclass

from .grounding import check_faithfulness
from .jd_schema import FaithfulnessReport, ParsedJobDescription
from .receiver import ReceivedJobDescription

# Minimum boilerplate-stripped posting characters expected for a substantive JD.
SPARSE_MIN_CLEAN_CHARS: int = 200

# Minimum combined count of extracted required/preferred skills, responsibilities,
# certifications, and degree/experience requirements needed for confident synthesis.
SPARSE_MIN_TOTAL_SIGNALS: int = 3

# Minimum required/minimum qualification entries expected when responsibilities are absent.
SPARSE_MIN_REQ_SKILLS: int = 2

# Minimum character-grounded spans in raw JD text when parsed items exist.
SPARSE_MIN_GROUNDED_SPANS: int = 2

# Minimum faithfulness ratio below which extracted criteria are considered poorly grounded.
SPARSE_MIN_FAITHFULNESS: float = 0.50

SPARSE_PREFIX = "sparse: "
CLARIFICATION_PREFIX = "clarification: "
SPARSE_NOTICE = (
    f"{SPARSE_PREFIX}This draft was generated from a sparse job posting; "
    "review and clarify requirements before approving."
)

MIN_CLARIFICATIONS = 2
MAX_CLARIFICATIONS = 4


@dataclass(frozen=True)
class SparsityAssessment:
    """Signal summary and clarification prompts produced by the sparse-JD gate."""

    is_sparse: bool
    clean_text_chars: int
    required_count: int
    preferred_count: int
    responsibility_count: int
    total_signals: int
    grounded_spans: int
    faithfulness_score: float
    reasons: tuple[str, ...]
    clarification_requests: tuple[str, ...]


def _build_clarification_requests(
    parsed: ParsedJobDescription,
    *,
    clean_chars: int,
    required_count: int,
    responsibility_count: int,
    grounded_spans: int,
) -> list[str]:
    """Generate 2 to 4 concrete recruiter questions targeting missing posting details."""
    questions: list[str] = []
    title = (parsed.job_metadata.title or "this role").strip() or "this role"

    if required_count < SPARSE_MIN_REQ_SKILLS:
        questions.append(
            f"Which core tools, technical skills, or domain capabilities are non-negotiable "
            f"must-haves for {title}?"
        )

    if responsibility_count == 0:
        questions.append(
            f"What are the primary day-to-day deliverables and responsibilities expected "
            f"during the first 6 months in {title}?"
        )

    exp = parsed.experience_requirement
    has_exp = (
        exp.min_years is not None
        or exp.max_years is not None
        or bool((exp.raw_quote or "").strip())
    )
    if not has_exp or parsed.job_metadata.seniority == "mid":
        questions.append(
            f"What target seniority level or minimum years of relevant experience differentiate "
            f"strong vs. borderline candidates for {title}?"
        )

    if not parsed.degree_requirement.level and not parsed.certifications:
        questions.append(
            "Are any formal degrees, professional licenses, or industry certifications "
            "mandatory for screening or compliance?"
        )

    if len(questions) < MIN_CLARIFICATIONS and (
        clean_chars < SPARSE_MIN_CLEAN_CHARS or grounded_spans < SPARSE_MIN_GROUNDED_SPANS
    ):
        questions.append(
            "Which candidate artifacts (work history, code repositories, portfolio links, "
            "or certifications) should reviewers prioritize when evidence is thin?"
        )

    if len(questions) < MIN_CLARIFICATIONS:
        questions.append(
            "What measurable outcomes distinguish a Level 4/5 candidate from an entry-level "
            "applicant for this role?"
        )

    return questions[:MAX_CLARIFICATIONS]


def assess_sparsity(
    parsed: ParsedJobDescription,
    received: ReceivedJobDescription,
    *,
    faithfulness: FaithfulnessReport | None = None,
) -> SparsityAssessment:
    """Evaluate whether a parsed JD lacks enough signal to synthesize a high-confidence rubric."""
    raw_source = received.raw_text or parsed.source_text or received.clean_text
    faith = faithfulness or check_faithfulness(parsed, raw_source)

    required_count = len(parsed.minimum_qualifications)
    preferred_count = len(parsed.preferred_qualifications)
    responsibility_count = len(parsed.responsibilities)
    cert_count = len(parsed.certifications)
    has_degree = 1 if parsed.degree_requirement.level else 0
    exp = parsed.experience_requirement
    has_exp = (
        1
        if (
            exp.min_years is not None
            or exp.max_years is not None
            or bool((exp.raw_quote or "").strip())
        )
        else 0
    )

    total_signals = (
        required_count
        + preferred_count
        + responsibility_count
        + cert_count
        + has_degree
        + has_exp
    )
    clean_chars = len(received.clean_text.strip())
    grounded_spans = faith.grounded_items if faith.total_items_checked > 0 else 0

    reasons: list[str] = []
    if clean_chars < SPARSE_MIN_CLEAN_CHARS:
        reasons.append("clean_text_short")
    if total_signals < SPARSE_MIN_TOTAL_SIGNALS:
        reasons.append("low_signal_count")
    if required_count < SPARSE_MIN_REQ_SKILLS and responsibility_count == 0:
        reasons.append("missing_core_criteria")
    if (
        faith.total_items_checked > 0
        and grounded_spans < SPARSE_MIN_GROUNDED_SPANS
        and faith.faithfulness_score < SPARSE_MIN_FAITHFULNESS
    ):
        reasons.append("low_faithfulness_grounding")

    is_sparse = bool(reasons)
    clarifications = (
        _build_clarification_requests(
            parsed,
            clean_chars=clean_chars,
            required_count=required_count,
            responsibility_count=responsibility_count,
            grounded_spans=grounded_spans,
        )
        if is_sparse
        else []
    )

    return SparsityAssessment(
        is_sparse=is_sparse,
        clean_text_chars=clean_chars,
        required_count=required_count,
        preferred_count=preferred_count,
        responsibility_count=responsibility_count,
        total_signals=total_signals,
        grounded_spans=grounded_spans,
        faithfulness_score=faith.faithfulness_score,
        reasons=tuple(reasons),
        clarification_requests=tuple(clarifications),
    )


def format_sparse_warnings(assessment: SparsityAssessment) -> list[str]:
    """Format sparse status and clarification prompts as non-blocking rubric warnings."""
    if not assessment.is_sparse:
        return []
    return [
        SPARSE_NOTICE,
        *(f"{CLARIFICATION_PREFIX}{q}" for q in assessment.clarification_requests),
    ]


__all__ = [
    "CLARIFICATION_PREFIX",
    "MAX_CLARIFICATIONS",
    "MIN_CLARIFICATIONS",
    "SPARSE_MIN_CLEAN_CHARS",
    "SPARSE_MIN_FAITHFULNESS",
    "SPARSE_MIN_GROUNDED_SPANS",
    "SPARSE_MIN_REQ_SKILLS",
    "SPARSE_MIN_TOTAL_SIGNALS",
    "SPARSE_NOTICE",
    "SPARSE_PREFIX",
    "SparsityAssessment",
    "assess_sparsity",
    "format_sparse_warnings",
]
