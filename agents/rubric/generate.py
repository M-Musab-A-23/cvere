"""Stage 3B rubric synthesis orchestrator, constraint enforcement, and lint application."""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from agents import llm

from .critic import run_critic_loop
from .fallback import FALLBACK_WARNING, fallback_dimension_from_skeleton, fallback_rubric
from .grounding import extract_json_object
from .jd_schema import ParsedJobDescription
from .lint import (
    FAIRNESS_PREFIX,
    MAX_MUST_HAVE,
    POSTING_PREFIX,
    extract_explicit_preferences,
    lint_posting,
    lint_rubric,
    normalize_explicit_preferences,
)
from .parser import format_validation_errors, parse_job_description
from .prompt import (
    DIMENSION_SYSTEM_PROMPT,
    SKELETON_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    build_dimension_prompt,
    build_skeleton_prompt,
    build_synthesis_prompt,
    retry_dimension_prompt,
    retry_prompt,
    retry_skeleton_prompt,
)
from .receiver import ReceivedJobDescription, receive_job_description
from .schema import (
    MAX_TRACE_ENTRIES,
    Dimension,
    RubricDraft,
    RubricSkeleton,
    TraceEntry,
    repair_anchors,
)
from .sparsity import SparsityAssessment, assess_sparsity, format_sparse_warnings

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
TEMPERATURE = 0.2
TIMEOUT_SECONDS: float | None = None
SOFT_SKILL_TERMS: tuple[str, ...] = (
    "communication",
    "teamwork",
    "collaboration",
    "attitude",
    "soft_skill",
)
_LANGUAGE_EXEMPT_TERMS: frozenset[str] = frozenset(
    {
        "english",
        "spanish",
        "french",
        "german",
        "mandarin",
        "arabic",
        "bilingual",
        "language",
        "fluency",
    }
)
_TECH_COMM_CONTEXT: frozenset[str] = frozenset(
    {
        "data",
        "network",
        "networks",
        "wireless",
        "radio",
        "satellite",
        "serial",
        "ipc",
        "protocol",
        "protocols",
        "microservice",
        "microservices",
        "interservice",
        "telecom",
        "telecommunications",
    }
)
_TECH_SERVICE_COMM_RE = re.compile(
    r"(?:^|_)(?:inter_service|micro_services?|service_to_service|service_mesh|web_services?)(?:_|$)"
)


def _is_soft_skill_dim(key: str, name: str) -> bool:
    tokens = re.findall(r"[a-z0-9]+", f"{key} {name}".lower())
    if not tokens:
        return False
    token_set = set(tokens)
    if token_set & _LANGUAGE_EXEMPT_TERMS:
        return False
    norm = "_".join(tokens)
    matched = [
        term for term in SOFT_SKILL_TERMS if re.search(rf"(?:^|_){re.escape(term)}s?(?:_|$)", norm)
    ]
    if not matched:
        return False
    if matched == ["communication"] and (
        (token_set & _TECH_COMM_CONTEXT) or _TECH_SERVICE_COMM_RE.search(norm)
    ):
        return False
    return True


def strip_soft_skill_must_haves(draft: RubricDraft) -> RubricDraft:
    """Clear must_have on generic soft-skill dimensions and record audit warnings."""
    updated_dims = []
    warnings = list(draft.warnings)
    for dim in draft.dimensions:
        is_soft = _is_soft_skill_dim(dim.key, dim.name)
        if dim.must_have and is_soft:
            updated_dims.append(dim.model_copy(update={"must_have": False}))
            warnings.append(f"must_have removed from soft skill '{dim.key}'")
        else:
            updated_dims.append(dim.model_copy())
    return draft.model_copy(
        update={"dimensions": updated_dims, "warnings": list(dict.fromkeys(warnings))}
    )


def enforce_must_have_cap(
    draft: RubricDraft,
    max_must_have: int = MAX_MUST_HAVE,
) -> RubricDraft:
    """Keep at most max_must_have must_have dimensions, demoting lowest-weighted excess."""
    mh_indices = [idx for idx, dim in enumerate(draft.dimensions) if dim.must_have]
    if len(mh_indices) <= max_must_have:
        return draft.model_copy(deep=True)

    keep_indices = set(
        sorted(mh_indices, key=lambda i: (-draft.dimensions[i].weight, i))[:max_must_have]
    )
    updated_dims = [
        dim.model_copy(update={"must_have": (idx in keep_indices) if dim.must_have else False})
        for idx, dim in enumerate(draft.dimensions)
    ]
    return draft.model_copy(update={"dimensions": updated_dims})


