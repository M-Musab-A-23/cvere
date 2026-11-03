"""Rubric generation: model first, deterministic fallback second."""

import logging

from pydantic import ValidationError

from backend.app import llm

from .fallback import fallback_rubric
from .lint import FAIRNESS_PREFIX, lint_posting, lint_rubric
from .prompt import SYSTEM_PROMPT, build_prompt, retry_prompt
from .schema import RubricDraft

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
TEMPERATURE = 0.2
TIMEOUT_SECONDS = 600.0  # a full rubric is long; a small model on CPU needs several minutes


def apply_lint(draft: RubricDraft, posting_warnings: list[str] | None = None) -> RubricDraft:
    """Replace the draft's fairness warnings with a fresh lint; keep every other warning."""
    kept = [w for w in draft.warnings if not w.startswith(FAIRNESS_PREFIX)]
    merged = [*kept, *(posting_warnings or []), *lint_rubric(draft)]
    draft.warnings = list(dict.fromkeys(merged))
    return draft


SOFT_SKILL_TERMS = ("communication", "teamwork", "collaboration", "attitude", "soft_skill")


def strip_soft_skill_must_haves(draft: RubricDraft) -> RubricDraft:
    """Soft skills are never must-have, whatever the model said."""
    for dim in draft.dimensions:
        text = f"{dim.key} {dim.name}".lower().replace(" ", "_")
        if dim.must_have and any(term in text for term in SOFT_SKILL_TERMS):
            dim.must_have = False
            draft.warnings.append(f"must_have removed from soft skill '{dim.key}'")
    return draft


def _from_model(title: str, description: str, requirements: str) -> RubricDraft | None:
    base = build_prompt(title, description, requirements)
    prompt = base
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            raw = llm.generate_json(
                prompt,
                system=SYSTEM_PROMPT,
                temperature=TEMPERATURE,
                timeout=TIMEOUT_SECONDS,
            )
            draft = RubricDraft.model_validate_json(raw)
            draft.source = "llm"
            return draft
        except ValidationError as exc:
            logger.warning("Rubric validation failed (attempt %d): %s", attempt, exc)
            prompt = retry_prompt(base, str(exc))
        except Exception as exc:  # model server down, timeout, bad response
            logger.warning("Rubric model call failed (attempt %d): %s", attempt, exc)
            return None
    return None


def generate_rubric(title: str, description: str, requirements: str = "") -> RubricDraft:
    draft = _from_model(title, description, requirements)
    if draft is None:
        logger.warning("Falling back to the keyword rubric")
        draft = fallback_rubric(title, description, requirements)
    strip_soft_skill_must_haves(draft)
    return apply_lint(draft, lint_posting(title, description, requirements))
