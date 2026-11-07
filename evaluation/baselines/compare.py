"""Compare baseline runs with CVere runs in one table.

    python -m evaluation.baselines.compare data/eval/b0_lexical data/eval/b2_single_3b \
        data/eval/m4_hybrid_3b --out data/eval/baselines_comparison.md

Reads any set of run folders: baseline runs (run_baseline.py) and CVere runs
(evaluation/m4/run_eval.py). For a CVere run the overall score is fit_adjusted, and precision@3
and @5 are worked out from its per-CV files and labels.json. --recorded-cvere adds a column with
the hybrid figures recorded in evaluation/README.md, for when that run folder is not at hand.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evaluation.m4.run_eval import DATA_DIRS, fmt

from . import common

# Hybrid mode, two dimensions per call, qwen2.5:3b: evaluation/README.md (M4 and M6 tables).
RECORDED_CVERE = {
    "name": "CVere hybrid (recorded)",
    "system": "CVere, hybrid mode (figures from evaluation/README.md)",
    "model": "qwen2.5:3b",
    "pairwise": 0.94,
    "kendall_tau": 0.88,
    "precision_at_3": 1.0,
    "precision_at_5": 1.0,
    "modest_rank": 3,
    "pairwise_levels_fit": 0.94,
    "kendall_tau_levels_fit": 0.88,
    "within1_macro": 0.76,
    "level_std": 1.42,
    "mean_seconds": 234,
    "model_calls": 92,
}

ROWS = [
    ("Model", "model", None),
    ("Pairwise ordering (overall score)", "pairwise", 2),
    ("Kendall tau (overall score)", "kendall_tau", 2),
    ("Precision@3 (intended top 5)", "precision_at_3", 2),
    ("Precision@5 (intended top 5)", "precision_at_5", 2),
    ("Modest strong candidate rank", "modest_rank", 0),
    ("Pairwise ordering (fit from levels)", "pairwise_levels_fit", 2),
    ("Kendall tau (fit from levels)", "kendall_tau_levels_fit", 2),
    ("Within-1 accuracy (mean of dimensions)", "within1_macro", 2),
    ("Exact accuracy (mean of dimensions)", "exact_macro", 2),
    ("Level standard deviation", "level_std", 2),
    ("Null precision", "null_precision", 2),
    ("Null recall", "null_recall", 2),
    ("Mean seconds per CV", "mean_seconds", 1),
    ("Model calls (whole run)", "model_calls", 0),
    ("Failed CVs", "failed", None),
]


def load(path: Path, labels: dict | None) -> dict:
    """One run folder as a flat row of the comparison table."""
    metrics = json.loads((path / "metrics.json").read_text(encoding="utf-8"))
    info = metrics.get("run", {})
    if "baseline" in info:
        row = {k: metrics.get(k) for _, k, _ in ROWS}
        row.update(system=f"{info['baseline'].upper()}: {info['description']}")
    else:  # a CVere run from evaluation/m4/run_eval.py
        row = {
            "pairwise": metrics.get("pairwise_fit_adjusted"),
            "kendall_tau": metrics.get("kendall_tau_fit_adjusted"),
            "pairwise_levels_fit": metrics.get("pairwise_fit_adjusted"),
            "kendall_tau_levels_fit": metrics.get("kendall_tau_fit_adjusted"),
            **{k: metrics.get(k) for k in ("modest_rank", "within1_macro", "exact_macro")},
            **{k: metrics.get(k) for k in ("level_std", "null_precision", "null_recall")},
            **{k: metrics.get(k) for k in ("mean_seconds", "model_calls", "failed")},
        }
        mode = info.get("mode", "?")
        row["system"] = f"CVere, {mode} mode"
        if labels:
            scores = {}
            for slug in labels:
                record_path = path / f"{slug}.json"
                if record_path.is_file():
                    record = json.loads(record_path.read_text(encoding="utf-8"))
                    scores[slug] = None if record.get("error") else record.get("fit_adjusted")
            ranked = common.ranking_metrics(scores, labels)
            row.update(
                precision_at_3=ranked["precision_at_3"], precision_at_5=ranked["precision_at_5"]
            )
    row.update(name=path.name, model=info.get("model"))
    return row


def cell(value, digits) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, list):
        return ", ".join(value) if value else "none"
    if digits is None:
        return str(value)
    if digits == 0:
        return str(round(value)) if isinstance(value, float) else str(value)
    return fmt(value, digits)


def table(rows: list[dict]) -> list[str]:
    lines = [
        "| Metric | " + " | ".join(r["name"] for r in rows) + " |",
        "|---|" + "---|" * len(rows),
    ]
    for label, key, digits in ROWS:
        lines.append(f"| {label} | " + " | ".join(cell(r.get(key), digits) for r in rows) + " |")
    return lines


def render(rows: list[dict], cvs: int | None) -> str:
    lines = [
        "# Baselines against CVere",
        "",
        f"{cvs or 'The'} labelled CVs, Junior Backend Engineer rubric. Higher is better for every "
        "metric except time, calls and failures. The overall score is each system's own 0-100 "
        'score (CVere: fit_adjusted). "Fit from levels" weights the predicted levels with the '
        "rubric weights, null as 0 (for CVere the same as fit_adjusted). Precision@k counts the "
        "first k candidates that are in the intended top 5. n/a: the system gives no levels.",
        "",
        "## Systems",
        "",
        *[f"- **{r['name']}**: {r['system']}" for r in rows],
        "",
        "## All metrics",
        "",
        *table(rows),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="*", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--set",
        dest="set_name",
        choices=tuple(DATA_DIRS),
        default="first",
        help="labelled set: first (12 CVs) or hard (16 CVs, data/eval/labelled_hard)",
    )
    parser.add_argument("--data", type=Path, default=None, help="default: depends on --set")
    parser.add_argument(
        "--recorded-cvere",
        action="store_true",
        help="add the hybrid figures recorded in evaluation/README.md as a column",
    )
    args = parser.parse_args(argv)
    args.data = args.data or DATA_DIRS[args.set_name]
    if args.recorded_cvere and args.set_name != "first":
        print("The recorded CVere figures are for the first set; leaving that column out.")
        args.recorded_cvere = False

    labels_path = args.data / "labels.json"
    labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.is_file() else None
    rows = []
    for path in args.runs:
        if not (path / "metrics.json").is_file():
            print(f"Skipping {path}: no metrics.json")
            continue
        rows.append(load(path, labels))
    if args.recorded_cvere:
        rows.append(dict(RECORDED_CVERE))
    if not rows:
        print("Nothing to compare.")
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = render(rows, len(labels) if labels else None)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
