"""Scoped Ollama client for standalone `agents/` modules.

Reads configuration from `agents/.env` via `dotenv_values` without mutating
`os.environ` or `backend.app.config.settings`, falling back to environment
variables and conservative defaults when keys are absent.
"""

from __future__ import annotations

import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx
from dotenv import dotenv_values

AGENTS_ENV_PATH = Path(__file__).resolve().parent / ".env"

RubricMode = Literal["single", "per_dimension"]
VALID_RUBRIC_MODES: frozenset[str] = frozenset({"single", "per_dimension"})

DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5:3b"
DEFAULT_MAX_TOKENS = 1500
DEFAULT_SERVER_RETRIES = 2
DEFAULT_TIMEOUT = 180.0
DEFAULT_THINK: bool | None = None
DEFAULT_RUBRIC_MODE: RubricMode = "single"
DEFAULT_RUBRIC_CRITIC_ENABLED: bool = False
DEFAULT_RUBRIC_CRITIC_MAX_ITERS: int = 2
DEFAULT_RUBRIC_GEN_TIME_BUDGET_S: float = 300.0
DEFAULT_RUBRIC_SPARSE_GATE_ENABLED: bool = False
DEFAULT_RUBRIC_TAXONOMY_ENABLED: bool = False
SERVER_RETRY_PAUSE = 3.0

_UNSET = object()


@dataclass(frozen=True)
class AgentLLMConfig:
    """Resolved Ollama and rubric-generator settings for `agents/`."""

    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    max_tokens: int = DEFAULT_MAX_TOKENS
    server_retries: int = DEFAULT_SERVER_RETRIES
    timeout: float = DEFAULT_TIMEOUT
    think: bool | None = DEFAULT_THINK
    rubric_mode: RubricMode = DEFAULT_RUBRIC_MODE
    rubric_critic_enabled: bool = DEFAULT_RUBRIC_CRITIC_ENABLED
    rubric_critic_max_iters: int = DEFAULT_RUBRIC_CRITIC_MAX_ITERS
    rubric_gen_time_budget_s: float = DEFAULT_RUBRIC_GEN_TIME_BUDGET_S
    rubric_sparse_gate_enabled: bool = DEFAULT_RUBRIC_SPARSE_GATE_ENABLED
    rubric_taxonomy_enabled: bool = DEFAULT_RUBRIC_TAXONOMY_ENABLED


