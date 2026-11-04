"""Client for the self-hosted model served by Ollama."""

import threading

import httpx

from .config import settings

# One model call at a time: several background tasks must never hit Ollama together.
LLM_LOCK = threading.Lock()


def is_available() -> bool:
    """Return True if the local model server is reachable."""
    try:
        response = httpx.get(f"{settings.llm_base_url}/api/tags", timeout=2.0)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def generate_json(
    prompt: str, system: str | None = None, temperature: float = 0.1, timeout: float = 180.0
) -> str:
    """Ask the local model for a JSON answer and return the raw JSON text."""
    payload = {
        "model": settings.llm_model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": temperature},
    }
    if system:
        payload["system"] = system
    with LLM_LOCK:
        response = httpx.post(
            f"{settings.llm_base_url}/api/generate", json=payload, timeout=timeout
        )
    response.raise_for_status()
    return response.json()["response"]