def apply_lint(
    draft: RubricDraft,
    posting_warnings: list[str] | None = None,
    *,
    title: str = "",
    description: str = "",
    requirements: str = "",
    explicit_preferences: Iterable[str] | None = None,
) -> RubricDraft:
    """Refresh fairness lint warnings while preserving fallback and posting notices."""
    kept: list[str] = []
    for warning in draft.warnings:
        if warning.startswith(FAIRNESS_PREFIX):
            continue
        if posting_warnings is not None and warning.startswith(POSTING_PREFIX):
            continue
        kept.append(warning)

    if posting_warnings is not None:
        kept.extend(posting_warnings)

    fairness_warnings = lint_rubric(
        draft,
        title=title,
        description=description,
        requirements=requirements,
        explicit_preferences=explicit_preferences,
    )
    merged = list(dict.fromkeys([*kept, *fairness_warnings]))
    if draft.source == "fallback" and FALLBACK_WARNING not in merged:
        merged.insert(0, FALLBACK_WARNING)
    return draft.model_copy(update={"warnings": merged})


def _propagate_explicit_notes(
    draft: RubricDraft,
    *,
    title: str,
    description: str,
    requirements: str,
    explicit_preferences: Iterable[str] | None,
) -> RubricDraft:
    jd_allowed = normalize_explicit_preferences(
        explicit_preferences
    ) | extract_explicit_preferences(
        title=title,
        description=description,
        requirements=requirements,
    )
    if not jd_allowed:
        return draft

    notes = list(draft.notes)
    notes_allowed = extract_explicit_preferences(notes=notes)
    for term in sorted(jd_allowed - notes_allowed):
        note = (
            "Language requirement: native speaker"
            if term == "native speaker"
            else f"Recruiter preference: {term}"
        )
        if note not in notes:
            notes.append(note)
    return draft.model_copy(update={"notes": notes})


def _validate_llm_response(raw: str) -> RubricDraft:
    cleaned = extract_json_object(raw)
    if not cleaned:
        raise ValueError("Empty JSON response from model")
    payload = json.loads(cleaned)
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object at root, got {type(payload).__name__}")
    draft = RubricDraft.model_validate(payload)
    return draft.model_copy(update={"source": "llm"})


def _validate_skeleton_response(raw: str) -> RubricSkeleton:
    cleaned = extract_json_object(raw)
    if not cleaned:
        raise ValueError("Empty JSON response from model")
    payload = json.loads(cleaned)
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object at root, got {type(payload).__name__}")
    return RubricSkeleton.model_validate(payload)


def _validate_dimension_response(raw: str) -> tuple[Dimension, bool]:
    cleaned = extract_json_object(raw)
    if not cleaned:
        raise ValueError("Empty JSON response from model")
    payload = json.loads(cleaned)
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object at root, got {type(payload).__name__}")
    copied = dict(payload)
    repaired = repair_anchors(copied)
    return Dimension.model_validate(copied), repaired


def _has_budget(start_time: float, budget_s: float, now_fn: Callable[[], float]) -> bool:
    if budget_s <= 0:
        return False
    return (now_fn() - start_time) < budget_s


def _from_model(
    base_prompt: str,
    *,
    now_fn: Callable[[], float] | None = None,
    trace: list[TraceEntry] | None = None,
) -> RubricDraft | None:
    clock = now_fn or time.monotonic
    t0 = clock()
    prompt = base_prompt
    llm_calls = 0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            llm_calls += 1
            raw = llm.generate_json(
                prompt=prompt,
                system=SYSTEM_PROMPT,
                temperature=TEMPERATURE,
                timeout=TIMEOUT_SECONDS,
            )
        except Exception as exc:
            logger.warning(
                "LLM rubric synthesis transport error on attempt %d (%s); switching to fallback",
                attempt,
                exc,
            )
            if trace is not None:
                trace.append(
                    TraceEntry(
                        stage="synthesis",
                        iteration=attempt,
                        action="single_shot",
                        outcome="transport_error",
                        duration_ms=max(0, int((clock() - t0) * 1000)),
                        llm_calls=llm_calls,
                    )
                )
            return None

        try:
            out = _validate_llm_response(raw)
            if trace is not None:
                trace.append(
                    TraceEntry(
                        stage="synthesis",
                        iteration=attempt,
                        action="single_shot",
                        outcome="llm",
                        duration_ms=max(0, int((clock() - t0) * 1000)),
                        llm_calls=llm_calls,
                    )
                )
            return out
        except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as exc:
            err_msg = format_validation_errors(exc)
            logger.warning(
                "Rubric JSON validation failed (%d/%d): %s",
                attempt,
                MAX_ATTEMPTS,
                err_msg,
            )
            prompt = retry_prompt(base_prompt, err_msg)

    if trace is not None:
        trace.append(
            TraceEntry(
                stage="synthesis",
                iteration=MAX_ATTEMPTS,
                action="single_shot",
                outcome="validation_failed",
                duration_ms=max(0, int((clock() - t0) * 1000)),
                llm_calls=llm_calls,
            )
        )
    return None


