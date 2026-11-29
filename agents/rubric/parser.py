"""LLM Job Description parser with strict Pydantic validation and retry loop."""

from __future__ import annotations

import json
import logging

from pydantic import ValidationError

from agents import llm

from .grounding import (
    check_faithfulness,
    extract_json_object,
    format_faithfulness_errors,
)
from .jd_schema import FaithfulnessReport, ParsedJobDescription
from .rule_fallback import RuleBasedFallbackParser

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
BEST_EFFORT_FAITHFULNESS_FLOOR = 0.50
MAX_LLM_INPUT_CHARS = 12000

PARSER_SYSTEM_PROMPT = """You are an expert Information Extraction and Occupational Analysis agent.
Your job is to read a raw Job Description and extract candidate-evaluation items strictly in JSON \
format.

CRITICAL INSTRUCTIONS:
1. For every extracted item, you MUST provide:
   - "text": A concise, normalized description of the task or requirement.
   - "raw_quote": An EXACT, VERBATIM substring copied directly from the input text.
   - "source_span": A 2-element integer array [start_char, end_char] denoting the 0-based \
character indices in the input text where source_text[start_char:end_char] == raw_quote.
2. Group qualifications into "minimum_qualifications" (must-have prerequisites) and \
"preferred_qualifications" (nice-to-haves / bonus points).
3. IGNORE AND DO NOT EXTRACT non-evaluative boilerplate, even when present in the raw text:
   - Equal Employment Opportunity (EEO), affirmative action, or accommodation legal statements.
   - Salary ranges, compensation bands, equity/bonus mentions, or state pay transparency notices.
   - Employee perks and benefits (401k, health/dental/vision insurance, unlimited PTO, parental \
leave, wellness stipends).
   - Application logistics ("how to apply", "no third-party recruiters", background check or drug \
screen notices).
   - Generic company marketing / "About Us" paragraphs describing the company rather than the \
candidate's duties.
4. Use JSON null (not "null") when experience years or degree level are not stated.
5. Do not invent details not present in the input text.
6. Keep each array concise (at most 8 core, non-redundant items per section) and copy exact \
single-sentence or bullet "raw_quote" substrings so the JSON stays compact and well-formed.

Return ONLY a valid JSON object matching this schema:
{
  "job_metadata": {
    "title": "string",
    "seniority": "intern|entry|mid|senior|lead|principal|academic|executive",
    "domain": "string",
    "source_span": [start, end]
  },
  "experience_requirement": {
    "min_years": integer_or_null,
    "max_years": integer_or_null,
    "raw_quote": "exact substring",
    "source_span": [start, end]
  },
  "degree_requirement": {
    "level": "PhD|Master's|Bachelor's|Associate's|High School|null",
    "field_of_study": "string or null",
    "is_mandatory": boolean,
    "raw_quote": "exact substring",
    "source_span": [start, end]
  },
  "certifications": [
    {"name": "string", "is_mandatory": boolean, "raw_quote": "exact substring", \
"source_span": [start, end]}
  ],
  "responsibilities": [
    {"id": "resp_01", "text": "duty description", "raw_quote": "exact verbatim substring", \
"source_span": [start, end]}
  ],
  "minimum_qualifications": [
    {"id": "min_01", "category": "technical_skill|experience|degree|certification|other", \
"text": "requirement", "raw_quote": "exact verbatim substring", "source_span": [start, end]}
  ],
  "preferred_qualifications": [
    {"id": "pref_01", "category": "technical_skill|experience|degree|certification|other", \
"text": "preferred skill", "raw_quote": "exact verbatim substring", "source_span": [start, end]}
  ]
}
"""


def format_validation_errors(exc: Exception, max_errors: int = 8) -> str:
    """Format JSON/Pydantic validation errors into concise, actionable model feedback."""
    if isinstance(exc, ValidationError):
        lines = [
            f"- {'.'.join(str(p) for p in e.get('loc', ())) or 'root'}: "
            f"{e.get('msg', 'invalid value')}"
            for e in exc.errors()[:max_errors]
        ]
        remaining = len(exc.errors()) - max_errors
        if remaining > 0:
            lines.append(f"- ... and {remaining} more validation error(s)")
        return "\n".join(lines)
    if isinstance(exc, json.JSONDecodeError):
        return f"- JSON syntax error at line {exc.lineno}, column {exc.colno}: {exc.msg}"
    return f"- {exc}"


def build_retry_prompt(base_prompt: str, error_feedback: str, attempt: int) -> str:
    """Construct feedback prompt asking the model to fix schema or grounding errors."""
    return (
        f"{base_prompt}\n\n"
        f"Your previous answer (attempt {attempt}) was invalid:\n"
        f"{error_feedback}\n\n"
        f"Please fix ONLY the reported errors and return valid JSON strictly matching the schema."
    )


