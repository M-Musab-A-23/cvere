"""Run the parsing pipeline over the labelled set and score the profiles.

    python -m evaluation.m3.run_parse_eval --out data/eval/m3_run

Goes straight through the agents package; no server is needed, only Ollama. Build the set first
with ``python -m evaluation.m3.make_parse_set``. One JSON per CV, plus metrics.json and
metrics.md. A CV that fails to parse is recorded with its error and left out of the averages.
"""

from __future__ import annotations

import argparse
import json
import time
import traceback
from pathlib import Path

from agents.parsing.extract import extract_document
from agents.parsing.structure import structure_profile_detailed
from backend.app import llm
from backend.app.config import settings

from . import metrics as m

DEFAULT_DATA = Path("data/eval/parse")


def evaluate_cv(path: Path) -> dict:
    """Parse one CV (PDF or Word) and return the profile, quality record, timing and model usage."""
    before = llm.stats.since(llm.CallStats())
    started = time.perf_counter()
    record: dict = {"slug": path.stem}
    try:
        document = extract_document(str(path))
        result = structure_profile_detailed(
            document.text,
            [annotation.uri for annotation in document.annotations],
            document,
        )
        record.update(
            profile=result.profile.model_dump(),
            quality=result.quality(),
            error=result.error,
            warnings=result.warnings,
            dropped_fields=result.dropped_fields,
            pages=document.pages,
            columns=document.columns,
        )
    except Exception as exc:
        record.update(error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
    delta = llm.stats.since(before)
    elapsed = time.perf_counter() - started
    record.update(
        model_calls=delta.calls,
        cache_hits=delta.cache_hits,
        # Wall time as if nothing had been cached.
        seconds=round(elapsed - delta.real_seconds + delta.recorded_seconds, 2),
    )
    return record


CV_SUFFIXES = (".pdf", ".docx")


def cv_path(data: Path, slug: str) -> Path:
    """The CV file of a labelled case: a PDF, or a Word file in the consented set."""
    for suffix in CV_SUFFIXES:
        path = data / f"{slug}{suffix}"
        if path.exists():
            return path
    return data / f"{slug}.pdf"  # reported as a missing file by evaluate_cv


def score(records: list[dict], labels: dict) -> dict:
    ok = [r for r in records if r.get("profile")]
    reports = [m.evaluate_case(r["profile"], labels[r["slug"]]) for r in ok]
    summary = m.aggregate(reports)
    summary["targets_met"] = m.meets_targets(summary)
    seconds = [r["seconds"] for r in records]
    summary.update(
        cvs=len(records),
        failed=[r["slug"] for r in records if not r.get("profile")],
        mean_seconds=round(sum(seconds) / len(seconds), 2) if seconds else None,
        total_seconds=round(sum(seconds), 2),
        model_calls=sum(r["model_calls"] for r in records),
        cache_hits=sum(r["cache_hits"] for r in records),
        fallbacks=sum(1 for r in ok if r["quality"].get("used_fallback")),
        dropped_fields=sum(len(r["quality"].get("dropped_fields") or []) for r in ok),
    )
    return summary


def fmt(value, digits=2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def mark(ok) -> str:
    return "met" if ok else "not met"


def render_markdown(run: dict, summary: dict, labels: dict, records: list[dict]) -> str:
    met = summary["targets_met"]
    contact = fmt(summary["contact_accuracy"])
    link_recall = fmt(summary["links"]["recall"])
    link_precision = fmt(summary["links"]["precision"])
    lines = [
        f"# {run['name']}",
        "",
        f"Model `{run['model']}`, {summary['cvs']} CVs, cache {'on' if run['cache'] else 'off'}.",
        "",
        "| Metric | Value | Target |",
        "|---|---|---|",
        f"| Contact accuracy | {contact} | >= 0.95: {mark(met['contact_accuracy'])} |",
        f"| Link recall | {link_recall} | >= 0.90: {mark(met['link_recall'])} |",
        f"| Link precision | {link_precision} | >= 0.90: {mark(met['link_precision'])} |",
        f"| Link kind accuracy | {fmt(summary['links']['kind_accuracy'])} | |",
        f"| Entry F1 (mean) | {fmt(_entry_f1(summary))} | >= 0.80: {mark(met['entry_f1'])} |",
        f"| Identifier recall | {fmt(summary['identifiers']['recall'])} "
        f"| >= 0.90: {mark(met['identifier_recall'])} |",
        f"| Skills F1 | {fmt(summary['skills']['f1'])} | |",
        f"| Fallback parses | {summary['fallbacks']} / {summary['cvs']} | |",
        f"| Dropped model fields | {summary['dropped_fields']} | |",
        f"| Mean / total seconds per CV | {fmt(summary['mean_seconds'])} / "
        f"{fmt(summary['total_seconds'], 0)} | |",
        f"| Model calls (cache hits) | {summary['model_calls']} ({summary['cache_hits']}) | |",
        "",
        "## Contacts",
        "",
        "| Field | Accuracy |",
        "|---|---|",
    ]
    for field, value in summary["contacts"].items():
        lines.append(f"| {field} | {fmt(value)} |")
    lines += [
        "",
        "## Entries",
        "",
        "| Section | Recall | Precision | F1 |",
        "|---|---|---|---|",
    ]
    for field, scores in summary["entries"].items():
        lines.append(
            f"| {field} | {fmt(scores['recall'])} | {fmt(scores['precision'])} "
            f"| {fmt(scores['f1'])} |"
        )
    lines += [
        "",
        "## Per CV",
        "",
        "| CV | Contacts | Links F1 | Entry F1 | Fallback | Seconds |",
        "|---|---|---|---|---|---|",
    ]
    by_slug = {r["slug"]: r for r in records}
    for slug in labels:
        record = by_slug.get(slug, {})
        if not record.get("profile"):
            lines.append(f"| {slug} | failed | | | | {fmt(record.get('seconds'))} |")
            continue
        report = m.evaluate_case(record["profile"], labels[slug])
        lines.append(
            f"| {slug} | {fmt(report['contact_accuracy'])} "
            f"| {fmt(report['links']['f1'])} | {fmt(_case_entry_f1(report))} "
            f"| {'yes' if record['quality'].get('used_fallback') else 'no'} "
            f"| {fmt(record['seconds'])} |"
        )
    if summary["failed"]:
        lines += ["", f"Failed CVs: {', '.join(summary['failed'])}"]
    return "\n".join(lines) + "\n"


def _case_entry_f1(report: dict) -> float | None:
    values = [scores[2] for scores in report["entries"].values() if scores[2] is not None]
    return sum(values) / len(values) if values else None


def _entry_f1(summary: dict) -> float | None:
    values = [scores["f1"] for scores in summary["entries"].values() if scores["f1"] is not None]
    return sum(values) / len(values) if values else None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--model", default=settings.llm_model)
    parser.add_argument("--no-cache", action="store_true", help="always call the model")
    parser.add_argument("--only", nargs="*", help="slugs to run (default: all)")
    args = parser.parse_args(argv)

    settings.llm_model = args.model
    settings.llm_cache = not args.no_cache
    labels = json.loads((args.data / "labels.json").read_text(encoding="utf-8"))
    slugs = [slug for slug in sorted(labels) if not args.only or slug in args.only]
    args.out.mkdir(parents=True, exist_ok=True)

    run = {
        "name": args.out.name,
        "model": args.model,
        "cache": settings.llm_cache,
        "data": str(args.data),
    }
    records = []
    for slug in slugs:
        record = evaluate_cv(cv_path(args.data, slug))
        (args.out / f"{slug}.json").write_text(
            json.dumps(record, indent=2, default=str), encoding="utf-8"
        )
        records.append(record)
        status = record["error"] or (
            "fallback" if record["quality"].get("used_fallback") else "model"
        )
        print(
            f"{slug:<16} {record['seconds']:>6.2f}s  calls {record['model_calls']:>2}  {status}",
            flush=True,
        )

    summary = score(records, {slug: labels[slug] for slug in slugs})
    (args.out / "metrics.json").write_text(
        json.dumps({"run": run, **summary}, indent=2), encoding="utf-8"
    )
    (args.out / "metrics.md").write_text(
        render_markdown(run, summary, {slug: labels[slug] for slug in slugs}, records),
        encoding="utf-8",
    )
    print(f"Wrote {args.out / 'metrics.md'}")


if __name__ == "__main__":
    main()
