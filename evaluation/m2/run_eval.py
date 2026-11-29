"""M2 Rubric Evaluation Benchmark.

Evaluates the Dynamic Rubric Generator against a suite of 10 benchmark JDs
across 5 role domains, measuring:

  1. Requirement Coverage (Recall)   — did the rubric capture essential dimensions?
  2. Precision / Groundedness        — did it avoid hallucinated/irrelevant dimensions?
  3. Must-Have F1                    — are core requirements correctly flagged must_have?
  4. Evidence-Source Alignment       — do dimensions capture mandatory evidence sources?
  5. Anchor Observability Score      — do level descriptions cite concrete evidence?
  6. Structural & Fairness Checks    — 3-8 dims, weight balance, soft-skill & EEO compliance.
  7. LLM Success Rate                — share of rubrics produced with source == "llm".

Usage (no model needed — tests fallback path only by default):
    python -m evaluation.m2.run_eval
    python -m evaluation.m2.run_eval --mode fallback --out data/eval/m2_fallback

With the model (requires Ollama running):
    python -m evaluation.m2.run_eval --mode llm --limit 5 --out data/eval/m2_llm
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from agents import llm as agents_llm
from agents.llm import get_config, make_ollama_callable
from agents.rubric.fallback import fallback_rubric
from agents.rubric.generate import apply_lint, generate_rubric
from agents.rubric.lint import lint_posting
from agents.rubric.receiver import receive_job_description
from evaluation.m2.onet_esco_standards import (
    dimension_matches_competency,
    evaluate_rubric_quality,
    find_matched_competencies,
    is_dimension_grounded,
)
from evaluation.m2.onet_esco_standards import (
    score_anchor_observability as score_anchor_observability,
)

FIXTURE_DIR = Path(__file__).parent / "fixtures"
BENCHMARK_JDS = FIXTURE_DIR / "benchmark_jds.json"
GROUND_TRUTH = FIXTURE_DIR / "ground_truth.json"


@dataclass
class DimensionMetrics:
    jd_id: str
    domain: str
    source: str = ""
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
    # Evidence sources
    evidence_sources_expected: list[str] = field(default_factory=list)
    evidence_sources_present: list[str] = field(default_factory=list)
    evidence_source_aligned: bool = False
    evidence_source_recall: float = 0.0
    # Anchor quality
    anchor_scores: list[float] = field(default_factory=list)
    # Dimension count & weights
    dim_count: int = 0
    dim_count_ok: bool = True
    gt_dim_count_ok: bool = True
    weight_sum: float = 0.0
    weight_sum_ok: bool = True
    max_weight: float = 0.0
    weight_balanced: bool = True
    must_have_cap_ok: bool = True
    # Fairness / soft-skill
    soft_skill_must_have_violations: int = 0
    fairness_warnings: list[str] = field(default_factory=list)
    posting_warnings: list[str] = field(default_factory=list)
    eeo_false_positive: bool = False
    # Advisory
    has_missing_core_advisory: bool = False
    missing_core_expected: bool = False
    # Timing
    elapsed_seconds: float = 0.0
    error: str | None = None


def evaluate_one(
    jd: dict,
    gt: dict,
    draft,
    elapsed: float,
    *,
    raw_posting_warnings: list[str] | None = None,
) -> DimensionMetrics:
    """Evaluate a generated RubricDraft against ground truth for one JD."""
    metrics = DimensionMetrics(jd_id=jd["id"], domain=jd["domain"])
    metrics.elapsed_seconds = elapsed

    essential = gt.get("essential_dimensions", [])
    preferred = gt.get("preferred_dimensions", [])
    all_expected = essential + preferred
    must_have_gt = gt.get("must_have_keys", [])
    mandatory_sources = gt.get("mandatory_evidence_sources", [])
    min_dims = gt.get("min_dimensions", 3)
    max_dims = gt.get("max_dimensions", 8)

    full_jd_text = "\n".join(
        part
        for part in (jd.get("title", ""), jd.get("description", ""), jd.get("requirements", ""))
        if part
    )

    generated_dims = draft.dimensions
    quality = evaluate_rubric_quality(
        draft,
        expected_sources=mandatory_sources,
        raw_posting_warnings=raw_posting_warnings,
    )

    # --- 1. Requirement Coverage (Semantic Recall on essential) ---
    metrics.essential_total = len(essential)
    matched_essential = find_matched_competencies(draft, essential)
    metrics.essential_found = len(matched_essential)

    # --- 2. Precision / Groundedness ---
    metrics.generated_total = len(generated_dims)
    metrics.grounded_count = sum(
        1
        for dim in generated_dims
        if is_dimension_grounded(dim, all_expected, jd_text=full_jd_text)
    )

    # --- 3. Must-Have Accuracy ---
    metrics.must_have_total_gt = len(must_have_gt)
    metrics.must_have_generated = quality["must_have_count"]
    for mh_key in must_have_gt:
        for dim in generated_dims:
            if dim.must_have and dimension_matches_competency(dim, mh_key):
                metrics.must_have_correct += 1
                break

    # --- 4. Evidence Source Alignment ---
    metrics.evidence_sources_expected = list(mandatory_sources)
    metrics.evidence_sources_present = quality["evidence_sources_present"]
    metrics.evidence_source_aligned = quality["evidence_source_aligned"]
    metrics.evidence_source_recall = quality["evidence_source_recall"]

    # --- 5. Anchor Observability & Quality ---
    metrics.anchor_scores = quality["anchor_scores"]
    metrics.source = quality["source"]
    metrics.dim_count = quality["dim_count"]
    metrics.dim_count_ok = quality["dim_count_valid"]
    metrics.gt_dim_count_ok = min_dims <= metrics.dim_count <= max_dims
    metrics.weight_sum = quality["weight_sum"]
    metrics.weight_sum_ok = quality["weight_sum_ok"]
    metrics.max_weight = quality["max_weight"]
    metrics.weight_balanced = quality["weight_balanced"]
    metrics.must_have_cap_ok = quality["must_have_cap_ok"]
    metrics.soft_skill_must_have_violations = quality["soft_skill_must_have_violations"]
    metrics.fairness_warnings = quality["fairness_warnings"]
    metrics.posting_warnings = quality["posting_warnings"]
    metrics.eeo_false_positive = quality["eeo_false_positive"]

    # --- 6. Missing Core Advisory ---
    all_notes = " ".join(draft.notes + draft.warnings)
    metrics.has_missing_core_advisory = "Advisory" in all_notes
    metrics.missing_core_expected = True

    return metrics


def _md_cell(value: object) -> str:
    text = " ".join(str(value or "").split())
    return text.replace("|", r"\|")


def compute_aggregate(
    all_metrics: list[DimensionMetrics],
    *,
    mode: str = "fallback",
    model: str | None = None,
    base_url: str | None = None,
) -> dict:
    valid = [m for m in all_metrics if m.error is None]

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

    def avg(lst: list[float]) -> float:
        return round(sum(lst) / len(lst), 4) if lst else 0.0

    cov_r = avg(recall_values)
    prec = avg(precision_values)
    mh_p = avg(mh_precision)
    mh_r = avg(mh_recall)
    n_valid = len(valid)

    summary = {
        "mode": mode,
        "model": (model or get_config().model) if mode == "llm" else "deterministic_fallback",
        "n_jds": n_valid,
        "n_errors": len(all_metrics) - n_valid,
        "coverage_recall": cov_r,
        "precision_groundedness": prec,
        "f1_coverage_precision": (
            round(2 * cov_r * prec / (cov_r + prec + 1e-9), 4) if (cov_r + prec) else 0.0
        ),
        "must_have_precision": mh_p,
        "must_have_recall": mh_r,
        "must_have_f1": (
            round(2 * mh_p * mh_r / (mh_p + mh_r + 1e-9), 4) if (mh_p + mh_r) else 0.0
        ),
        "evidence_source_alignment_rate": (
            round(sum(1 for m in valid if m.evidence_source_aligned) / n_valid, 4)
            if n_valid
            else 0.0
        ),
        "evidence_source_recall": avg([m.evidence_source_recall for m in valid]),
        "anchor_observability": round(avg_anchor, 4),
        "dim_count_valid_pct": (
            round(sum(1 for m in valid if m.dim_count_ok) / n_valid, 4) if n_valid else 0.0
        ),
        "gt_dim_count_valid_pct": (
            round(sum(1 for m in valid if m.gt_dim_count_ok) / n_valid, 4) if n_valid else 0.0
        ),
        "weight_sum_valid_pct": (
            round(sum(1 for m in valid if m.weight_sum_ok) / n_valid, 4) if n_valid else 0.0
        ),
        "weight_balanced_pct": (
            round(sum(1 for m in valid if m.weight_balanced) / n_valid, 4) if n_valid else 0.0
        ),
        "must_have_cap_valid_pct": (
            round(sum(1 for m in valid if m.must_have_cap_ok) / n_valid, 4) if n_valid else 0.0
        ),
        "soft_skill_must_have_violations": sum(
            m.soft_skill_must_have_violations for m in valid
        ),
        "soft_skill_must_have_violation_rate": (
            round(sum(1 for m in valid if m.soft_skill_must_have_violations > 0) / n_valid, 4)
            if n_valid
            else 0.0
        ),
        "eeo_false_positive_rate": (
            round(sum(1 for m in valid if m.eeo_false_positive) / n_valid, 4) if n_valid else 0.0
        ),
        "rubric_fairness_warning_rate": (
            round(sum(1 for m in valid if m.fairness_warnings) / n_valid, 4) if n_valid else 0.0
        ),
        "posting_eeo_warning_rate": (
            round(sum(1 for m in valid if m.posting_warnings) / n_valid, 4) if n_valid else 0.0
        ),
        "llm_success_count": sum(1 for m in valid if m.source == "llm"),
        "llm_success_rate": (
            round(sum(1 for m in valid if m.source == "llm") / n_valid, 4) if n_valid else 0.0
        ),
        "avg_elapsed_seconds": avg([m.elapsed_seconds for m in valid]),
        "by_domain": _by_domain(valid),
    }
    if base_url and mode == "llm":
        summary["base_url"] = base_url
    return summary


def _by_domain(metrics: list[DimensionMetrics]) -> dict:
    domains: dict[str, list[DimensionMetrics]] = {}
    for m in metrics:
        domains.setdefault(m.domain, []).append(m)
    result = {}
    for domain, group in domains.items():
        recalls = [
            g.essential_found / g.essential_total if g.essential_total > 0 else 0.0
            for g in group
        ]
        precisions = [
            g.grounded_count / g.generated_total if g.generated_total > 0 else 0.0
            for g in group
        ]
        result[domain] = {
            "n": len(group),
            "coverage_recall": round(sum(recalls) / len(recalls), 4),
            "precision_groundedness": round(sum(precisions) / len(precisions), 4),
            "llm_success_rate": round(
                sum(1 for g in group if g.source == "llm") / len(group), 4
            ),
        }
    return result


def render_markdown(agg: dict, all_metrics: list[DimensionMetrics], mode: str) -> str:
    n_jds = agg.get("n_jds", 0)
    n_err = agg.get("n_errors", 0)
    model_name = agg.get("model", "deterministic_fallback")
    lines = [
        "# M2 Rubric Evaluation Results",
        "",
        (
            f"**Mode:** `{mode}`  |  **Model:** `{model_name}`  |  "
            f"**JDs evaluated:** {n_jds}  |  **Errors:** {n_err}"
        ),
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
        f"| Evidence-Source Alignment Rate | {agg.get('evidence_source_alignment_rate', 0):.1%} |",
        f"| Anchor Observability Score | {agg.get('anchor_observability', 0):.3f} |",
        f"| Dimension Count Valid % (3-8) | {agg.get('dim_count_valid_pct', 0):.1%} |",
        f"| GT Dimension Range Valid % | {agg.get('gt_dim_count_valid_pct', 0):.1%} |",
        f"| Weight Sum Valid % | {agg.get('weight_sum_valid_pct', 0):.1%} |",
        f"| Weight Balanced % (<= 0.4) | {agg.get('weight_balanced_pct', 0):.1%} |",
        f"| Soft-Skill Must-Have Violations | {agg.get('soft_skill_must_have_violations', 0)} |",
        f"| EEO False-Positive Rate | {agg.get('eeo_false_positive_rate', 0):.1%} |",
        f"| LLM Success Rate (`source == 'llm'`) | {agg.get('llm_success_rate', 0):.1%} |",
        f"| Avg Generation Time (s) | {agg.get('avg_elapsed_seconds', 0):.2f} |",
        "",
        "## By Domain",
        "",
        "| Domain | N | Coverage Recall | Precision | LLM % |",
        "|---|---:|---:|---:|---:|",
    ]
    for domain, stats in agg.get("by_domain", {}).items():
        lines.append(
            f"| {_md_cell(domain)} | {stats['n']} | {stats['coverage_recall']:.1%} | "
            f"{stats.get('precision_groundedness', 0):.1%} | "
            f"{stats.get('llm_success_rate', 0):.1%} |"
        )

    lines += [
        "",
        "## Per-JD Detail",
        "",
        (
            "| JD ID | Domain | Src | Dims | Coverage | Precision | "
            "MH | Evid | Obs | Time(s) | Error |"
        ),
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for m in all_metrics:
        recall = f"{m.essential_found}/{m.essential_total}" if m.essential_total else "N/A"
        precision = f"{m.grounded_count}/{m.generated_total}" if m.generated_total else "N/A"
        mh = f"{m.must_have_correct}/{m.must_have_total_gt}"
        evid = "yes" if m.evidence_source_aligned else "no"
        anchor = f"{sum(m.anchor_scores)/len(m.anchor_scores):.3f}" if m.anchor_scores else "N/A"
        err = _md_cell(m.error)
        lines.append(
            f"| {_md_cell(m.jd_id)} | {_md_cell(m.domain)} | "
            f"{_md_cell(m.source or 'err')} | {m.dim_count} | "
            f"{recall} | {precision} | {mh} | {evid} | {anchor} | "
            f"{m.elapsed_seconds:.1f} | {err} |"
        )

    lines += ["", "---", "", "_Generated by `evaluation/m2/run_eval.py`_"]
    return "\n".join(lines)


def run(
    mode: str = "fallback",
    out_dir: Path | None = None,
    *,
    limit: int | None = None,
    jd_ids: list[str] | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> dict:
    """Run the M2 benchmark. mode='fallback' or 'llm'."""
    jds = json.loads(BENCHMARK_JDS.read_text(encoding="utf-8"))
    gt_map = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))

    if jd_ids is not None:
        if not jd_ids:
            raise ValueError("jd_ids must not be empty when provided")
        wanted = set(jd_ids)
        jds = [jd for jd in jds if jd["id"] in wanted]
        if not jds:
            raise ValueError(f"No benchmark JDs matched --jd-ids: {jd_ids}")
    if limit is not None:
        if limit < 0:
            raise ValueError(f"limit must be non-negative, got {limit}")
        jds = jds[:limit]

    cfg = get_config()
    resolved_model = model or cfg.model
    resolved_url = (base_url or cfg.base_url).rstrip("/")

    orig_generate_json = agents_llm.generate_json
    patched = mode == "llm" and (model is not None or base_url is not None)
    if patched:
        agents_llm.generate_json = make_ollama_callable(
            base_url=resolved_url,
            model=resolved_model,
            think=cfg.think,
            max_tokens=cfg.max_tokens,
            timeout=cfg.timeout,
            server_retries=cfg.server_retries,
        )

    all_metrics: list[DimensionMetrics] = []
    try:
        for jd in jds:
            jd_id = jd["id"]
            gt = gt_map.get(jd_id)
            if gt is None:
                print(f"[WARN] No ground truth for {jd_id}, skipping.")
                continue

            print(f"  Evaluating {jd_id} ({jd['domain']}) ...", end="", flush=True)
            t0 = time.perf_counter()
            try:
                title = jd["title"]
                desc = jd["description"]
                reqs = jd.get("requirements", "")
                raw_post_warnings = lint_posting(title, desc, reqs)

                if mode == "fallback":
                    rec = receive_job_description(desc, title=title, requirements=reqs)
                    draft = fallback_rubric(title, rec.clean_text, reqs, received=rec)
                    post_warnings = lint_posting(title, rec.clean_text, reqs)
                    draft = apply_lint(
                        draft,
                        posting_warnings=post_warnings,
                        title=title,
                        description=rec.clean_text,
                        requirements=reqs,
                    )
                elif mode == "llm":
                    draft = generate_rubric(title, desc, reqs)
                else:
                    raise ValueError(f"Unsupported mode: {mode!r}")

                elapsed = time.perf_counter() - t0
                m = evaluate_one(
                    jd, gt, draft, elapsed, raw_posting_warnings=raw_post_warnings
                )
            except Exception as exc:
                elapsed = time.perf_counter() - t0
                m = DimensionMetrics(jd_id=jd_id, domain=jd["domain"])
                m.elapsed_seconds = elapsed
                m.error = str(exc)
            all_metrics.append(m)
            status = (
                "ERROR"
                if m.error
                else f"src={m.source} recall={m.essential_found}/{m.essential_total}"
            )
            print(f" {status} [{elapsed:.1f}s]")
    finally:
        if patched:
            agents_llm.generate_json = orig_generate_json

    agg = compute_aggregate(
        all_metrics,
        mode=mode,
        model=resolved_model,
        base_url=resolved_url if mode == "llm" else None,
    )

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
                        "source": m.source,
                        "dim_count": m.dim_count,
                        "dim_count_valid": m.dim_count_ok,
                        "gt_dim_count_valid": m.gt_dim_count_ok,
                        "weight_sum": m.weight_sum,
                        "weight_sum_ok": m.weight_sum_ok,
                        "max_weight": m.max_weight,
                        "weight_balanced": m.weight_balanced,
                        "must_have_cap_ok": m.must_have_cap_ok,
                        "soft_skill_must_have_violations": m.soft_skill_must_have_violations,
                        "essential_found": m.essential_found,
                        "essential_total": m.essential_total,
                        "grounded_count": m.grounded_count,
                        "generated_total": m.generated_total,
                        "must_have_correct": m.must_have_correct,
                        "must_have_total_gt": m.must_have_total_gt,
                        "evidence_sources_expected": m.evidence_sources_expected,
                        "evidence_sources_present": m.evidence_sources_present,
                        "evidence_source_aligned": m.evidence_source_aligned,
                        "evidence_source_recall": m.evidence_source_recall,
                        "avg_anchor_score": (
                            round(sum(m.anchor_scores) / len(m.anchor_scores), 4)
                            if m.anchor_scores
                            else None
                        ),
                        "fairness_warnings": m.fairness_warnings,
                        "posting_warnings": m.posting_warnings,
                        "eeo_false_positive": m.eeo_false_positive,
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
    cfg = get_config()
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
        "--limit",
        type=int,
        default=None,
        help="Evaluate only the first N benchmark JDs.",
    )
    parser.add_argument(
        "--jd-ids",
        nargs="+",
        default=None,
        help="Evaluate only the specified benchmark JD IDs.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help=f"Optional Ollama model override (default from agents/.env: {cfg.model}).",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help=f"Optional Ollama base URL override (default from agents/.env: {cfg.base_url}).",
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
    agg = run(
        mode=args.mode,
        out_dir=out_dir,
        limit=args.limit,
        jd_ids=args.jd_ids,
        model=args.model,
        base_url=args.base_url,
    )

    print("\n[M2] Aggregate Results:")
    print(f"  Coverage Recall      : {agg.get('coverage_recall', 0):.1%}")
    print(f"  Precision            : {agg.get('precision_groundedness', 0):.1%}")
    print(f"  F1 (Cov + Prec)      : {agg.get('f1_coverage_precision', 0):.1%}")
    print(f"  Must-Have F1         : {agg.get('must_have_f1', 0):.1%}")
    print(f"  Evidence Alignment   : {agg.get('evidence_source_alignment_rate', 0):.1%}")
    print(f"  Anchor Observability : {agg.get('anchor_observability', 0):.3f}")
    print(f"  Dim Count Valid      : {agg.get('dim_count_valid_pct', 0):.1%}")
    print(f"  Weight Balanced      : {agg.get('weight_balanced_pct', 0):.1%}")
    print(f"  Soft-Skill MH Viol.  : {agg.get('soft_skill_must_have_violations', 0)}")
    print(f"  EEO False Positive   : {agg.get('eeo_false_positive_rate', 0):.1%}")
    print(f"  LLM Success Rate     : {agg.get('llm_success_rate', 0):.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
