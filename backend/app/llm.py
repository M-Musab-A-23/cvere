"""Client for the self-hosted model served by Ollama."""

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from .config import settings
from .worker import check_deadline

# Model calls happen one at a time because every job that makes one runs on the single model
# worker (backend/app/worker.py, backend/app/queue_service.py); there is no lock here.


@dataclass
class CallStats:
    """Counters for evaluation runs. `recorded_seconds` is the time each answer originally took,
    including answers replayed from the cache; `real_seconds` is the time actually spent waiting."""

    calls: int = 0
    cache_hits: int = 0
    recorded_seconds: float = 0.0
    real_seconds: float = 0.0

    def snapshot(self) -> "CallStats":
        return CallStats(**vars(self))

    def since(self, earlier: "CallStats") -> "CallStats":
        return CallStats(*(getattr(self, k) - getattr(earlier, k) for k in vars(self)))


SERVER_RETRY_PAUSE = 3.0  # seconds before trying a 5xx answer again

stats = CallStats()
_stats_lock = threading.Lock()


def is_available() -> bool:
    """Return True if the local model server is reachable."""
    try:
        response = httpx.get(f"{settings.llm_base_url}/api/tags", timeout=2.0)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def cache_key(model: str, prompt: str, temperature: float, system: str | None = None) -> str:
    """Hash of everything that determines the answer."""
    raw = json.dumps([model, system or "", prompt, temperature], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cache_path(key: str) -> Path | None:
    if not settings.llm_cache:
        return None
    return Path(settings.llm_cache_dir) / f"{key}.json"


def _read_cache(path: Path | None) -> dict | None:
    if path is None or not path.is_file():
        return None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
        return entry if isinstance(entry.get("response"), str) else None
    except (OSError, ValueError):
        return None


def _write_cache(path: Path | None, model: str, response: str, seconds: float) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"model": model, "response": response, "seconds": seconds}),
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError:
        pass  # a cache that cannot be written must never break a run


def _post_with_retry(payload: dict, timeout: float) -> str:
    """POST to the model server. A 5xx answer (the server restarts its model runner now and then,
    for instance when memory is short) is tried again a few times; anything else is raised."""
    attempts = 1 + max(0, settings.llm_server_retries)
    for attempt in range(1, attempts + 1):
        check_deadline()  # stop a job that has used up its running time before it asks again
        response = httpx.post(
            f"{settings.llm_base_url}/api/generate", json=payload, timeout=timeout
        )
        if response.status_code < 500 or attempt == attempts:
            response.raise_for_status()
            return response.json()["response"]
        time.sleep(SERVER_RETRY_PAUSE)
    raise AssertionError("unreachable")


def generate_json(
    prompt: str, system: str | None = None, temperature: float = 0.1, timeout: float = 180.0
) -> str:
    """Ask the local model for a JSON answer and return the raw JSON text.

    With `settings.llm_cache` on, an identical (model, system, prompt, temperature) is answered
    from disk. Only successful answers are cached.
    """
    model = settings.llm_model
    path = _cache_path(cache_key(model, prompt, temperature, system))
    if (entry := _read_cache(path)) is not None:
        with _stats_lock:
            stats.calls += 1
            stats.cache_hits += 1
            stats.recorded_seconds += float(entry.get("seconds") or 0.0)
        return entry["response"]

    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": temperature, "num_predict": settings.llm_max_tokens},
    }
    if system:
        payload["system"] = system
    started = time.perf_counter()
    text = _post_with_retry(payload, timeout)
    elapsed = time.perf_counter() - started
    with _stats_lock:
        stats.calls += 1
        stats.recorded_seconds += elapsed
        stats.real_seconds += elapsed
    _write_cache(path, model, text, elapsed)
    return text
