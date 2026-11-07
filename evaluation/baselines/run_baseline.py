"""Run one baseline over the labelled set and score it with the M4 metrics.

    python -m evaluation.baselines.run_baseline --baseline b0 --out data/eval/b0_lexical
    python -m evaluation.baselines.run_baseline --baseline b2 --model qwen2.5:3b \
        --out data/eval/b2_single_3b

Reads the CV PDFs and labels.json from --data (default data/eval/labelled, written by
`python -m evaluation.m4.make_labelled_set`). Model answers go through the shared cache
(data/cache/llm/) unless --no-cache. Writes one JSON per CV, metrics.json and metrics.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

from backend.app import llm
from backend.app.config import settings
from evaluation.m4.run_eval import DATA_DIRS, fmt, load_rubric

from . import common

BASELINE_NAMES = ("b0", "b1", "b2", "b3")


def baseline_class(name: str):
    """The class of a baseline, imported only when it is used."""
    if name == "b0":
        from .b0_lexical import LexicalBaseline

        return LexicalBaseline
    if name == "b1":
        from .b1_embedding import EmbeddingBaseline

        return EmbeddingBaseline
    if name == "b2":
        from .b2_single import SingleCallBaseline

        return SingleCallBaseline
    if name == "b3":
        from .b3_multiagent import MultiAgentBaseline

        return MultiAgentBaseline
    raise ValueError(f"unknown baseline {name!r}")


def make_baseline(name: str, job: str, dimensions: list[dict], corpus: list[str], model: str):
    return baseline_class(name)(job, dimensions, corpus, model=model)


def evaluate_cv(baseline, slug: str, text: str) -> dict:
    """One CV through the baseline. Never raises; a failure is recorded in the record."""
    before, started = llm.stats.snapshot(), time.perf_counter()
    record: dict = {"slug": slug, "baseline": baseline.name, "error": None, "score": None}
    try:
        record.update(baseline.evaluate(text))
    except Exception as exc:
        record.update(error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
    delta = llm.stats.since(before)
    elapsed = time.perf_counter() - started
    record.update(
        model_calls=delta.calls,
        cache_hits=delta.cache_hits,
        # As in M4: the time an uncached run would have taken.
        seconds=round(elapsed - delta.real_seconds + delta.recorded_seconds, 3),
    )
    return record


def run(
    name: str,
    model: str,
    data: Path,
    out: Path,
    only: list[str] | None = None,
    cache: bool = True,
    log=print,
    job_path: Path | None = None,
) -> dict:
    """Run a baseline over the labelled set; write per-CV JSON, metrics.json and metrics.md."""
    settings.llm_cache = cache
    if model and name in ("b2", "b3"):
        settings.llm_model = model
    dimensions = load_rubric(common.rubric_path(data))
    all_labels = json.loads((data / "labels.json").read_text(encoding="utf-8"))
    slugs = [s for s in sorted(all_labels) if not only or s in only]
    labels = {s: all_labels[s] for s in slugs}
    texts = {s: common.cv_text(data / f"{s}.pdf") for s in slugs}
    job = common.job_posting(job_path)
    baseline = make_baseline(name, job, dimensions, list(texts.values()), model)
    out.mkdir(parents=True, exist_ok=True)

    records = []
    for i, slug in enumerate(slugs, 1):
        record = evaluate_cv(baseline, slug, texts[slug])
        (out / f"{slug}.json").write_text(
            json.dumps(record, indent=2, default=str), encoding="utf-8"
        )
        records.append(record)
        status = record["error"] or f"score {record['score']}"
        log(
            f"[{i:>2}/{len(slugs)}] {slug:<20} {record['seconds']:>7.1f}s  "
            f"calls {record['model_calls']:>2}  {status}"
        )

    metrics = common.score_run(records, labels, dimensions, baseline.has_levels)
    info = {
        "name": out.name,
        "baseline": name,
        "description": baseline.description,
        "model": getattr(baseline, "model", None) or (model if baseline.uses_model else "none"),
        "cache": cache,
        "has_levels": baseline.has_levels,
        "data": str(data),
        "job_posting": str(job_path or common.JOB_POSTING),
    }
    (out / "metrics.json").write_text(
        json.dumps({"run": info, **metrics}, indent=2), encoding="utf-8"
    )
    (out / "metrics.md").write_text(render_markdown(info, metrics, labels, records), "utf-8")
    log(f"Wrote {out / 'metrics.md'}")
    return {"run": info, **metrics}


def render_markdown(info: dict, metrics: dict, labels: dict, records: list[dict]) -> str:
    lines = [
        f"# {info['name']}",
        "",
        f"Baseline `{info['baseline']}`: {info['description']}. Model `{info['model']}`, "
        f"{metrics['cvs']} CVs, cache {'on' if info['cache'] else 'off'}.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Pairwise ordering (overall score) | {fmt(metrics['pairwise'])} |",
        f"| Kendall tau (overall score) | {fmt(metrics['kendall_tau'])} |",
        f"| Precision@3 / @5 (intended top 5) | {fmt(metrics['precision_at_3'])} / "
        f"{fmt(metrics['precision_at_5'])} |",
        f"| Modest strong candidate rank | {metrics.get('modest_rank', 'n/a')} |",
    ]
    if info["has_levels"]:
        lines += [
            f"| Pairwise / tau (fit from levels) | {fmt(metrics['pairwise_levels_fit'])} / "
            f"{fmt(metrics['kendall_tau_levels_fit'])} |",
            f"| Within-1 accuracy (mean of dimensions) | {fmt(metrics['within1_macro'])} |",
            f"| Exact accuracy (mean of dimensions) | {fmt(metrics['exact_macro'])} |",
            f"| Level standard deviation | {fmt(metrics['level_std'])} |",
            f"| Null precision / recall | {fmt(metrics['null_precision'])} / "
            f"{fmt(metrics['null_recall'])} |",
        ]
    lines += [
        f"| Mean / total seconds per CV | {fmt(metrics['mean_seconds'], 2)} / "
        f"{fmt(metrics['total_seconds'], 1)} |",
        f"| Model calls (cache hits) | {metrics['model_calls']} ({metrics['cache_hits']}) |",
    ]
    if info["has_levels"]:
        lines += [
            "",
            "## Per dimension",
            "",
            "| Dimension | Exact | Within 1 | Null P | Null R | Level SD |",
            "|---|---|---|---|---|---|",
        ]
        for key, d in metrics["per_dimension"].items():
            lines.append(
                f"| {key} | {fmt(d['exact'])} | {fmt(d['within_1'])} | "
                f"{fmt(d['null_precision'])} | {fmt(d['null_recall'])} | {fmt(d['level_std'])} |"
            )
    lines += [
        "",
        "## Ranking",
        "",
        "| Intended rank | Candidate | Predicted rank | Score |",
        "|---|---|---|---|",
    ]
    by_slug = {r["slug"]: r for r in records}
    order = common.ranking({s: by_slug[s]["score"] for s in labels})
    for slug, label in sorted(labels.items(), key=lambda kv: kv[1]["intended_rank"]):
        lines.append(
            f"| {label['intended_rank']} | {label['name']} | {order.index(slug) + 1} | "
            f"{fmt(by_slug[slug]['score'], 1)} |"
        )
    if metrics["failed"]:
        lines += ["", f"Failed CVs: {', '.join(metrics['failed'])}"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--baseline", choices=BASELINE_NAMES, required=True)
    parser.add_argument(
        "--model",
        default="",
        help="chat model for b2 and b3 (default LLM_MODEL); ignored by b0 and b1",
    )
    parser.add_argument(
        "--embed-model",
        default="",
        help="embedding model for b1 (default BASELINE_EMBED_MODEL)",
    )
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
        "--job", type=Path, default=None, help="job posting text file (default job_posting.txt)"
    )
    parser.add_argument("--no-cache", action="store_true", help="always call the model")
    parser.add_argument("--only", nargs="*", help="slugs to run (default: all)")
    args = parser.parse_args(argv)
    args.data = args.data or DATA_DIRS[args.set_name]
    if not (args.data / "labels.json").is_file():
        print(
            f"No labelled set in {args.data}. Run: python -m evaluation.m4.make_labelled_set "
            f"--set {args.set_name}"
        )
        return 2
    model = ""
    if args.baseline == "b1":
        model = args.embed_model or settings.baseline_embed_model
    elif args.baseline in ("b2", "b3"):
        model = args.model or settings.llm_model
    if args.baseline != "b0" and not llm.is_available():
        print(f"The model server at {settings.llm_base_url} is not reachable. Start Ollama first.")
        return 2
    run(
        args.baseline,
        model,
        args.data,
        args.out,
        args.only,
        cache=not args.no_cache,
        job_path=args.job,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