def _from_model_per_dimension(
    *,
    title: str,
    description: str,
    requirements: str,
    parsed: ParsedJobDescription,
    received: ReceivedJobDescription,
    explicit_preferences: list[str] | None,
    start_time: float,
    budget_s: float,
    now_fn: Callable[[], float],
    trace: list[TraceEntry] | None = None,
) -> RubricDraft | None:
    skeleton_base = build_skeleton_prompt(
        title,
        description,
        requirements,
        parsed=parsed,
        clean_text=received.clean_text,
        received=received,
        explicit_preferences=explicit_preferences,
    )
    skel_prompt = skeleton_base
    skeleton: RubricSkeleton | None = None
    skel_t0 = time.perf_counter()
    skel_calls = 0
    skel_attempts = 0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if not _has_budget(start_time, budget_s, now_fn):
            logger.warning(
                "Rubric generation time budget (%.1fs) exhausted before skeleton attempt %d",
                budget_s,
                attempt,
            )
            break
        skel_attempts = attempt
        try:
            skel_calls += 1
            raw = llm.generate_json(
                prompt=skel_prompt,
                system=SKELETON_SYSTEM_PROMPT,
                temperature=TEMPERATURE,
                timeout=TIMEOUT_SECONDS,
            )
        except Exception as exc:
            logger.warning(
                "LLM skeleton transport error on attempt %d (%s); switching to fallback",
                attempt,
                exc,
            )
            break

        try:
            skeleton = _validate_skeleton_response(raw)
            break
        except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as exc:
            err_msg = format_validation_errors(exc)
            logger.warning(
                "Rubric skeleton validation failed (%d/%d): %s",
                attempt,
                MAX_ATTEMPTS,
                err_msg,
            )
            skel_prompt = retry_skeleton_prompt(skeleton_base, err_msg)

    if trace is not None:
        trace.append(
            TraceEntry(
                stage="synthesis",
                iteration=skel_attempts,
                action="per_dimension_skeleton",
                outcome="ok" if skeleton is not None else "fallback",
                duration_ms=max(0, int((time.perf_counter() - skel_t0) * 1000)),
                llm_calls=skel_calls,
            )
        )
    if skeleton is None:
        return None

    allowed_terms = normalize_explicit_preferences(
        explicit_preferences
    ) | extract_explicit_preferences(
        title=title,
        description=description,
        requirements=requirements,
    )

    dims: list[Dimension] = []
    warnings: list[str] = []
    llm_success_count = 0
    dim_author_t0 = time.perf_counter()
    dim_calls = 0

    for skel_dim in skeleton.dimensions:
        dim_base = build_dimension_prompt(
            skel_dim,
            title=title,
            description=description,
            requirements=requirements,
            parsed=parsed,
            clean_text=received.clean_text,
            received=received,
            explicit_preferences=explicit_preferences,
        )
        dim_prompt = dim_base
        dim_obj: Dimension | None = None
        repaired = False

        for attempt in range(1, MAX_ATTEMPTS + 1):
            if not _has_budget(start_time, budget_s, now_fn):
                logger.warning(
                    "Rubric generation time budget (%.1fs) exhausted before dimension '%s' "
                    "(attempt %d); using partial fallback",
                    budget_s,
                    skel_dim.key,
                    attempt,
                )
                break
            try:
                dim_calls += 1
                raw = llm.generate_json(
                    prompt=dim_prompt,
                    system=DIMENSION_SYSTEM_PROMPT,
                    temperature=TEMPERATURE,
                    timeout=TIMEOUT_SECONDS,
                )
            except Exception as exc:
                logger.warning(
                    "LLM dimension '%s' transport error on attempt %d (%s); using fallback",
                    skel_dim.key,
                    attempt,
                    exc,
                )
                break

            try:
                dim_obj, repaired = _validate_dimension_response(raw)
                break
            except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as exc:
                err_msg = format_validation_errors(exc)
                logger.warning(
                    "Dimension '%s' validation failed (%d/%d): %s",
                    skel_dim.key,
                    attempt,
                    MAX_ATTEMPTS,
                    err_msg,
                )
                dim_prompt = retry_dimension_prompt(dim_base, err_msg)

        if dim_obj is not None:
            llm_success_count += 1
            dims.append(dim_obj)
            if repaired:
                warnings.append(f"Dimension '{dim_obj.key}': missing anchor levels filled")
        else:
            fb_dim = fallback_dimension_from_skeleton(
                skel_dim,
                title=title,
                description=description,
                requirements=requirements,
                parsed=parsed,
                received=received,
                allowed_terms=allowed_terms,
            )
            dims.append(fb_dim)
            warnings.append(f"Dimension '{fb_dim.key}': generated by fallback")

    source: Literal["llm", "fallback"] = "llm" if llm_success_count > 0 else "fallback"
    if trace is not None:
        outcome = (
            "all_llm"
            if llm_success_count == len(skeleton.dimensions)
            else ("partial_fallback" if llm_success_count > 0 else "all_fallback")
        )
        trace.append(
            TraceEntry(
                stage="synthesis",
                iteration=len(skeleton.dimensions),
                action="per_dimension_author",
                outcome=outcome,
                duration_ms=max(0, int((time.perf_counter() - dim_author_t0) * 1000)),
                llm_calls=dim_calls,
            )
        )
    try:
        return RubricDraft(
            dimensions=dims,
            notes=list(skeleton.notes),
            warnings=warnings,
            source=source,
        )
    except (ValidationError, ValueError, TypeError) as exc:
        logger.warning("Assembled per-dimension rubric invalid (%s); switching to fallback", exc)
        return None


