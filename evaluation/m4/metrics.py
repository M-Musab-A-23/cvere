"""Metrics for comparing predicted rubric levels with the labelled set. Pure functions."""

from __future__ import annotations

import math
import statistics
from itertools import combinations

Level = int | None  # 1-5, or None for "insufficient evidence"

# Targets from the M4 calibration brief.
TARGETS = {
    "pairwise_fit_adjusted": 0.80,
    "kendall_tau_fit_adjusted": 0.60,
    "within1_macro": 0.70,
    "level_std": 0.8,
}
MODEST_TOP_N = 4


def exact(pred: Level, truth: Level) -> bool:
    """Null counts as its own class: null matches only null."""
    return pred == truth


def within_one(pred: Level, truth: Level) -> bool:
    if pred is None or truth is None:
        return pred is None and truth is None
    return abs(pred - truth) <= 1


def accuracy(pairs: list[tuple[Level, Level]], fn=exact) -> float | None:
    """Share of (predicted, truth) pairs that fn accepts; None for an empty list."""
    return sum(fn(p, t) for p, t in pairs) / len(pairs) if pairs else None


def null_precision_recall(
    pairs: list[tuple[Level, Level]],
) -> tuple[float | None, float | None]:
    """Treat null as the positive class: precision = right nulls / predicted nulls, recall =
    right nulls / true nulls. None when the denominator is zero."""
    predicted = [(p, t) for p, t in pairs if p is None]
    actual = [(p, t) for p, t in pairs if t is None]
    right = sum(1 for p, t in pairs if p is None and t is None)
    return (
        right / len(predicted) if predicted else None,
        right / len(actual) if actual else None,
    )


def level_spread(levels: list[Level]) -> float | None:
    """Population standard deviation of the predicted levels, ignoring nulls."""
    values = [v for v in levels if v is not None]
    return statistics.pstdev(values) if len(values) >= 2 else (0.0 if values else None)


def kendall_tau(a: list[float], b: list[float]) -> float | None:
    """Kendall's tau-b between two score lists (ties handled). None if either is constant."""
    if len(a) != len(b):
        raise ValueError("lists must have the same length")
    concordant = discordant = ties_a = ties_b = 0
    for i, j in combinations(range(len(a)), 2):
        da, db = a[i] - a[j], b[i] - b[j]
        if da == 0 and db == 0:
            continue
        if da == 0:
            ties_a += 1
        elif db == 0:
            ties_b += 1
        elif (da > 0) == (db > 0):
            concordant += 1
        else:
            discordant += 1
    denominator = math.sqrt((concordant + discordant + ties_a) * (concordant + discordant + ties_b))
    return (concordant - discordant) / denominator if denominator else None


def pairwise_accuracy(pred: list[float], truth: list[float]) -> float | None:
    """Among pairs the truth orders strictly, the share the prediction orders the same way.
    A pair the prediction ties counts as half."""
    right = total = 0.0
    for i, j in combinations(range(len(truth)), 2):
        if truth[i] == truth[j]:
            continue
        total += 1
        d = pred[i] - pred[j]
        if d == 0:
            right += 0.5
        elif (d > 0) == (truth[i] > truth[j]):
            right += 1
    return right / total if total else None


def rank_of(scores: dict[str, float], key: str) -> int:
    """1-based rank of `key` (best first); ties share the better rank."""
    return 1 + sum(1 for v in scores.values() if v > scores[key])


def summarise(
    predictions: dict[str, dict[str, Level]],
    labels: dict[str, dict],
    dimension_keys: list[str],
    fit: dict[str, float | None],
    fit_adjusted: dict[str, float],
    modest_slug: str | None = None,
) -> dict:
    """All accuracy and ranking metrics for one run.

    predictions: slug -> {dimension_key: level}; labels: slug -> {"levels", "intended_rank"};
    fit / fit_adjusted: slug -> predicted overall score.
    """
    slugs = sorted(labels)
    per_dimension, all_pairs = {}, []
    for key in dimension_keys:
        pairs = [(predictions.get(s, {}).get(key), labels[s]["levels"][key]) for s in slugs]
        all_pairs += pairs
        precision, recall = null_precision_recall(pairs)
        per_dimension[key] = {
            "exact": accuracy(pairs),
            "within_1": accuracy(pairs, within_one),
            "null_precision": precision,
            "null_recall": recall,
            "level_std": level_spread([p for p, _ in pairs]),
        }
    precision, recall = null_precision_recall(all_pairs)
    macro = lambda name: statistics.mean(d[name] for d in per_dimension.values())  # noqa: E731
    intended = [-labels[s]["intended_rank"] for s in slugs]  # higher = better
    # A run that failed on a CV has no fit for it: rank it last.
    fit_values = [fit.get(s) if fit.get(s) is not None else -1.0 for s in slugs]
    adjusted_values = [fit_adjusted.get(s, 0.0) for s in slugs]
    result = {
        "per_dimension": per_dimension,
        "exact_macro": macro("exact"),
        "within1_macro": macro("within_1"),
        "exact_micro": accuracy(all_pairs),
        "within1_micro": accuracy(all_pairs, within_one),
        "null_precision": precision,
        "null_recall": recall,
        "level_std": level_spread([p for p, _ in all_pairs]),
        "kendall_tau_fit": kendall_tau(fit_values, intended),
        "kendall_tau_fit_adjusted": kendall_tau(adjusted_values, intended),
        "pairwise_fit": pairwise_accuracy(fit_values, intended),
        "pairwise_fit_adjusted": pairwise_accuracy(adjusted_values, intended),
    }
    if modest_slug in labels:
        scores = dict(zip(slugs, adjusted_values, strict=True))
        result["modest_rank"] = rank_of(scores, modest_slug)
    return result


def targets_met(metrics: dict) -> dict[str, bool | None]:
    """Whether each acceptance target is met; None if the metric could not be computed."""

    def at_least(value, target):
        return None if value is None else value >= target

    return {
        "pairwise_fit_adjusted": at_least(
            metrics.get("pairwise_fit_adjusted"), TARGETS["pairwise_fit_adjusted"]
        ),
        "kendall_tau_fit_adjusted": at_least(
            metrics.get("kendall_tau_fit_adjusted"), TARGETS["kendall_tau_fit_adjusted"]
        ),
        "within1_macro": at_least(metrics.get("within1_macro"), TARGETS["within1_macro"]),
        "level_std": at_least(metrics.get("level_std"), TARGETS["level_std"]),
        "modest_in_top_4": (
            None if "modest_rank" not in metrics else metrics["modest_rank"] <= MODEST_TOP_N
        ),
    }
