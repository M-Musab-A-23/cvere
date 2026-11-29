"""Prompt construction and retry feedback for Stage 3B dynamic rubric synthesis."""

from __future__ import annotations

import json
from collections.abc import Iterable

from .jd_schema import ParsedJobDescription
from .lint import MAX_MUST_HAVE, MAX_WEIGHT
from .receiver import ReceivedJobDescription
from .schema import MAX_DIMENSIONS, MIN_DIMENSIONS

MAX_CHARS = 6000
_MAX_ERROR_CHARS = 800

EXAMPLE = json.dumps(
    {
        "dimensions": [
            {
                "key": "backend_api_engineering",
                "name": "Backend API Engineering",
                "description": (
                    "Designs, builds, and maintains production backend services and APIs."
                ),
                "weight": 0.4,
                "must_have": True,
                "evidence_sources": ["cv", "code_repos"],
                "anchors": [
                    {
                        "level": 1,
                        "description": (
                            "No backend service or API development appears in the CV or "
                            "repositories."
                        ),
                    },
                    {
                        "level": 2,
                        "description": (
                            "Completed small course or tutorial endpoints without production "
                            "deployment."
                        ),
                    },
                    {
                        "level": 3,
                        "description": (
                            "Built and tested multi-endpoint REST services for at least one "
                            "project."
                        ),
                    },
                    {
                        "level": 4,
                        "description": (
                            "Shipped and maintained production APIs with schema migrations and "
                            "automated tests."
                        ),
                    },
                    {
                        "level": 5,
                        "description": (
                            "Architected high-throughput distributed APIs with documented SLOs "
                            "and zero-downtime releases."
                        ),
                    },
                ],
            },
            {
                "key": "relational_database_design",
                "name": "Relational Database Design",
                "description": (
                    "Models schemas, writes queries, and tunes relational database performance."
                ),
                "weight": 0.35,
                "must_have": True,
                "evidence_sources": ["cv", "code_repos"],
                "anchors": [
                    {
                        "level": 1,
                        "description": (
                            "No relational schema modeling or SQL query work is documented."
                        ),
                    },
                    {
                        "level": 2,
                        "description": (
                            "Wrote basic single-table queries in coursework without indexing or "
                            "migrations."
                        ),
                    },
                    {
                        "level": 3,
                        "description": (
                            "Designed normalized multi-table schemas and joins for an "
                            "application."
                        ),
                    },
                    {
                        "level": 4,
                        "description": (
                            "Maintained production PostgreSQL schemas, indexes, and query "
                            "optimizations."
                        ),
                    },
                    {
                        "level": 5,
                        "description": (
                            "Led database partitioning, query plan tuning, and replication "
                            "across high-volume workloads."
                        ),
                    },
                ],
            },
            {
                "key": "automated_testing_ci",
                "name": "Automated Testing and CI",
                "description": (
                    "Writes automated test suites and maintains continuous integration pipelines."
                ),
                "weight": 0.25,
                "must_have": False,
                "evidence_sources": ["cv", "code_repos"],
                "anchors": [
                    {
                        "level": 1,
                        "description": (
                            "No automated tests or CI workflow files appear in submitted work."
                        ),
                    },
                    {
                        "level": 2,
                        "description": (
                            "Includes isolated unit checks without mocking, fixtures, or CI "
                            "automation."
                        ),
                    },
                    {
                        "level": 3,
                        "description": (
                            "Writes unit and integration tests executed on pull requests via CI."
                        ),
                    },
                    {
                        "level": 4,
                        "description": (
                            "Maintains comprehensive automated test suites covering edge cases "
                            "and failure modes."
                        ),
                    },
                    {
                        "level": 5,
                        "description": (
                            "Establishes team-wide test harnesses, contract tests, and gated "
                            "release pipelines."
                        ),
                    },
                ],
            },
        ],
        "notes": [],
    },
    indent=2,
)