def generate_rubric(
    title: str,
    description: str = "",
    requirements: str = "",
    *,
    source: str | bytes | bytearray | Path | None = None,
    filename: str | None = None,
    explicit_preferences: Iterable[str] | None = None,
    mode: Literal["single", "per_dimension"] | None = None,
    time_budget_s: float | None = None,
    clock: Callable[[], float] | None = None,
    critic_enabled: bool | None = None,
    critic_max_iters: int | None = None,
    sparse_gate_enabled: bool | None = None,
) -> RubricDraft:
    """Run Stage 1 -> 2 -> (Sparse Gate) -> 3B -> (Critic) -> 3A to produce RubricDraft."""
    now_fn = clock or time.monotonic
    start_time = now_fn()
    cfg = llm.get_config() if hasattr(llm, "get_config") else None
    raw_mode = (
        mode if mode is not None else (getattr(cfg, "rubric_mode", "single") if cfg else "single")
    )
    resolved_mode: Literal["single", "per_dimension"] = (
        "per_dimension" if raw_mode == "per_dimension" else "single"
    )
    resolved_budget_s = (
        time_budget_s
        if time_budget_s is not None
        else float(getattr(cfg, "rubric_gen_time_budget_s", 300.0) if cfg else 300.0)
    )
    resolved_critic_enabled = (
        critic_enabled
        if critic_enabled is not None
        else bool(getattr(cfg, "rubric_critic_enabled", False) if cfg else False)
    )
    resolved_critic_max_iters = (
        max(0, int(critic_max_iters))
        if critic_max_iters is not None
        else max(0, int(getattr(cfg, "rubric_critic_max_iters", 2) if cfg else 2))
    )
    resolved_sparse_gate_enabled = (
        sparse_gate_enabled
        if sparse_gate_enabled is not None
        else bool(getattr(cfg, "rubric_sparse_gate_enabled", False) if cfg else False)
    )

    prefs: list[str] | None = (
        [explicit_preferences]
        if isinstance(explicit_preferences, str)
        else list(explicit_preferences)
        if explicit_preferences is not None
        else None
    )
    trace: list[TraceEntry] = []

    raw_input = description if source is None else source
    recv_t0 = time.perf_counter()
    received = receive_job_description(
        raw_input,
        title=title,
        requirements=requirements,
        filename=filename,
    )
    trace.append(
        TraceEntry(
            stage="receive",
            action="ingest_and_strip",
            outcome="ok",
            duration_ms=max(0, int((time.perf_counter() - recv_t0) * 1000)),
            llm_calls=0,
        )
    )
    resolved_title = title.strip() or received.raw_title or "Role"
    parse_t0 = time.perf_counter()
    parsed = parse_job_description(received.raw_text, title=resolved_title)
    parse_meta = parsed.extraction_metadata
    parse_calls = (
        0 if (parse_meta.is_fallback and not parse_meta.validation_errors) else parse_meta.attempts
    )
    trace.append(
        TraceEntry(
            stage="parse",
            action="parse_jd",
            outcome="fallback" if parse_meta.is_fallback else "llm",
            duration_ms=max(0, int((time.perf_counter() - parse_t0) * 1000)),
            llm_calls=parse_calls,
        )
    )

    sparsity: SparsityAssessment | None = None
    if resolved_sparse_gate_enabled:
        sparse_t0 = time.perf_counter()
        sparsity = assess_sparsity(parsed, received)
        trace.append(
            TraceEntry(
                stage="sparse_gate",
                action="assess_sparsity",
                outcome="sparse" if sparsity.is_sparse else "not_sparse",
                issue_codes=list(sparsity.reasons),
                duration_ms=max(0, int((time.perf_counter() - sparse_t0) * 1000)),
                llm_calls=0,
            )
        )

    if resolved_mode == "per_dimension":
        draft = _from_model_per_dimension(
            title=resolved_title,
            description=received.clean_text,
            requirements=requirements,
            parsed=parsed,
            received=received,
            explicit_preferences=prefs,
            start_time=start_time,
            budget_s=resolved_budget_s,
            now_fn=now_fn,
            trace=trace,
        )
    else:
        base_prompt = build_synthesis_prompt(
            parsed,
            received=received,
            clean_text=received.clean_text,
            requirements=requirements,
            explicit_preferences=prefs,
        )
        draft = _from_model(base_prompt, now_fn=now_fn, trace=trace)

    if draft is None:
        fb_t0 = time.perf_counter()
        draft = fallback_rubric(
            resolved_title,
            received.clean_text,
            requirements,
            parsed=parsed,
            received=received,
        )
        trace.append(
            TraceEntry(
                stage="synthesis",
                action="fallback_rubric",
                outcome="fallback",
                duration_ms=max(0, int((time.perf_counter() - fb_t0) * 1000)),
                llm_calls=0,
            )
        )

    guard_t0 = time.perf_counter()
    draft = _propagate_explicit_notes(
        draft,
        title=resolved_title,
        description=received.clean_text,
        requirements=requirements,
        explicit_preferences=prefs,
    )
    draft = strip_soft_skill_must_haves(draft)
    draft = enforce_must_have_cap(draft)
    trace.append(
        TraceEntry(
            stage="guardrails",
            action="enforce_guardrails",
            outcome="ok",
            duration_ms=max(0, int((time.perf_counter() - guard_t0) * 1000)),
            llm_calls=0,
        )
    )

    if resolved_critic_enabled:
        draft = run_critic_loop(
            draft,
            clean_text=received.clean_text,
            title=resolved_title,
            requirements=requirements,
            explicit_preferences=prefs,
            max_iters=resolved_critic_max_iters,
            start_time=start_time,
            budget_s=resolved_budget_s,
            now_fn=now_fn,
            temperature=TEMPERATURE,
            timeout=TIMEOUT_SECONDS,
            guardrails_fn=lambda d: enforce_must_have_cap(strip_soft_skill_must_haves(d)),
            trace=trace,
        )
        guard2_t0 = time.perf_counter()
        draft = _propagate_explicit_notes(
            draft,
            title=resolved_title,
            description=received.clean_text,
            requirements=requirements,
            explicit_preferences=prefs,
        )
        draft = strip_soft_skill_must_haves(draft)
        draft = enforce_must_have_cap(draft)
        trace.append(
            TraceEntry(
                stage="guardrails",
                action="enforce_guardrails",
                outcome="ok",
                duration_ms=max(0, int((time.perf_counter() - guard2_t0) * 1000)),
                llm_calls=0,
            )
        )

    if sparsity is not None and sparsity.is_sparse:
        sparse_warnings = format_sparse_warnings(sparsity)
        merged_warnings = list(dict.fromkeys([*draft.warnings, *sparse_warnings]))
        draft = draft.model_copy(
            update={
                "is_sparse_posting": True,
                "clarification_requests": list(sparsity.clarification_requests),
                "warnings": merged_warnings,
            }
        )

    lint_t0 = time.perf_counter()
    posting_warnings = lint_posting(
        resolved_title,
        received.clean_text,
        requirements,
        explicit_preferences=prefs,
    )
    final_draft = apply_lint(
        draft,
        posting_warnings=posting_warnings,
        title=resolved_title,
        description=received.clean_text,
        requirements=requirements,
        explicit_preferences=prefs,
    )
    trace.append(
        TraceEntry(
            stage="lint",
            action="apply_lint",
            outcome="warnings" if final_draft.warnings else "clean",
            duration_ms=max(0, int((time.perf_counter() - lint_t0) * 1000)),
            llm_calls=0,
        )
    )
    return final_draft.model_copy(update={"trace": trace[:MAX_TRACE_ENTRIES]})
