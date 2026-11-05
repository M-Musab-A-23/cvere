"""B1, embedding similarity: cosine similarity between Ollama embeddings of the job posting and
of the CV text.

A CV longer than CHUNK_WORDS words is cut into overlapping chunks of words; its embedding is the
mean of the chunk embeddings. The score is the cosine similarity x 100, clipped to 0-100; there
are no rubric levels. Embeddings go through the same on-disk cache as model answers
(data/cache/llm/), and each request counts as a model call.
"""

from __future__ import annotations

import json
import math
import time

import httpx

from backend.app import llm
from backend.app.config import settings

CHUNK_WORDS = 200
OVERLAP_WORDS = 40


def chunks(text: str, size: int | None = None, overlap: int | None = None) -> list[str]:
    """Windows of `size` words (default CHUNK_WORDS), each starting `size - overlap` words after
    the last (default OVERLAP_WORDS). A text of at most `size` words is one chunk; an empty text
    is no chunks."""
    size = CHUNK_WORDS if size is None else size
    overlap = OVERLAP_WORDS if overlap is None else overlap
    if overlap >= size:
        raise ValueError("overlap must be smaller than the chunk size")
    words = text.split()
    if len(words) <= size:
        return [" ".join(words)] if words else []
    step = size - overlap
    out = []
    for start in range(0, len(words), step):
        out.append(" ".join(words[start : start + size]))
        if start + size >= len(words):
            break
    return out


def mean_vector(vectors: list[list[float]]) -> list[float]:
    if not vectors:
        raise ValueError("no vectors to average")
    width = len(vectors[0])
    if any(len(v) != width for v in vectors):
        raise ValueError("vectors have different lengths")
    return [sum(column) / len(vectors) for column in zip(*vectors, strict=True)]


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vectors have different lengths")
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def embed(text: str, model: str, timeout: float = 120.0) -> list[float]:
    """One embedding from Ollama's /api/embeddings, through the shared cache."""
    path = llm._cache_path(llm.cache_key(model, f"embeddings:{text}", 0.0))
    if (entry := llm._read_cache(path)) is not None:
        llm.stats.calls += 1
        llm.stats.cache_hits += 1
        llm.stats.recorded_seconds += float(entry.get("seconds") or 0.0)
        return json.loads(entry["response"])
    started = time.perf_counter()
    response = httpx.post(
        f"{settings.llm_base_url}/api/embeddings",
        json={"model": model, "prompt": text},
        timeout=timeout,
    )
    response.raise_for_status()
    vector = response.json().get("embedding")
    if not vector:
        raise ValueError(f"the model {model} returned no embedding")
    elapsed = time.perf_counter() - started
    llm.stats.calls += 1
    llm.stats.recorded_seconds += elapsed
    llm.stats.real_seconds += elapsed
    llm._write_cache(path, model, json.dumps(vector), elapsed)
    return vector


def document_embedding(text: str, model: str) -> list[float]:
    return mean_vector([embed(chunk, model) for chunk in chunks(text)])


class EmbeddingBaseline:
    name = "b1"
    description = "Embedding cosine similarity, job posting against CV text (mean of chunks)"
    has_levels = False
    uses_model = True

    def __init__(self, job: str, dimensions: list[dict], corpus: list[str], model: str = ""):
        self.model = model or settings.baseline_embed_model
        self.job = job
        self._job_vector: list[float] | None = None

    def evaluate(self, text: str) -> dict:
        if self._job_vector is None:  # embedded lazily, so its call counts toward the first CV
            self._job_vector = document_embedding(self.job, self.model)
        parts = chunks(text)
        similarity = cosine(self._job_vector, document_embedding(text, self.model))
        return {
            "score": round(min(100.0, max(0.0, similarity * 100)), 1),
            "similarity": round(similarity, 4),
            "chunks": len(parts),
            "embed_model": self.model,
        }
