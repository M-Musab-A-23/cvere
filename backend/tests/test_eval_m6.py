"""The M6 shortlist evaluation: metric helpers, loading cached runs and the report."""

import json

from agents.ranking.rank import CandidateInput, DimInput
from evaluation.m6.run_shortlist_eval import (
    evaluate,
    load_candidates,
    precision_recall_at_k,
    render,
)

RUBRIC = [
    {"key": "a", "name": "A", "weight": 0.6, "must_have": True},
    {"key": "b", "name": "B", "weight": 0.4},
]


def test_precision_and_recall_at_k():
    ranked = ["w", "x", "y", "z"]
    relevant = {"w", "y", "q"}
    assert precision_recall_at_k(ranked, relevant, 2) == (0.5, 1 / 3)
    assert precision_recall_at_k(ranked, relevant, 4) == (0.5, 2 / 3)
    assert precision_recall_at_k(ranked, set(), 2) == (0.0, 0.0)


def write_run(tmp_path, records):
    for slug, (fit, coverage, levels) in records.items():
        outcomes = [
            {"dimension_key": k, "level": v, "confidence": 0.9 if v else None}
            for k, v in levels.items()
        ]
        (tmp_path / f"{slug}.json").write_text(
            json.dumps(
                {
                    "error": None,
                    "fit_adjusted": fit,
                    "coverage": coverage,
                    "overall_fit": None,
                    "flags": [],
                    "outcomes": outcomes,
                }
            )
        )
    (tmp_path / "metrics.json").write_text("{}")  # must be ignored


def labels(order):
    return {s: {"intended_rank": i, "group": "g"} for i, s in enumerate(order, start=1)}


def test_load_candidates_skips_metrics_and_failed_records(tmp_path):
    write_run(tmp_path, {"one": (80, 1.0, {"a": 4, "b": 4})})
    (tmp_path / "bad.json").write_text(json.dumps({"error": "boom"}))
    loaded = load_candidates(tmp_path, RUBRIC)
    assert list(loaded) == ["one"]
    assert isinstance(loaded["one"], CandidateInput)
    assert loaded["one"].dimensions[0].must_have is True
    assert isinstance(loaded["one"].dimensions[0], DimInput)


def test_evaluate_reports_precision_tiers_and_insufficient_evidence(tmp_path):
    write_run(
        tmp_path,
        {
            "best": (100, 1.0, {"a": 5, "b": 5}),
            "good": (80, 1.0, {"a": 4, "b": 4}),
            "thin": (60, 0.4, {"a": None, "b": 5}),
            "poor": (20, 1.0, {"a": 1, "b": 1}),
        },
    )
    result = evaluate(
        load_candidates(tmp_path, RUBRIC), labels(["best", "good", "thin", "poor"]), top=3, target=5
    )
    assert result["tiers"]["strong_match"] == 2
    assert result["relevant_insufficient"] == ["thin"]
    assert result["at_k"][3]["precision"] == 1.0  # thin is ranked third, ahead of poor
    assert [r["slug"] for r in result["rows"]][:2] == ["best", "good"]
    assert sum(result["stability"].values()) == 4
    assert result["suggested"]["count"] == 2 and result["suggested"]["precision"] == 1.0


def test_render_names_every_section(tmp_path):
    write_run(tmp_path, {"best": (100, 1.0, {"a": 5, "b": 5}), "poor": (20, 1.0, {"a": 1, "b": 1})})
    result = evaluate(load_candidates(tmp_path, RUBRIC), labels(["best", "poor"]), 1, 5)
    text = render(result, "cached")
    for heading in ("Precision and recall", "Tier distribution", "Stability", "Ranking"):
        assert heading in text
