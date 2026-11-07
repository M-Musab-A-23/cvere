"""Compare evaluation runs side by side.

    python -m evaluation.m4.compare data/eval/m4_holistic_3b data/eval/m4_checklist_3b ... \
        --out data/eval/m4_comparison.md

Writes one table with every run and every metric, which acceptance targets each run meets, and
a few examples where the modes disagree, with the CV evidence and each run's level.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from agents.assessment.claims import Claim
from agents.assessment.features import relevant_claims

from .metrics import TARGETS
from .run_eval import DATA_DIRS, fmt

_T = TARGETS
TARGET_LABELS = {
    "pairwise_fit_adjusted": f"Pairwise ordering (fit_adjusted) >= {_T['pairwise_fit_adjusted']}",
    "kendall_tau_fit_adjusted": f"Kendall tau (fit_adjusted) >= {_T['kendall_tau_fit_adjusted']}",
    "within1_macro": f"Within-1 accuracy >= {_T['within1_macro']}",
    "level_std": f"Level SD >= {_T['level_std']}",
    "modest_in_top_4": "Modest strong candidate in top 4",
}


def load_run(path: Path) -> dict:
    metrics = json.loads((path / "metrics.json").read_text(encoding="utf-8"))
    records = {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in path.glob("*.json")
        if p.name != "metrics.json"
    }
    return {"path": path, "name": path.name, "metrics": metrics, "records": records}


def metric_table(runs: list[dict]) -> list[str]:
    columns = [
        ("Pairwise (fit_adj)", "pairwise_fit_adjusted", 2),
        ("Tau (fit_adj)", "kendall_tau_fit_adjusted", 2),
        ("Pairwise (fit)", "pairwise_fit", 2),
        ("Tau (fit)", "kendall_tau_fit", 2),
        ("Within-1", "within1_macro", 2),
        ("Exact", "exact_macro", 2),
        ("Level SD", "level_std", 2),
        ("Null P", "null_precision", 2),
        ("Null R", "null_recall", 2),
        ("Modest rank", "modest_rank", 0),
        ("Mean s/CV", "mean_seconds", 0),
        ("Total s", "total_seconds", 0),
        ("Model calls", "model_calls", 0),
    ]
    head = ["Run", "Mode", "Model", *[c[0] for c in columns]]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for run in runs:
        m, info = run["metrics"], run["metrics"]["run"]
        mode = info["mode"] + (" (whole section per call)" if info.get("batch_size") == 0 else "")
        row = [run["name"], mode, info["model"]]
        for _, key, digits in columns:
            value = m.get(key)
            row.append("n/a" if value is None else (str(value) if digits == 0 else fmt(value, 2)))
        lines.append("| " + " | ".join(row) + " |")
    return lines


def target_table(runs: list[dict]) -> list[str]:
    head = ["Target", *[r["name"] for r in runs]]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for key, label in TARGET_LABELS.items():
        cells = []
        for run in runs:
            met = run["metrics"]["targets_met"].get(key)
            cells.append("n/a" if met is None else ("met" if met else "not met"))
        lines.append("| " + " | ".join([label, *cells]) + " |")
    lines.append(
        "| **Targets met** | "
        + " | ".join(
            f"**{sum(bool(v) for v in r['metrics']['targets_met'].values())}/5**" for r in runs
        )
        + " |"
    )
    return lines


def disagreements(runs: list[dict], labels: dict, dims: list[str], limit: int = 3) -> list[dict]:
    """The (CV, dimension) pairs on which the runs differ most, one per CV, widest first. Pairs
    where the runs differ but a mode left the dimension unscored are included (null reads as 0)."""
    found = []
    for slug in labels:
        for key in dims:
            levels = {}
            for run in runs:
                record = run["records"].get(slug)
                if record and not record.get("error"):
                    levels[run["name"]] = record["levels"].get(key)
            if len(levels) < 2:
                continue
            values = [v or 0 for v in levels.values()]
            found.append((max(values) - min(values), slug, key, levels))
    found.sort(key=lambda item: (-item[0], item[1], item[2]))
    chosen, used = [], set()
    for spread, slug, key, levels in found:
        if slug in used or spread < 2:
            continue
        used.add(slug)
        chosen.append({"slug": slug, "dimension": key, "levels": levels})
        if len(chosen) == limit:
            break
    return chosen


def evidence_for(record: dict, dimension_key: str, rubric: list[dict]) -> list[str]:
    dimension = next(d for d in rubric if d["key"] == dimension_key)
    claims = [Claim(**c) for c in record["claims"]]
    return [c.text for c in relevant_claims(dimension, claims)]


def examples(runs: list[dict], labels: dict, rubric: list[dict]) -> list[str]:
    dims = [d["key"] for d in rubric]
    names = {d["key"]: d["name"] for d in rubric}
    lines: list[str] = []
    for n, item in enumerate(disagreements(runs, labels, dims), 1):
        slug, key = item["slug"], item["dimension"]
        reference = next(
            r for r in runs if slug in r["records"] and not r["records"][slug]["error"]
        )
        truth = labels[slug]["levels"][key]
        lines += [
            f"### Example {n}: {labels[slug]['name']}, {names[key]}",
            "",
            "CV evidence (claims that mention the dimension):",
            "",
            *[f"- {text}" for text in evidence_for(reference["records"][slug], key, rubric)],
            "",
            f"Intended level: **{'null' if truth is None else truth}**.",
            "",
            "| Run | Level |",
            "|---|---|",
            *[
                f"| {name} | {'null' if level is None else level} |"
                for name, level in item["levels"].items()
            ],
            "",
        ]
        for run in runs:
            record = run["records"].get(slug)
            if record and not record.get("error"):
                outcome = next(o for o in record["outcomes"] if o["dimension_key"] == key)
                notes = [n for n in outcome["notes"] if "checklist:" in n or "hybrid:" in n]
                if notes:
                    lines.append(f"- {run['name']}: " + " / ".join(notes))
        lines.append("")
    return lines


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--set",
        dest="set_name",
        choices=tuple(DATA_DIRS),
        default="first",
        help="labelled set: first (12 CVs) or hard (16 CVs, data/eval/labelled_hard)",
    )
    parser.add_argument("--data", type=Path, default=None, help="default: depends on --set")
    args = parser.parse_args(argv)
    args.data = args.data or DATA_DIRS[args.set_name]

    runs = [load_run(path) for path in args.runs]
    labels = json.loads((args.data / "labels.json").read_text(encoding="utf-8"))
    rubric = json.loads((args.data / "rubric_backend.json").read_text(encoding="utf-8"))[
        "dimensions"
    ]
    lines = [
        "# M4 scoring calibration: comparison",
        "",
        f"{len(labels)} labelled CVs, Junior Backend Engineer rubric. Higher is better for every "
        "metric except time. `fit` is the weighted mean of scored dimensions; `fit_adjusted` "
        "counts an unscored dimension as 0.",
        "",
        "## All runs",
        "",
        *metric_table(runs),
        "",
        "## Acceptance targets",
        "",
        *target_table(runs),
        "",
        "## Where the modes disagree",
        "",
        *examples(runs, labels, rubric),
    ]
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
