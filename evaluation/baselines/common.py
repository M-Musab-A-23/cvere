"""Shared pieces of the baselines: the job posting, CV text, model answers as checked JSON, and
scoring with the M4 metric functions (imported, never copied)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from agents.parsing.extract import extract_text
from backend.app import llm
from evaluation.m4 import metrics as m
from evaluation.m4.run_eval import FIXTURE_RUBRIC, MODEST_SLUG
from evaluation.m6.run_shortlist_eval import precision_recall_at_k

HERE = Path(__file__).parent
JOB_POSTING = HERE / "job_posting.txt"
TEMPERATURE = 0.1
ATTEMPTS = 2
KS = (3, 5)
RELEVANT_TOP = 5  # "intended top" is intended rank 5 or better, as in M6


class InvalidAnswer(ValueError):
    """The model's answer is not the JSON that was asked for."""


def job_posting(path: Path | None = None) -> str:
    return (path or JOB_POSTING).read_text(encoding="utf-8").strip()


def cv_text(pdf: Path) -> str:
    """The CV's text as the parser sees it (pdfplumber), so every system reads the same thing."""
    return extract_text(str(pdf))


def rubric_path(data: Path) -> Path:
    copy = data / "rubric_backend.json"
    return copy if copy.is_file() else FIXTURE_RUBRIC


# ---------- model answers ----------
def ask_json(
    prompt: str,
    system: str,
    validate: Callable[[dict], dict],
    attempts: int = ATTEMPTS,
    temperature: float = TEMPERATURE,
) -> tuple[dict, list[dict]]:
    """Ask for JSON and check it; on a bad answer ask once more, saying what was wrong. The
    second prompt differs from the first, so a cached bad answer is never replayed.

    Returns (checked answer, log of attempts). Raises InvalidAnswer after the last attempt."""
    log: list[dict] = []
    current = prompt
    for attempt in range(1, attempts + 1):
        raw = None
        try:
            raw = llm.generate_json(current, system=system, temperature=temperature)
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise InvalidAnswer("the answer is not a JSON object")
            checked = validate(data)
            log.append({"attempt": attempt, "ok": True})
            return checked, log
        except (ValueError, KeyError, TypeError) as exc:  # JSONDecodeError is a ValueError
            problem = f"{type(exc).__name__}: {exc}"
            log.append({"attempt": attempt, "ok": False, "problem": problem, "raw": raw})
            current = (
                f"{prompt}\n\nYour previous answer could not be used ({exc}). "
                "Answer again with JSON only, in exactly the format asked for."
            )
    raise InvalidAnswer(log[-1]["problem"])


def check_level(value, key: str) -> int | None:
    """A level 1-5 or null. Whole numbers given as 3.0 or "3" are accepted."""
    if value is None or (isinstance(value, str) and value.strip().lower() in ("", "null", "none")):
        return None
    if isinstance(value, bool):
        raise InvalidAnswer(f"level for {key} is not a number")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise InvalidAnswer(f"level for {key} is not a number: {value!r}") from None
    if number != int(number) or not 1 <= number <= 5:
        raise InvalidAnswer(f"level for {key} must be a whole number 1-5 or null: {value!r}")
    return int(number)


def check_score(value) -> float:
    """An overall score 0-100."""
    if isinstance(value, bool) or value is None:
        raise InvalidAnswer("overall score is missing")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise InvalidAnswer(f"overall score is not a number: {value!r}") from None
    if not 0 <= number <= 100:
        raise InvalidAnswer(f"overall score must be 0-100: {value!r}")
    return round(number, 1)


def check_levels_and_score(data: dict, keys: list[str]) -> dict:
    """{"levels": {key: 1-5 | null, ...}, "overall": 0-100} with every key present."""
    levels = data.get("levels")
    if not isinstance(levels, dict):
        raise InvalidAnswer('"levels" must be an object with one entry per dimension')
    missing = [k for k in keys if k not in levels]
    if missing:
        raise InvalidAnswer(f"levels missing for: {', '.join(missing)}")
    return {
        "levels": {k: check_level(levels[k], k) for k in keys},
        "overall": check_score(data.get("overall")),
    }


