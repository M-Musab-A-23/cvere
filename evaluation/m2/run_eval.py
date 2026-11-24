"""M2 Rubric Evaluation Benchmark.

Evaluates the Dynamic Rubric Generator against a suite of 10 benchmark JDs
across 5 role domains, measuring:

  1. Requirement Coverage (Recall)   — did the rubric capture essential dimensions?
  2. Precision / Groundedness        — did it avoid hallucinated/irrelevant dimensions?
  3. Must-Have Accuracy              — are core requirements correctly flagged must_have?
  4. Anchor Observability Score      — do level descriptions cite concrete evidence?
  5. Missing Core Advisory Rate      — does it surface industry blind-spots?

Usage (no model needed — tests fallback path only by default):
    python -m evaluation.m2.run_eval

With the model (requires Ollama running):
    python -m evaluation.m2.run_eval --mode llm

Write results:
    python -m evaluation.m2.run_eval --out data/eval/m2_results
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

FIXTURE_DIR = Path(__file__).parent / "fixtures"
BENCHMARK_JDS = FIXTURE_DIR / "benchmark_jds.json"
GROUND_TRUTH = FIXTURE_DIR / "ground_truth.json"

# Vague adjective patterns that make anchors non-observable (penalty triggers)
_VAGUE_PATTERNS = re.compile(
    r"\b(good|excellent|strong|proficient|familiar|knowledge of|understanding of|experience with)\b",
    re.IGNORECASE,
)

# Observable evidence patterns that make anchors concrete (reward triggers)
_OBSERVABLE_PATTERNS = re.compile(
    r"\b(\d+\s*(years?|months?)|published|deployed|maintained|built|architected|"
    r"project|repository|pipeline|cluster|certification|conference|journal|course|"
    r"tests?|CI/CD|kubernetes|docker|terraform|aws|gcp|azure)\b",
    re.IGNORECASE,
)


@dataclass
class DimensionMetrics:
    jd_id: str
    domain: str
    # Coverage
    essential_found: int = 0
    essential_total: int = 0
    # Precision
    generated_total: int = 0
    grounded_count: int = 0
    # Must-have
    must_have_correct: int = 0
    must_have_total_gt: int = 0
    must_have_generated: int = 0
    # Anchor quality
    anchor_scores: list[float] = field(default_factory=list)
    # Dimension count
    dim_count: int = 0
    dim_count_ok: bool = True
    # Advisory
    has_missing_core_advisory: bool = False
    missing_core_expected: bool = False
    # Timing
    elapsed_seconds: float = 0.0
    error: Optional[str] = None


def score_anchor_observability(anchor_text: str) -> float:
    """Score 0-1 how observable an anchor description is.

    Penalises vague adjectives; rewards concrete evidence references.
    """
    if not anchor_text or len(anchor_text) < 10:
        return 0.0
    vague_hits = len(_VAGUE_PATTERNS.findall(anchor_text))
    observable_hits = len(_OBSERVABLE_PATTERNS.findall(anchor_text))
    score = 0.5  # neutral baseline
    score -= vague_hits * 0.15
    score += observable_hits * 0.1
    return max(0.0, min(1.0, score))


def _key_matches(generated_key: str, expected_keys: list[str]) -> bool:
    """Check if a generated dimension key semantically covers any expected key."""
    gen = generated_key.lower().replace("-", "_")
    for exp in expected_keys:
        exp = exp.lower().replace("-", "_")
        # Exact match
        if gen == exp:
            return True
        # Partial overlap of meaningful tokens (at least one shared token >= 4 chars)
        gen_tokens = set(t for t in gen.split("_") if len(t) >= 4)
        exp_tokens = set(t for t in exp.split("_") if len(t) >= 4)
        if gen_tokens & exp_tokens:
            return True
    return False


def evaluate_one(
    jd: dict,
    gt: dict,
    draft,
    elapsed: float,
) -> DimensionMetrics:
    """Evaluate a generated RubricDraft against ground truth for one JD."""
    metrics = DimensionMetrics(jd_id=jd["id"], domain=jd["domain"])
    metrics.elapsed_seconds = elapsed

    essential = gt.get("essential_dimensions", [])
    preferred = gt.get("preferred_dimensions", [])
    all_expected = essential + preferred
    must_have_gt = gt.get("must_have_keys", [])
    min_dims = gt.get("min_dimensions", 3)
    max_dims = gt.get("max_dimensions", 8)

    generated_dims = draft.dimensions
    generated_keys = [d.key for d in generated_dims]

    # --- 1. Requirement Coverage (Recall on essential) ---
    metrics.essential_total = len(essential)
    for exp_key in essential:
        if any(_key_matches(gk, [exp_key]) for gk in generated_keys):
            metrics.essential_found += 1

    # --- 2. Precision / Groundedness ---
    metrics.generated_total = len(generated_dims)
    for gk in generated_keys:
        if _key_matches(gk, all_expected):
            metrics.grounded_count += 1

    # --- 3. Must-Have Accuracy ---
    metrics.must_have_total_gt = len(must_have_gt)
    metrics.must_have_generated = sum(1 for d in generated_dims if d.must_have)
    for mh_key in must_have_gt:
        for d in generated_dims:
            if _key_matches(d.key, [mh_key]) and d.must_have:
                metrics.must_have_correct += 1
                break

    # --- 4. Anchor Observability ---
    for dim in generated_dims:
        for anchor in dim.anchors:
            metrics.anchor_scores.append(score_anchor_observability(anchor.description))

    # --- 5. Dimension Count Validity ---
    metrics.dim_count = len(generated_dims)
    metrics.dim_count_ok = min_dims <= metrics.dim_count <= max_dims

    # --- 6. Missing Core Advisory ---
    all_notes = " ".join(draft.notes + draft.warnings)
    metrics.has_missing_core_advisory = "Advisory" in all_notes
    # Expect an advisory when taxonomy detected significant omissions
    metrics.missing_core_expected = True  # always a valid signal if detected

    return metrics


def compute_aggregate(all_metrics: list[DimensionMetrics]) -> dict:
    valid = [m for m in all_metrics if m.error is None]
    if not valid:
        return {}

    recall_values = [
        m.essential_found / m.essential_total if m.essential_total > 0 else 0.0
        for m in valid
    ]
    precision_values = [
        m.grounded_count / m.generated_total if m.generated_total > 0 else 0.0
        for m in valid
    ]
    mh_precision = [
        m.must_have_correct / m.must_have_generated if m.must_have_generated > 0 else 0.0
        for m in valid
    ]
    mh_recall = [
        m.must_have_correct / m.must_have_total_gt if m.must_have_total_gt > 0 else 0.0
        for m in valid
    ]
    anchor_scores_flat = [s for m in valid for s in m.anchor_scores]
    avg_anchor = sum(anchor_scores_flat) / len(anchor_scores_flat) if anchor_scores_flat else 0.0

    def avg(lst):
        return round(sum(lst) / len(lst), 4) if lst else 0.0

    return {
        "n_jds": len(valid),
        "n_errors": len(all_metrics) - len(valid),
        "coverage_recall": avg(recall_values),
        "precision_groundedness": avg(precision_values),
        "f1_coverage_precision": round(
            2 * avg(recall_values) * avg(precision_values)
            / (avg(recall_values) + avg(precision_values) + 1e-9),
            4,
        ),
        "must_have_precision": avg(mh_precision),
        "must_have_recall": avg(mh_recall),
        "must_have_f1": round(
            2 * avg(mh_precision) * avg(mh_recall)
            / (avg(mh_precision) + avg(mh_recall) + 1e-9),
            4,
        ),
        "anchor_observability": round(avg_anchor, 4),
        "dim_count_valid_pct": round(sum(1 for m in valid if m.dim_count_ok) / len(valid), 4),
        "avg_elapsed_seconds": avg([m.elapsed_seconds for m in valid]),
        "by_domain": _by_domain(valid),
    }


def _by_domain(metrics: list[DimensionMetrics]) -> dict:
    domains: dict[str, list] = {}
    for m in metrics:
        domains.setdefault(m.domain, []).append(m)
    result = {}
    for domain, group in domains.items():
        recalls = [
            g.essential_found / g.essential_total if g.essential_total > 0 else 0.0
            for g in group
        ]
        result[domain] = {
            "n": len(group),
            "coverage_recall": round(sum(recalls) / len(recalls), 4),
        }
    return result


def render_markdown(agg: dict, all_metrics: list[DimensionMetrics], mode: str) -> str:
    lines = [
        "# M2 Rubric Evaluation Results",
        "",
        f"**Mode:** `{mode}`  |  **JDs evaluated:** {agg.get('n_jds', 0)}  |  **Errors:** {agg.get('n_errors', 0)}",
        "",
        "## Aggregate Metrics",
        "",
        "| Metric | Score |",
        "|---|---|",
        f"| Coverage Recall (Essential Dimensions) | {agg.get('coverage_recall', 0):.1%} |",
        f"| Precision / Groundedness | {agg.get('precision_groundedness', 0):.1%} |",
        f"| Coverage-Precision F1 | {agg.get('f1_coverage_precision', 0):.1%} |",
        f"| Must-Have Precision | {agg.get('must_have_precision', 0):.1%} |",
        f"| Must-Have Recall | {agg.get('must_have_recall', 0):.1%} |",
        f"| Must-Have F1 | {agg.get('must_have_f1', 0):.1%} |",
        f"| Anchor Observability Score | {agg.get('anchor_observability', 0):.3f} |",
        f"| Dimension Count Valid % | {agg.get('dim_count_valid_pct', 0):.1%} |",
        f"| Avg Generation Time (s) | {agg.get('avg_elapsed_seconds', 0):.2f} |",
        "",
        "## By Domain",
        "",
        "| Domain | N | Coverage Recall |",
        "|---|---|---|",
    ]
    for domain, stats in agg.get("by_domain", {}).items():
        lines.append(f"| {domain} | {stats['n']} | {stats['coverage_recall']:.1%} |")

    lines += [
        "",
        "## Per-JD Detail",
        "",
        "| JD ID | Domain | Dims | Coverage | Precision | MH Correct | Anchor Obs | Time(s) | Error |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for m in all_metrics:
        recall = f"{m.essential_found}/{m.essential_total}" if m.essential_total else "N/A"
        precision = f"{m.grounded_count}/{m.generated_total}" if m.generated_total else "N/A"
        mh = f"{m.must_have_correct}/{m.must_have_total_gt}"
        anchor = f"{sum(m.anchor_scores)/len(m.anchor_scores):.3f}" if m.anchor_scores else "N/A"
        err = m.error or ""
        lines.append(
            f"| {m.jd_id} | {m.domain} | {m.dim_count} | {recall} | {precision} | {mh} | {anchor} | {m.elapsed_seconds:.1f} | {err} |"
        )

    lines += ["", "---", "", "_Generated by `evaluation/m2/run_eval.py`_"]
    return "\n".join(lines)


def run(mode: str = "fallback", out_dir: Optional[Path] = None) -> dict:
    """Run the M2 benchmark. mode='fallback' or 'llm'."""
    jds = json.loads(BENCHMARK_JDS.read_text(encoding="utf-8"))
    gt_map = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))

    # Import rubric generator — fallback path avoids needing Ollama
    if mode == "fallback":
        from agents.rubric.fallback import fallback_rubric as _gen

        def generate(jd):
            return _gen(jd["title"], jd["description"], jd.get("requirements", ""))
    else:
        from agents.rubric.generate import generate_rubric as _gen  # noqa: F811

        def generate(jd):
            return _gen(jd["title"], jd["description"], jd.get("requirements", ""))

    all_metrics: list[DimensionMetrics] = []

    for jd in jds:
        jd_id = jd["id"]
        gt = gt_map.get(jd_id)
        if gt is None:
            print(f"[WARN] No ground truth for {jd_id}, skipping.")
            continue

        print(f"  Evaluating {jd_id} ({jd['domain']}) ...", end="", flush=True)
        t0 = time.perf_counter()
        try:
            draft = generate(jd)
            elapsed = time.perf_counter() - t0
            m = evaluate_one(jd, gt, draft, elapsed)
        except Exception as exc:
            elapsed = time.perf_counter() - t0
            m = DimensionMetrics(jd_id=jd_id, domain=jd["domain"])
            m.elapsed_seconds = elapsed
            m.error = str(exc)
        all_metrics.append(m)
        status = "ERROR" if m.error else f"recall={m.essential_found}/{m.essential_total}"
        print(f" {status} [{elapsed:.1f}s]")

    agg = compute_aggregate(all_metrics)

    if out_dir:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "metrics.json").write_text(json.dumps(agg, indent=2), encoding="utf-8")
        (out_dir / "per_jd.json").write_text(
            json.dumps(
                [
                    {
                        "jd_id": m.jd_id,
                        "domain": m.domain,
                        "dim_count": m.dim_count,
                        "essential_found": m.essential_found,
                        "essential_total": m.essential_total,
                        "grounded_count": m.grounded_count,
                        "generated_total": m.generated_total,
                        "must_have_correct": m.must_have_correct,
                        "must_have_total_gt": m.must_have_total_gt,
                        "avg_anchor_score": (
                            round(sum(m.anchor_scores) / len(m.anchor_scores), 4)
                            if m.anchor_scores
                            else None
                        ),
                        "elapsed_seconds": round(m.elapsed_seconds, 2),
                        "error": m.error,
                    }
                    for m in all_metrics
                ],
                indent=2,
            ),
            encoding="utf-8",
        )
        md = render_markdown(agg, all_metrics, mode)
        (out_dir / "metrics.md").write_text(md, encoding="utf-8")
        print(f"\n[M2] Results written to {out_dir}/")

    return agg


def main():
    parser = argparse.ArgumentParser(
        description="M2 Rubric Evaluation Benchmark",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--mode",
        choices=["fallback", "llm"],
        default="fallback",
        help="'fallback' tests the data-driven fallback (no Ollama needed); "
             "'llm' tests the full generate_rubric pipeline (requires Ollama).",
    )
    parser.add_argument(
        "--out",
        metavar="DIR",
        default=None,
        help="Directory to write metrics.json, per_jd.json and metrics.md.",
    )
    args = parser.parse_args()

    print(f"\n[M2] Running rubric evaluation benchmark (mode={args.mode}) ...")
    out_dir = Path(args.out) if args.out else None
    agg = run(mode=args.mode, out_dir=out_dir)

    print("\n[M2] Aggregate Results:")
    print(f"  Coverage Recall      : {agg.get('coverage_recall', 0):.1%}")
    print(f"  Precision            : {agg.get('precision_groundedness', 0):.1%}")
    print(f"  F1 (Cov + Prec)      : {agg.get('f1_coverage_precision', 0):.1%}")
    print(f"  Must-Have F1         : {agg.get('must_have_f1', 0):.1%}")
    print(f"  Anchor Observability : {agg.get('anchor_observability', 0):.3f}")
    print(f"  Dim Count Valid      : {agg.get('dim_count_valid_pct', 0):.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
