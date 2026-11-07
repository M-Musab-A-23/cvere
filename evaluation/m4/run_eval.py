"""Run parsing and assessment over the labelled set and score the result.

    python -m evaluation.m4.run_eval --mode hybrid --model qwen2.5:3b --out data/eval/m4_hybrid_3b

Goes straight through the agents package; no server is needed, only Ollama. Model answers are
cached in data/cache/llm/ (see --no-cache), so re-running after a code change that leaves the
prompts alone costs nothing. Saves one JSON per CV, metrics.json and metrics.md.
"""

from __future__ import annotations

import argparse
import json
import time
import traceback
from pathlib import Path

from agents.assessment.assess import DEFAULT_MODE, MODES, assess_profile
from agents.assessment.claims import extract_claims
from agents.parsing.parse import parse_cv
from agents.verification.runner import make_context, run_verifiers
from backend.app import llm
from backend.app.config import settings

from . import metrics as m

DEFAULT_DATA = Path("data/eval/labelled")
DATA_DIRS = {"first": DEFAULT_DATA, "hard": Path("data/eval/labelled_hard")}
FIXTURE_RUBRIC = Path(__file__).parent / "fixtures" / "rubric_backend.json"
MODEST_SLUG = "mei_ling_tan"


def load_rubric(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["dimensions"]


def evaluate_cv(pdf: Path, dimensions: list[dict], mode: str) -> dict:
    """Parse and assess one CV. Never raises; a failure is recorded in the record."""
    before, started = llm.stats.snapshot(), time.perf_counter()
    record: dict = {"slug": pdf.stem, "mode": mode, "error": None}
    try:
        profile, _ = parse_cv(str(pdf))
        parse_delta = llm.stats.since(before)
        data = profile.model_dump()
        # The labelled set has no real links, so only the checks that need no network apply.
        claims = extract_claims(data, data["links"])
        offline = run_verifiers(claims, make_context(claims), "offline")
        result = assess_profile(
            data,
            dimensions,
            links=data["links"],
            account_name=profile.name,
            account_email=profile.email,
            phone=profile.phone,
            mode=mode,
            verifications=offline,
        )
        agg = result.aggregate
        record.update(
            profile=data,
            levels={o.dimension_key: o.level for o in agg.outcomes},
            outcomes=[
                {
                    "dimension_key": o.dimension_key,
                    "level": o.level,
                    "confidence": o.confidence,
                    "cited_claims": o.cited_claims,
                    "rationales": o.rationales,
                    "source": o.source,
                    "notes": o.notes,
                }
                for o in agg.outcomes
            ],
            overall_fit=agg.overall_fit,
            coverage=agg.coverage,
            fit_adjusted=agg.fit_adjusted,
            flags=agg.flags,
            claims=[c.to_dict() for c in result.claims],
            sections=[
                {
                    "section": s.section,
                    "source": s.source,
                    "error": s.error,
                    "notes": s.notes,
                    "results": [vars(r) for r in s.results],
                }
                for s in result.sections
            ],
            parse_calls=parse_delta.calls,
        )
    except Exception as exc:
        record.update(error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
    delta = llm.stats.since(before)
    elapsed = time.perf_counter() - started
    record.update(
        model_calls=delta.calls,
        cache_hits=delta.cache_hits,
        # Wall time as if nothing had been cached: replace the time actually spent waiting on
        # the model with the time each answer originally took.
        seconds=round(elapsed - delta.real_seconds + delta.recorded_seconds, 2),
    )
    return record


def score(records: list[dict], labels: dict, dimension_keys: list[str]) -> dict:
    ok = {r["slug"]: r for r in records if not r["error"]}
    metrics = m.summarise(
        predictions={s: r["levels"] for s, r in ok.items()},
        labels=labels,
        dimension_keys=dimension_keys,
        fit={s: r["overall_fit"] for s, r in ok.items()},
        fit_adjusted={s: r["fit_adjusted"] for s, r in ok.items()},
        modest_slug=MODEST_SLUG,
    )
    seconds = [r["seconds"] for r in records]
    metrics.update(
        cvs=len(records),
        failed=[r["slug"] for r in records if r["error"]],
        mean_seconds=round(sum(seconds) / len(seconds), 1) if seconds else None,
        total_seconds=round(sum(seconds), 1),
        model_calls=sum(r["model_calls"] for r in records),
        cache_hits=sum(r["cache_hits"] for r in records),
    )
    metrics["targets_met"] = m.targets_met(metrics)
    return metrics


def fmt(value, digits=2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def batch_note(run: dict) -> str:
    size = run.get("batch_size")
    if size is None:
        return ""
    return " (a whole section per call)" if size == 0 else f" ({size} dimensions per call)"


def render_markdown(run: dict, metrics: dict, labels: dict, records: list[dict]) -> str:
    met = metrics["targets_met"]
    mark = {True: "met", False: "not met", None: "n/a"}
    lines = [
        f"# {run['name']}",
        "",
        f"Mode `{run['mode']}`{batch_note(run)}, model `{run['model']}`, {metrics['cvs']} CVs, "
        f"cache {'on' if run['cache'] else 'off'}.",
        "",
        "| Metric | Value | Target |",
        "|---|---|---|",
        f"| Pairwise ordering (fit_adjusted) | {fmt(metrics['pairwise_fit_adjusted'])} "
        f"| >= 0.80: {mark[met['pairwise_fit_adjusted']]} |",
        f"| Pairwise ordering (fit) | {fmt(metrics['pairwise_fit'])} | |",
        f"| Kendall tau (fit_adjusted) | {fmt(metrics['kendall_tau_fit_adjusted'])} "
        f"| >= 0.60: {mark[met['kendall_tau_fit_adjusted']]} |",
        f"| Kendall tau (fit) | {fmt(metrics['kendall_tau_fit'])} | |",
        f"| Within-1 accuracy (mean of dimensions) | {fmt(metrics['within1_macro'])} "
        f"| >= 0.70: {mark[met['within1_macro']]} |",
        f"| Exact accuracy (mean of dimensions) | {fmt(metrics['exact_macro'])} | |",
        f"| Level standard deviation | {fmt(metrics['level_std'])} "
        f"| >= 0.8: {mark[met['level_std']]} |",
        f"| Null precision / recall | {fmt(metrics['null_precision'])} / "
        f"{fmt(metrics['null_recall'])} | |",
        f"| Modest strong candidate rank | {metrics.get('modest_rank', 'n/a')} "
        f"| top 4: {mark[met['modest_in_top_4']]} |",
        f"| Mean / total seconds per CV | {fmt(metrics['mean_seconds'], 1)} / "
        f"{fmt(metrics['total_seconds'], 0)} | |",
        f"| Model calls (cache hits) | {metrics['model_calls']} ({metrics['cache_hits']}) | |",
        "",
        "## Per dimension",
        "",
        "| Dimension | Exact | Within 1 | Null P | Null R | Level SD |",
        "|---|---|---|---|---|---|",
    ]
    for key, d in metrics["per_dimension"].items():
        lines.append(
            f"| {key} | {fmt(d['exact'])} | {fmt(d['within_1'])} | {fmt(d['null_precision'])} "
            f"| {fmt(d['null_recall'])} | {fmt(d['level_std'])} |"
        )
    lines += [
        "",
        "## Ranking",
        "",
        "| Intended rank | Candidate | Predicted fit_adjusted | Predicted fit | Seconds |",
        "|---|---|---|---|---|",
    ]
    by_slug = {r["slug"]: r for r in records}
    for slug, label in sorted(labels.items(), key=lambda kv: kv[1]["intended_rank"]):
        r = by_slug.get(slug, {})
        lines.append(
            f"| {label['intended_rank']} | {label['name']} | {fmt(r.get('fit_adjusted'), 1)} "
            f"| {fmt(r.get('overall_fit'))} | {fmt(r.get('seconds'), 0)} |"
        )
    if metrics["failed"]:
        lines += ["", f"Failed CVs: {', '.join(metrics['failed'])}"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=MODES, default=DEFAULT_MODE)
    parser.add_argument("--model", default=settings.llm_model)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--set",
        dest="set_name",
        choices=tuple(DATA_DIRS),
        default="first",
        help="labelled set: first (12 CVs) or hard (16 CVs, data/eval/labelled_hard)",
    )
    parser.add_argument("--data", type=Path, default=None, help="default: depends on --set")
    parser.add_argument("--rubric", type=Path, default=None)
    parser.add_argument(
        "--batch-size",
        type=int,
        default=settings.checklist_batch_size,
        help="dimensions per model call in checklist and hybrid mode; 0 = a whole section",
    )
    parser.add_argument("--no-cache", action="store_true", help="always call the model")
    parser.add_argument("--only", nargs="*", help="slugs to run (default: all)")
    args = parser.parse_args(argv)
    args.data = args.data or DATA_DIRS[args.set_name]

    settings.llm_model = args.model
    settings.llm_cache = not args.no_cache
    settings.checklist_batch_size = args.batch_size
    rubric_path = args.rubric or (
        args.data / "rubric_backend.json"
        if (args.data / "rubric_backend.json").is_file()
        else FIXTURE_RUBRIC
    )
    dimensions = load_rubric(rubric_path)
    keys = [d["key"] for d in dimensions]
    labels = json.loads((args.data / "labels.json").read_text(encoding="utf-8"))
    slugs = [s for s in sorted(labels) if not args.only or s in args.only]
    args.out.mkdir(parents=True, exist_ok=True)

    run = {
        "name": args.out.name,
        "mode": args.mode,
        "model": args.model,
        "cache": settings.llm_cache,
        "batch_size": args.batch_size if args.mode != "holistic" else None,
        "rubric": str(rubric_path),
    }
    records = []
    for slug in slugs:
        record = evaluate_cv(args.data / f"{slug}.pdf", dimensions, args.mode)
        (args.out / f"{slug}.json").write_text(
            json.dumps(record, indent=2, default=str), encoding="utf-8"
        )
        records.append(record)
        status = record["error"] or f"fit_adjusted {record['fit_adjusted']}"
        print(
            f"{slug:<20} {record['seconds']:>7.1f}s  calls {record['model_calls']:>2}  {status}",
            flush=True,
        )

    metrics = score(records, {s: labels[s] for s in slugs}, keys)
    (args.out / "metrics.json").write_text(
        json.dumps({"run": run, **metrics}, indent=2), encoding="utf-8"
    )
    (args.out / "metrics.md").write_text(
        render_markdown(run, metrics, {s: labels[s] for s in slugs}, records), encoding="utf-8"
    )
    print(f"Wrote {args.out / 'metrics.md'}")


if __name__ == "__main__":
    main()