def _parse_optional_bool(raw: str | None, *, key: str = "LLM_THINK") -> bool | None:
    if raw is None:
        return None
    val = raw.strip().lower()
    if not val:
        return None
    if val in {"true", "1", "yes", "on"}:
        return True
    if val in {"false", "0", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean value for {key}: {raw!r}")


def _parse_bool(raw: str | None, default: bool, *, key: str) -> bool:
    parsed = _parse_optional_bool(raw, key=key)
    return default if parsed is None else parsed


def _parse_rubric_mode(raw: str | None) -> RubricMode:
    if raw is None or not raw.strip():
        return DEFAULT_RUBRIC_MODE
    val = raw.strip().lower()
    if val == "single":
        return "single"
    if val == "per_dimension":
        return "per_dimension"
    raise ValueError(f"Invalid RUBRIC_MODE {raw!r}; expected 'single' or 'per_dimension'")


def _parse_int(raw: str | None, default: int) -> int:
    if raw is None or not raw.strip():
        return default
    return int(raw.strip())


def _parse_positive_int(raw: str | None, default: int, *, key: str) -> int:
    val = _parse_int(raw, default)
    if val < 1:
        raise ValueError(f"{key} must be >= 1, got {val}")
    return val


def _parse_float(raw: str | None, default: float) -> float:
    if raw is None or not raw.strip():
        return default
    return float(raw.strip())


def _parse_positive_float(raw: str | None, default: float, *, key: str) -> float:
    val = _parse_float(raw, default)
    if not math.isfinite(val) or val <= 0.0:
        raise ValueError(f"{key} must be a positive finite number, got {val}")
    return val


def load_config(env_path: Path | None = None) -> AgentLLMConfig:
    """Load `agents/` LLM settings from `env_path` (default `agents/.env`),
    falling back to `os.environ` and module defaults without mutating either.
    """
    path = AGENTS_ENV_PATH if env_path is None else env_path
    file_vals: dict[str, str | None] = dotenv_values(path) if path.is_file() else {}

    def _get(key: str) -> str | None:
        val = file_vals.get(key)
        if val is not None and val != "":
            return val
        env_val = os.environ.get(key)
        if env_val is not None and env_val != "":
            return env_val
        return None

    base_url = (_get("LLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    model = _get("LLM_MODEL") or DEFAULT_MODEL
    max_tokens = _parse_int(_get("LLM_MAX_TOKENS"), DEFAULT_MAX_TOKENS)
    server_retries = _parse_int(_get("LLM_SERVER_RETRIES"), DEFAULT_SERVER_RETRIES)
    timeout = _parse_float(_get("LLM_TIMEOUT"), DEFAULT_TIMEOUT)
    think = _parse_optional_bool(_get("LLM_THINK"), key="LLM_THINK")
    rubric_mode = _parse_rubric_mode(_get("RUBRIC_MODE"))
    rubric_critic_enabled = _parse_bool(
        _get("RUBRIC_CRITIC_ENABLED"),
        DEFAULT_RUBRIC_CRITIC_ENABLED,
        key="RUBRIC_CRITIC_ENABLED",
    )
    rubric_critic_max_iters = _parse_positive_int(
        _get("RUBRIC_CRITIC_MAX_ITERS"),
        DEFAULT_RUBRIC_CRITIC_MAX_ITERS,
        key="RUBRIC_CRITIC_MAX_ITERS",
    )
    rubric_gen_time_budget_s = _parse_positive_float(
        _get("RUBRIC_GEN_TIME_BUDGET_S"),
        DEFAULT_RUBRIC_GEN_TIME_BUDGET_S,
        key="RUBRIC_GEN_TIME_BUDGET_S",
    )
    rubric_sparse_gate_enabled = _parse_bool(
        _get("RUBRIC_SPARSE_GATE_ENABLED"),
        DEFAULT_RUBRIC_SPARSE_GATE_ENABLED,
        key="RUBRIC_SPARSE_GATE_ENABLED",
    )
    rubric_taxonomy_enabled = _parse_bool(
        _get("RUBRIC_TAXONOMY_ENABLED"),
        DEFAULT_RUBRIC_TAXONOMY_ENABLED,
        key="RUBRIC_TAXONOMY_ENABLED",
    )

    return AgentLLMConfig(
        base_url=base_url,
        model=model,
        max_tokens=max_tokens,
        server_retries=server_retries,
        timeout=timeout,
        think=think,
        rubric_mode=rubric_mode,
        rubric_critic_enabled=rubric_critic_enabled,
        rubric_critic_max_iters=rubric_critic_max_iters,
        rubric_gen_time_budget_s=rubric_gen_time_budget_s,
        rubric_sparse_gate_enabled=rubric_sparse_gate_enabled,
        rubric_taxonomy_enabled=rubric_taxonomy_enabled,
    )


def get_config() -> AgentLLMConfig:
    """Return the current `agents/` LLM configuration from `agents/.env`."""
    return load_config()


def is_available(base_url: str | None = None, timeout: float = 2.0) -> bool:
    """Return True if the configured Ollama server is reachable."""
    target_url = (base_url or get_config().base_url).rstrip("/")
    try:
        response = httpx.get(f"{target_url}/api/tags", timeout=timeout)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def _post_with_retry(
    base_url: str,
    payload: dict[str, Any],
    timeout: float,
    server_retries: int,
) -> str:
    """POST `/api/generate` with bounded retries on HTTP 5xx responses."""
    attempts = 1 + max(0, server_retries)
    for attempt in range(1, attempts + 1):
        response = httpx.post(
            f"{base_url}/api/generate",
            json=payload,
            timeout=timeout,
        )
        if response.status_code < 500 or attempt == attempts:
            response.raise_for_status()
            return response.json()["response"]
        time.sleep(SERVER_RETRY_PAUSE)
    raise AssertionError("unreachable")


def _generate_json_impl(
    prompt: str,
    system: str | None = None,
    temperature: float = 0.1,
    timeout: float | None = None,
    *,
    base_url: str | None = None,
    model: str | None = None,
    think: Any = _UNSET,
    max_tokens: int | None = None,
    server_retries: int | None = None,
) -> str:
    """Internal implementation for Ollama `/api/generate` JSON calls."""
    cfg = get_config()
    resolved_url = (base_url or cfg.base_url).rstrip("/")
    resolved_model = model or cfg.model
    resolved_timeout = cfg.timeout if timeout is None else timeout
    resolved_max_tokens = cfg.max_tokens if max_tokens is None else max_tokens
    resolved_retries = cfg.server_retries if server_retries is None else server_retries
    resolved_think = cfg.think if think is _UNSET else think

    payload: dict[str, Any] = {
        "model": resolved_model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": temperature,
            "num_predict": resolved_max_tokens,
        },
    }
    if system:
        payload["system"] = system
    if resolved_think is not None:
        payload["think"] = resolved_think

    return _post_with_retry(
        base_url=resolved_url,
        payload=payload,
        timeout=resolved_timeout,
        server_retries=resolved_retries,
    )


def generate_json(
    prompt: str,
    system: str | None = None,
    temperature: float = 0.1,
    timeout: float | None = None,
    *,
    base_url: str | None = None,
    model: str | None = None,
    think: Any = _UNSET,
    max_tokens: int | None = None,
    server_retries: int | None = None,
) -> str:
    """Request a JSON response from the configured Ollama `/api/generate` endpoint."""
    return _generate_json_impl(
        prompt=prompt,
        system=system,
        temperature=temperature,
        timeout=timeout,
        base_url=base_url,
        model=model,
        think=think,
        max_tokens=max_tokens,
        server_retries=server_retries,
    )


def make_ollama_callable(
    base_url: str | None = None,
    model: str | None = None,
    think: Any = _UNSET,
    max_tokens: int | None = None,
    timeout: float | None = None,
    server_retries: int | None = None,
) -> Callable[..., str]:
    """Build a `generate_json`-compatible callable with optional fixed overrides."""
    default_timeout = timeout

    def _call(
        prompt: str,
        system: str | None = None,
        temperature: float = 0.1,
        timeout: float | None = default_timeout,
    ) -> str:
        return _generate_json_impl(
            prompt=prompt,
            system=system,
            temperature=temperature,
            timeout=timeout,
            base_url=base_url,
            model=model,
            think=think,
            max_tokens=max_tokens,
            server_retries=server_retries,
        )

    return _call