def rubric_text(dimensions: list[dict]) -> str:
    """The rubric's dimensions with their anchors, as plain text for a prompt."""
    parts = []
    for d in dimensions:
        anchors = "\n".join(f"    {a['level']}: {a['description']}" for a in d["anchors"])
        must = " (must have)" if d.get("must_have") else ""
        parts.append(
            f"- {d['key']}: {d['name']}{must}, weight {d['weight']}. {d['description']}\n"
            f"  Levels:\n{anchors}"
        )
    return "\n".join(parts)


def levels_fit(levels: dict[str, int | None], dimensions: list[dict]) -> float:
    """sum(weight x level) / 5 x 100 with null as 0: the rubric's weighting of the levels."""
    total = sum(d["weight"] for d in dimensions)
    points = sum(d["weight"] * (levels.get(d["key"]) or 0) for d in dimensions)
    return round(points / total / 5 * 100, 1) if total else 0.0


# ---------- scoring ----------
def ranking(scores: dict[str, float | None]) -> list[str]:
    """Slugs best first; a CV without a score goes last; ties in slug order."""
    return sorted(scores, key=lambda s: (scores[s] is None, -(scores[s] or 0.0), s))


def ranking_metrics(scores: dict[str, float | None], labels: dict) -> dict:
    """Pairwise ordering accuracy, Kendall tau and precision@k of one score per CV."""
    slugs = sorted(labels)
    intended = [-labels[s]["intended_rank"] for s in slugs]  # higher = better
    values = [scores.get(s) if scores.get(s) is not None else -1.0 for s in slugs]
    order = ranking({s: scores.get(s) for s in slugs})
    relevant = {s for s in slugs if labels[s]["intended_rank"] <= RELEVANT_TOP}
    out = {
        "pairwise": m.pairwise_accuracy(values, intended),
        "kendall_tau": m.kendall_tau(values, intended),
    }
    for k in KS:
        out[f"precision_at_{k}"] = precision_recall_at_k(order, relevant, k)[0]
    if MODEST_SLUG in labels:
        out["modest_rank"] = m.rank_of(dict(zip(slugs, values, strict=True)), MODEST_SLUG)
    return out


def score_run(records: list[dict], labels: dict, dimensions: list[dict], has_levels: bool) -> dict:
    """Every metric of a baseline run. Records hold "slug", "error", "score" and, for the
    baselines that give levels, "levels"."""
    ok = {r["slug"]: r for r in records if not r["error"]}
    keys = [d["key"] for d in dimensions]
    metrics: dict = ranking_metrics({s: r["score"] for s, r in ok.items()}, labels)
    if has_levels:
        scores = {s: r["score"] for s, r in ok.items()}
        from_levels = {s: levels_fit(r["levels"], dimensions) for s, r in ok.items()}
        summary = m.summarise(
            predictions={s: r["levels"] for s, r in ok.items()},
            labels=labels,
            dimension_keys=keys,
            fit=scores,
            fit_adjusted=from_levels,
        )
        levels_rank = ranking_metrics(from_levels, labels)
        metrics.update(
            per_dimension=summary["per_dimension"],
            exact_macro=summary["exact_macro"],
            within1_macro=summary["within1_macro"],
            exact_micro=summary["exact_micro"],
            within1_micro=summary["within1_micro"],
            null_precision=summary["null_precision"],
            null_recall=summary["null_recall"],
            level_std=summary["level_std"],
            pairwise_levels_fit=levels_rank["pairwise"],
            kendall_tau_levels_fit=levels_rank["kendall_tau"],
        )
    seconds = [r["seconds"] for r in records]
    metrics.update(
        cvs=len(records),
        failed=[r["slug"] for r in records if r["error"]],
        mean_seconds=round(sum(seconds) / len(seconds), 2) if seconds else None,
        total_seconds=round(sum(seconds), 1),
        model_calls=sum(r["model_calls"] for r in records),
        cache_hits=sum(r["cache_hits"] for r in records),
    )
    return metrics