SYSTEM_PROMPT = f"""You are an expert hiring rubric designer.
Given a structured job description and clean posting context, return ONLY a valid JSON object \
(no markdown, no code fences, no extra prose) with top-level keys "dimensions" and "notes".

STRICT RULES:
1. Dimensions count: produce {MIN_DIMENSIONS} to {MAX_DIMENSIONS} distinct dimensions covering \
the core requirements and responsibilities of the role.
2. Dimension schema: each item in "dimensions" MUST have exactly these 7 fields:
   - "key": lowercase snake_case identifier
   - "name": concise human-readable dimension title
   - "description": clear 1-sentence evaluation scope
   - "weight": positive float; weights across all dimensions must be balanced \
(keep every weight <= {MAX_WEIGHT} when 3 or more dimensions exist, e.g. 0.35 / 0.35 / 0.30 \
on 3 dimensions) and sum to 1.0
   - "must_have": boolean; use at most {MAX_MUST_HAVE} must_have=true dimensions total, focused \
on non-negotiable prerequisites. When a mandatory degree or years-of-experience prerequisite \
is present, include it as a dedicated prerequisite dimension (and avoid dropping required \
academic credentials). Generic soft skills (communication, teamwork, collaboration, \
attitude, soft_skill) must NEVER be must_have (never must_have).
   - "evidence_sources": non-empty list chosen strictly from \
["cv", "links", "code_repos", "publications", "certifications", "interview"] matching how the \
skill is actually verified (use "publications" for academic/research papers or grants, \
"code_repos" for software/engineering/ML/infra code, "certifications" for licenses or \
credentials, "interview" for teaching/lecturing/advising/communication/spoken language, \
"links" for portfolios or demos). If duties involve teaching, lecturing, or advising, include \
a teaching/pedagogy dimension with "interview" in evidence_sources.
   - "anchors": list of exactly 5 objects with integer "level" (1, 2, 3, 4, 5) and concrete \
"description".
3. Observable anchors: every anchor description (levels 1 to 5) MUST cite concrete, verifiable \
deliverables or metrics using action/artifact terms (e.g., "built", "deployed", "maintained", \
"published", "tested", "architected", "pipeline", "repository", "cluster", "journal", \
"conference", "certification", "years"). STRICTLY FORBIDDEN words/phrases in anchors: \
"good", "excellent", "strong", "proficient", "familiar", "knowledge of", "understanding of", \
"experience with".
4. Zero university-prestige bias: NEVER reward or require "top university", "Ivy League", \
"tier 1", or institution prestige.
5. Protected-attribute neutrality: NEVER include age, gender, marital status, religion, \
nationality, ethnicity, disability, pregnancy, photo, appearance, or native-speaker \
requirements UNLESS explicitly requested as a recruiter/client role or language requirement. \
When an explicit recruiter role or language requirement is present, preserve it accurately \
and record it in "notes" (e.g. "Recruiter preference: ..." or "Language requirement: ...").

Example output matching the exact JSON schema:
{EXAMPLE}
"""


def _format_prefs(explicit_preferences: Iterable[str] | None) -> list[str]:
    if explicit_preferences is None:
        return []
    items = (
        [explicit_preferences] if isinstance(explicit_preferences, str) else explicit_preferences
    )
    return [item.strip() for item in items if isinstance(item, str) and item.strip()]


def _format_parsed_sections(
    parsed: ParsedJobDescription,
    *,
    requirements: str = "",
    explicit_preferences: Iterable[str] | None = None,
) -> str:
    meta = parsed.job_metadata
    lines: list[str] = [
        f"Job Title: {meta.title}",
        f"Seniority: {meta.seniority}",
        f"Domain: {meta.domain}",
    ]

    prefs = _format_prefs(explicit_preferences)
    if prefs:
        lines.append("\nExplicit Recruiter Preferences (preserve in rubric & notes):")
        for pref in prefs:
            lines.append(f"- {pref}")

    deg = parsed.degree_requirement
    if deg.level:
        field_part = f" in {deg.field_of_study}" if deg.field_of_study else ""
        if deg.is_mandatory:
            lines.append(
                f"Degree Requirement (MANDATORY prerequisite -> include in rubric): "
                f"{deg.level}{field_part}"
            )
        else:
            lines.append(f"Degree Requirement (preferred): {deg.level}{field_part}")

    exp = parsed.experience_requirement
    if exp.min_years is not None or exp.max_years is not None or exp.raw_quote:
        if exp.min_years is not None and exp.max_years is not None:
            yr_text = f"{exp.min_years}-{exp.max_years} years"
        elif exp.min_years is not None:
            yr_text = f"{exp.min_years}+ years"
        elif exp.max_years is not None:
            yr_text = f"up to {exp.max_years} years"
        else:
            yr_text = exp.raw_quote
        lines.append(f"Experience Requirement: {yr_text}")

    if parsed.certifications:
        cert_labels = [
            f"{c.name} ({'mandatory' if c.is_mandatory else 'preferred'})"
            for c in parsed.certifications
        ]
        lines.append("Certifications: " + "; ".join(cert_labels))

    if parsed.minimum_qualifications:
        lines.append("\nMinimum Qualifications (higher priority / candidate for must_have):")
        for item in parsed.minimum_qualifications:
            lines.append(f"- [{item.category}] {item.text}")

    if parsed.preferred_qualifications:
        lines.append("\nPreferred Qualifications (lower weight / must_have=false):")
        for item in parsed.preferred_qualifications:
            lines.append(f"- [{item.category}] {item.text}")

    if parsed.responsibilities:
        lines.append("\nResponsibilities (role duties / must_have=false unless essential):")
        for item in parsed.responsibilities:
            lines.append(f"- {item.text}")

    if requirements.strip():
        lines.append(f"\nAdditional Recruiter Requirements:\n{requirements.strip()}")

    return "\n".join(lines)