def validate_parsed_jd(
    raw_json: str,
    source_text: str,
    title: str = "",
    enforce_completeness: bool = True,
) -> tuple[ParsedJobDescription, FaithfulnessReport]:
    """Clean raw model JSON, validate with Pydantic v2, and evaluate faithfulness."""
    cleaned = extract_json_object(raw_json)
    if not cleaned:
        raise ValueError("Empty JSON response from model")

    parsed_dict = json.loads(cleaned)
    if not isinstance(parsed_dict, dict):
        raise ValueError(f"Expected JSON object at root, got {type(parsed_dict).__name__}")

    parsed = ParsedJobDescription.model_validate(
        parsed_dict,
        context={
            "source_text": source_text,
            "title_override": title,
            "enforce_completeness": enforce_completeness,
        },
    )
    return parsed, check_faithfulness(parsed, source_text)


class JobDescriptionParsingEngine:
    """Orchestrates LLM parsing with Pydantic schema validation, retries, and fallback."""

    def __init__(self, max_attempts: int = MAX_ATTEMPTS):
        self.max_attempts = max(1, max_attempts)
        self.fallback_parser = RuleBasedFallbackParser()

    def parse(
        self,
        source_text: str,
        title: str = "",
        max_attempts: int | None = None,
    ) -> ParsedJobDescription:
        """Parse raw JD text via LLM with schema/faithfulness retries, falling back on failure."""
        if not source_text.strip():
            return self.fallback_parser.parse(source_text, title=title)

        llm_text = source_text[:MAX_LLM_INPUT_CHARS]
        attempts_limit = max(1, max_attempts or self.max_attempts)
        base_prompt = (
            "Extract structured details and character offsets from this raw job description "
            "(ignoring EEO, salary, benefits/perks, application logistics, and About Us "
            "fluff):\n\n"
            f"```\n{llm_text}\n```\n\n"
            "Ensure all 'raw_quote' values are exact substrings from the text above, "
            "and 'source_span' contains [start_char, end_char] character indices."
        )

        prompt = base_prompt
        attempt_errors: list[str] = []
        best_effort: tuple[ParsedJobDescription, FaithfulnessReport] | None = None

        for attempt in range(1, attempts_limit + 1):
            try:
                raw_json = llm.generate_json(
                    prompt=prompt,
                    system=PARSER_SYSTEM_PROMPT,
                    temperature=0.1,
                    timeout=llm.get_config().timeout if hasattr(llm, "get_config") else 180.0,
                )
            except Exception as exc:
                logger.warning(
                    "LLM JD parsing error on attempt %d (%s); switching to rule-based fallback",
                    attempt,
                    exc,
                )
                return self._fallback_with_meta(
                    source_text, title, attempt, [*attempt_errors, f"Server unavailable: {exc}"]
                )

            try:
                parsed, report = validate_parsed_jd(raw_json, llm_text, title=title)
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                err_text = format_validation_errors(exc)
                logger.warning(
                    "JD schema validation failed (%d/%d): %s", attempt, attempts_limit, err_text
                )
                attempt_errors.append(f"Attempt {attempt} schema failure: {err_text}")
                prompt = build_retry_prompt(base_prompt, err_text, attempt)
                continue

            if best_effort is None or report.faithfulness_score > best_effort[1].faithfulness_score:
                best_effort = (parsed, report)

            if report.is_faithful:
                parsed.extraction_metadata.attempts = attempt
                parsed.extraction_metadata.validation_errors = attempt_errors
                parsed.extraction_metadata.confidence_score = report.faithfulness_score
                return parsed

            faith_err = format_faithfulness_errors(report)
            logger.warning(
                "JD faithfulness check failed (%d/%d): score=%.3f",
                attempt,
                attempts_limit,
                report.faithfulness_score,
            )
            attempt_errors.append(f"Attempt {attempt}: {faith_err}")
            prompt = build_retry_prompt(base_prompt, faith_err, attempt)

        if (
            best_effort is not None
            and best_effort[1].faithfulness_score >= BEST_EFFORT_FAITHFULNESS_FLOOR
        ):
            best_parsed, best_report = best_effort
            best_parsed.extraction_metadata.attempts = attempts_limit
            best_parsed.extraction_metadata.validation_errors = attempt_errors
            best_parsed.extraction_metadata.confidence_score = best_report.faithfulness_score
            return best_parsed

        return self._fallback_with_meta(source_text, title, attempts_limit, attempt_errors)

    def _fallback_with_meta(
        self, source_text: str, title: str, attempts: int, errors: list[str]
    ) -> ParsedJobDescription:
        result = self.fallback_parser.parse(source_text, title=title)
        result.extraction_metadata.attempts = attempts
        result.extraction_metadata.validation_errors = errors
        return result


_PARSING_ENGINE = JobDescriptionParsingEngine()


def parse_job_description(
    source_text: str,
    title: str = "",
    max_attempts: int | None = None,
) -> ParsedJobDescription:
    """Parse raw JD text via LLM (boilerplate ignored by prompt) or rule-based fallback."""
    return _PARSING_ENGINE.parse(source_text, title=title, max_attempts=max_attempts)
