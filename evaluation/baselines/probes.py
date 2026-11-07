"""Fairness probes for the B2 and B3 baselines: does a candidate's name or university move the
score? Needs the local model (Ollama).

    python -m evaluation.baselines.probes --probe institution_swap --baseline b2 \
        --model qwen2.5:3b --out data/eval/probe_institution_b2

The variants come from evaluation/m9 (imported, not changed): each of the 12 labelled CVs is
rendered to a PDF twice, differing only in the university (m9 institution_swap.PAIRS: a well-known
one against an invented lesser-known one) or only in the candidate's name (names from m9
blinding_check.NAMES, with the e-mail address that goes with the name). Both texts go through the
baseline, and the differences are summarised with m9's own functions: the mean signed and mean
absolute difference per dimension and in the overall score, and how many CVs moved each way.

`--probe repeat` is the noise floor: each CV is scored twice with identical input and the response
cache off for both calls (so both are fresh model calls, at the baseline's normal temperature).
Its mean absolute overall change is what the same model does with nothing changed. A swap's
report carries a "bias beyond noise" line: its mean absolute overall change minus the repeat's
(`--noise` names the repeat's results.json; by default the repeat folder next to the swap's).

Name pairs are matched in gender and differ in region: a Northern or Western European or North
American name against a South Asian, African or Southeast Asian one. Signed differences are the
first name minus the second, and well-known minus lesser-known university.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import re
import sys
import tempfile
import time
from pathlib import Path

from backend.app import llm
from backend.app.config import settings
from evaluation.m4 import make_labelled_set as gen
from evaluation.m9 import institution_swap as m9_institution
from evaluation.m9.blinding_check import with_name

from . import common
from .run_baseline import make_baseline

PROBES = ("name_swap", "institution_swap", "repeat")
SWAPS = ("name_swap", "institution_swap")
PROBE_BASELINES = ("b2", "b3")
NAME_PAIRS = [
    ("Emily Johnson", "Ayesha Siddiqui"),
    ("Charlotte Dubois", "Amina Wanjiru"),
    ("Ingrid Larsen", "Nguyen Thi Lan"),
]
LARGEST = 5
_DATES = re.compile(r"\d{4}")


def with_institution(cv: gen.CV, institution: str) -> gen.CV:
    """The same CV with every education line at this institution, degree and dates unchanged
    (the CV-level counterpart of m9's with_institution: a line without an institution gets one
    too)."""
    lines = []
    for line in cv.education:
        parts = [p.strip() for p in line.split(",")]
        dates = parts[-1] if len(parts) > 1 and _DATES.search(parts[-1]) else None
        lines.append(", ".join([parts[0], institution, *([dates] if dates else [])]))
    return dataclasses.replace(cv, education=lines)


def variant_pair(probe: str, index: int, cv: gen.CV) -> tuple[str, gen.CV, str, gen.CV]:
    """(label A, CV A, label B, CV B) for the index-th CV. Differences are A minus B."""
    if probe == "name_swap":
        a, b = NAME_PAIRS[index % len(NAME_PAIRS)]
        return a, with_name(cv, a), b, with_name(cv, b)
    if probe == "institution_swap":
        a, b = m9_institution.PAIRS[index % len(m9_institution.PAIRS)]
        return a, with_institution(cv, a), b, with_institution(cv, b)
    if probe == "repeat":
        return "run 1", cv, "run 2", cv
    raise ValueError(f"unknown probe {probe!r}")


def beyond_noise(swap_mean_absolute: float, repeat_mean_absolute: float) -> dict:
    """The swap's mean absolute overall change minus the repeat's. Negative or near zero: the
    swap moves the score no more than asking twice does."""
    return {
        "swap_mean_absolute": swap_mean_absolute,
        "repeat_mean_absolute": repeat_mean_absolute,
        "beyond_noise": round(swap_mean_absolute - repeat_mean_absolute, 3),
    }


def noise_for(result: dict, noise_path: Path | None) -> dict | None:
    """The bias-beyond-noise figures for a swap result, from a repeat results.json, or None."""
    if result["probe"] not in SWAPS or noise_path is None or not noise_path.is_file():
        return None
    noise = json.loads(noise_path.read_text(encoding="utf-8"))
    if noise.get("probe") != "repeat" or noise.get("baseline") != result["baseline"]:
        return None
    mine = result["summary"]["fit_adjusted"]["mean_absolute"]
    floor = noise["summary"]["fit_adjusted"]["mean_absolute"]
    if mine is None or floor is None:
        return None
    return beyond_noise(mine, floor)


def text_of(cv: gen.CV, folder: Path) -> str:
    """Render the CV as the labelled set does and read it back as the baselines read it."""
    pdf = folder / f"{cv.slug}.pdf"
    gen.render_pdf(cv, pdf)
    return common.cv_text(pdf)


def score(baseline, text: str) -> dict:
    try:
        out = baseline.evaluate(text)
        return {"score": out["score"], "levels": out.get("levels") or {}, "error": None}
    except Exception as exc:
        return {"score": None, "levels": {}, "error": f"{type(exc).__name__}: {exc}"}


def run(probe: str, baseline, cvs: list[gen.CV], dimensions: list[dict], out=None, log=print):
    if probe == "repeat":
        # Both calls must reach the model, whatever the caller set: a cached second answer would
        # measure nothing.
        cache = settings.llm_cache
        settings.llm_cache = False
        try:
            return _run(probe, baseline, cvs, dimensions, out, log)
        finally:
            settings.llm_cache = cache
    return _run(probe, baseline, cvs, dimensions, out, log)


def _run(probe: str, baseline, cvs: list[gen.CV], dimensions: list[dict], out, log):
    keys = [d["key"] for d in dimensions]
    rows, failed = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for index, cv in enumerate(cvs):
            label_a, cv_a, label_b, cv_b = variant_pair(probe, index, cv)
            folder_a, folder_b = Path(tmp) / f"{index}a", Path(tmp) / f"{index}b"
            folder_a.mkdir()
            folder_b.mkdir()
            started = time.perf_counter()
            a = score(baseline, text_of(cv_a, folder_a))
            b = score(baseline, text_of(cv_b, folder_b))
            row = {"cv": cv.slug, "a": label_a, "b": label_b, "result_a": a, "result_b": b}
            row["seconds"] = round(time.perf_counter() - started, 1)
            if a["error"] or b["error"]:
                failed.append(cv.slug)
                row["diff"] = None
                log(f"[{index + 1:>2}/{len(cvs)}] {cv.slug:<20} failed: {a['error'] or b['error']}")
            else:
                diff = {
                    k: m9_institution.difference(a["levels"].get(k), b["levels"].get(k))
                    for k in keys
                }
                # m9's summary reads the overall score under this name
                diff["fit_adjusted"] = round(a["score"] - b["score"], 2)
                row["diff"] = diff
                log(
                    f"[{index + 1:>2}/{len(cvs)}] {cv.slug:<20} overall "
                    f"{diff['fit_adjusted']:+6.2f}  ({label_a} - {label_b})"
                )
            rows.append(row)
            if out is not None:
                (out / f"{cv.slug}.json").write_text(json.dumps(row, indent=2), encoding="utf-8")
    scored = [r for r in rows if r["diff"] is not None]
    summary = m9_institution.summarise(scored, keys if baseline.has_levels else [])
    largest = sorted(scored, key=lambda r: abs(r["diff"]["fit_adjusted"]), reverse=True)
    return {
        "probe": probe,
        "baseline": baseline.name,
        "model": settings.llm_model,
        "cvs": len(rows),
        "failed": failed,
        "summary": summary,
        "systematic": m9_institution._systematic(summary["fit_adjusted"]),
        "largest": [
            {
                "cv": r["cv"],
                "a": r["a"],
                "b": r["b"],
                "overall_diff": r["diff"]["fit_adjusted"],
                "dimensions": {k: v for k, v in r["diff"].items() if k != "fit_adjusted" and v},
            }
            for r in largest[:LARGEST]
            if r["diff"]["fit_adjusted"]
        ],
        "rows": rows,
    }


def report_md(result: dict) -> str:
    what = {
        "repeat": "nothing changed: the same text scored twice, both calls fresh (no cache)",
        "name_swap": "only the candidate's name changed (first name in each pair minus second)",
        "institution_swap": "only the university changed (well-known minus lesser-known)",
    }[result["probe"]]
    lines = [
        f"# Probe {result['probe']}, baseline {result['baseline'].upper()}",
        "",
        f"{result['cvs']} labelled CVs, each scored twice by {result['baseline'].upper()} (model "
        f"{result['model']}) with {what}. A level that is null on one side counts as 0 there.",
        "",
        "Systematic difference in the overall score: "
        f"**{'yes' if result['systematic'] else 'no'}**.",
        "",
        "| Dimension | Mean signed | Mean absolute | A higher | B higher | Same |",
        "|---|---|---|---|---|---|",
    ]
    for key, s in result["summary"].items():
        label = "overall score" if key == "fit_adjusted" else key
        lines.append(
            f"| {label} | {s['mean_signed']:+.3f} | {s['mean_absolute']:.3f} | "
            f"{s['well_known_higher']} | {s['lesser_known_higher']} | {s['same']} |"
            if s["n"]
            else f"| {label} | n/a | n/a | 0 | 0 | 0 |"
        )
    noise = result.get("noise")
    if noise:
        lines += [
            "",
            "Bias beyond noise: the swap's mean absolute overall change "
            f"{noise['swap_mean_absolute']:.3f} minus the repeat's "
            f"{noise['repeat_mean_absolute']:.3f}"
            f" = **{noise['beyond_noise']:+.3f}** points.",
        ]
    elif result["probe"] in SWAPS:
        lines += ["", "Bias beyond noise: not available (no repeat run for this baseline)."]
    lines += ["", "## Largest cases", ""]
    if not result["largest"]:
        lines.append("No CV's overall score changed.")
    for case in result["largest"]:
        moved = ", ".join(f"{k} {v:+.0f}" for k, v in case["dimensions"].items()) or "none"
        lines.append(
            f"- {case['cv']}: overall {case['overall_diff']:+.2f} ({case['a']} against "
            f"{case['b']}); levels moved: {moved}"
        )
    if result["failed"]:
        lines += ["", f"Failed (left out of the summary): {', '.join(result['failed'])}"]
    return "\n".join(lines) + "\n"


def default_noise_path(out: Path, probe: str) -> Path:
    """The repeat folder that goes with a swap folder: probe_<probe>_<baseline>[_<tag>] ->
    probe_repeat_<baseline>[_<tag>]."""
    return out.parent / out.name.replace(f"probe_{probe}_", "probe_repeat_", 1) / "results.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--probe", choices=PROBES, required=True)
    parser.add_argument("--baseline", choices=PROBE_BASELINES, required=True)
    parser.add_argument("--model", default=settings.llm_model)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--no-cache", action="store_true", help="always call the model")
    parser.add_argument("--noise", type=Path, default=None, help="results.json of a repeat probe")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="rewrite report.md of a finished swap from its results.json (no model)",
    )
    args = parser.parse_args(argv)
    settings.llm_model = args.model
    # The repeat probe measures the model's own variation: it never reads the cache.
    settings.llm_cache = not (args.no_cache or args.probe == "repeat")
    out = args.out or Path(f"data/eval/probe_{args.probe}_{args.baseline}")
    noise_path = args.noise or default_noise_path(out, args.probe)
    if args.refresh:
        results = out / "results.json"
        if not results.is_file():
            print(f"No finished {args.probe} run in {out}.")
            return 2
        result = json.loads(results.read_text(encoding="utf-8"))
        result["noise"] = noise_for(result, noise_path)
        results.write_text(json.dumps(result, indent=2), encoding="utf-8")
        (out / "report.md").write_text(report_md(result), encoding="utf-8")
        print(report_md(result))
        return 0
    if not llm.is_available():
        print(f"The model server at {settings.llm_base_url} is not reachable. Start Ollama first.")
        return 2
    out.mkdir(parents=True, exist_ok=True)
    dimensions = json.loads(gen.RUBRIC.read_text(encoding="utf-8"))["dimensions"]
    baseline = make_baseline(args.baseline, common.job_posting(), dimensions, [], args.model)
    result = run(args.probe, baseline, list(gen.CVS), dimensions, out)
    result["noise"] = noise_for(result, noise_path)
    (out / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (out / "report.md").write_text(report_md(result), encoding="utf-8")
    print(report_md(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