def _append_bounded_context(header_body: str, context: str, label: str) -> str:
    clean_ctx = context.strip()
    if not clean_ctx:
        return header_body[:MAX_CHARS]
    prefix = f"\n\n{label}:\n"
    remaining = MAX_CHARS - len(header_body) - len(prefix)
    if remaining <= 40:
        return header_body[:MAX_CHARS]
    if len(clean_ctx) > remaining:
        clean_ctx = clean_ctx[: max(0, remaining - 3)].rstrip() + "..."
    return f"{header_body}{prefix}{clean_ctx}"[:MAX_CHARS]


def build_synthesis_prompt(
    parsed: ParsedJobDescription,
    received: ReceivedJobDescription | None = None,
    *,
    clean_text: str | None = None,
    requirements: str = "",
    explicit_preferences: Iterable[str] | None = None,
) -> str:
    """Build a bounded rubric synthesis prompt from Stage 2 parsed JD and clean text."""
    structured = _format_parsed_sections(
        parsed,
        requirements=requirements,
        explicit_preferences=explicit_preferences,
    )
    ctx = (
        clean_text
        if clean_text is not None
        else (received.clean_text if received is not None else parsed.source_text)
    )
    return _append_bounded_context(structured, ctx, "Clean Posting Context")


def build_prompt(
    title: str,
    description: str,
    requirements: str = "",
    *,
    parsed: ParsedJobDescription | None = None,
    clean_text: str | None = None,
    received: ReceivedJobDescription | None = None,
    explicit_preferences: Iterable[str] | None = None,
) -> str:
    """Build a bounded synthesis prompt from raw fields or pre-parsed Stage 1/2 outputs."""
    if parsed is not None:
        effective_ctx = (
            clean_text
            if clean_text is not None
            else (received.clean_text if received is not None else description)
        )
        return build_synthesis_prompt(
            parsed,
            received=received,
            clean_text=effective_ctx,
            requirements=requirements,
            explicit_preferences=explicit_preferences,
        )

    resolved_title = title.strip() or (received.raw_title if received else "") or "Role"
    parts = [f"Job Title: {resolved_title}"]
    if received is not None:
        parts.append(f"Seniority: {received.seniority_level}")
        parts.append(f"Domain: {received.detected_domain}")
    prefs = _format_prefs(explicit_preferences)
    if prefs:
        parts.append("\nExplicit Recruiter Preferences (preserve in rubric & notes):")
        parts.extend(f"- {pref}" for pref in prefs)
    if requirements.strip():
        parts.append(f"\nRequirements:\n{requirements.strip()}")

    header = "\n".join(parts)
    body_ctx = (
        clean_text
        if clean_text is not None
        else (received.clean_text if received is not None else description)
    )
    return _append_bounded_context(header, body_ctx, "Job Description")


def retry_prompt(base: str, error: str) -> str:
    """Return a concise retry prompt instructing the model how to fix invalid rubric JSON."""
    concise_error = " ".join(error.strip().split())
    if len(concise_error) > _MAX_ERROR_CHARS:
        concise_error = concise_error[: _MAX_ERROR_CHARS - 3].rstrip() + "..."
    return (
        f"{base}\n\n"
        f"Your previous answer was invalid: {concise_error or 'schema validation failed'}.\n"
        f"Return ONLY valid JSON with {MIN_DIMENSIONS} to {MAX_DIMENSIONS} dimensions, "
        f"balanced positive weights summing to 1.0, at most {MAX_MUST_HAVE} must_have "
        f"(never on soft skills), and 5 observable anchors per dimension."
    )
