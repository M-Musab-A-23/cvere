"""Stage 4 M2 O*NET/ESCO evaluation over real scraped Computing job descriptions.

Reads stratified samples from `job_descriptions.jsonl` (preferring
`classification.match_confidence == "high"` and substantive `description_text`),
generates dynamic rubrics via `agents.rubric.generate_rubric` (`--mode llm`) or
`agents.rubric.fallback.fallback_rubric` + read-only lint (`--mode fallback`),
and scores them against public O*NET-SOC & ESCO competency standards.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agents import llm as agents_llm
from agents.llm import get_config, make_ollama_callable
from agents.rubric.fallback import fallback_rubric
from agents.rubric.generate import apply_lint, generate_rubric
from agents.rubric.lint import lint_posting
from agents.rubric.receiver import receive_job_description
from evaluation.m2.onet_esco_standards import (
    ROLE_STANDARDS,
    detect_jd_competencies,
    dimension_matches_competency,
    evaluate_rubric_quality,
    find_matched_competencies,
    is_dimension_grounded,
    resolve_role_standard,
)

DEFAULT_JSONL_PATH = Path(
    r"D:\FYP\job_pipeline_discovery-v2.2\job_description_pipeline\data\raw\job_descriptions.jsonl"
)


@dataclass
class ScrapedJDEvalResult:
    record_id: str
    role: str
    onet_code: str
    esco_code: str
    title: str
    company: str
    match_confidence: str
    source: str = ""
    dim_count: int = 0
    dim_count_valid: bool = False
    weight_sum: float = 0.0
    weight_sum_ok: bool = False
    max_weight: float = 0.0
    weight_balanced: bool = False
    must_have_count: int = 0
    must_have_cap_ok: bool = False
    soft_skill_must_have_violations: int = 0
    mentioned_competencies: list[str] = field(default_factory=list)
    matched_competencies: list[str] = field(default_factory=list)
    onet_recall: float = 0.0
    grounded_count: int = 0
    groundedness_precision: float = 0.0
    must_have_correct: int = 0
    must_have_expected_count: int = 0
    must_have_precision: float = 0.0
    must_have_recall: float = 0.0
    evidence_sources_expected: list[str] = field(default_factory=list)
    evidence_sources_present: list[str] = field(default_factory=list)
    evidence_source_aligned: bool = False
    evidence_source_recall: float = 0.0
    anchor_observability: float = 0.0
    anchor_scores: list[float] = field(default_factory=list)
    fairness_warnings: list[str] = field(default_factory=list)
    posting_warnings: list[str] = field(default_factory=list)
    raw_posting_warnings: list[str] = field(default_factory=list)
    eeo_false_positive: bool = False
    elapsed_seconds: float = 0.0
    error: str | None = None


def sample_scraped_jds(
    jsonl_path: Path,
    *,
    per_role: int = 5,
    seed: int = 42,
    min_chars: int = 300,
) -> list[dict[str, Any]]:
    """Deterministically sample up to `per_role` substantive JDs per role.

    Prefers `classification.match_confidence == "high"` and falls back to other
    substantive records for a role only when fewer than `per_role` high-confidence
    records exist.
    """
    if per_role <= 0:
        raise ValueError(f"per_role must be positive, got {per_role}")
    if not jsonl_path.is_file():
        raise FileNotFoundError(f"Scraped JSONL not found: {jsonl_path}")

    tiers: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: {"high": [], "other": []}
    )
    with jsonl_path.open("r", encoding="utf-8") as fh:
        for idx, raw_line in enumerate(fh):
            line = raw_line.strip()
            if not line:
                continue
            rec = json.loads(line)
            job = rec.get("job") or {}
            classification = rec.get("classification") or {}
            desc = (job.get("description_text") or "").strip()
            if len(desc) < min_chars:
                continue
            role = classification.get("role") or "Unknown"
            conf = (classification.get("match_confidence") or "").lower()
            bucket = "high" if conf == "high" else "other"
            integrity = rec.get("integrity") or {}
            sort_key = str(integrity.get("source_record_id") or f"{idx:06d}")
            tiers[role][bucket].append({"_sort_key": sort_key, "record": rec})

    rng = random.Random(seed)
    sampled: list[dict[str, Any]] = []
    for role in sorted(tiers.keys()):
        high_pool = [
            item["record"]
            for item in sorted(tiers[role]["high"], key=lambda x: x["_sort_key"])
        ]
        other_pool = [
            item["record"]
            for item in sorted(tiers[role]["other"], key=lambda x: x["_sort_key"])
        ]
        if len(high_pool) > per_role:
            picked = rng.sample(high_pool, per_role)
        else:
            picked = list(high_pool)
            need = per_role - len(picked)
            if need > 0 and other_pool:
                if len(other_pool) > need:
                    picked.extend(rng.sample(other_pool, need))
                else:
                    picked.extend(other_pool)
        sampled.extend(picked)
    return sampled


def evaluate_scraped_record(
    rec: dict[str, Any],
    *,
    mode: str = "fallback",
) -> ScrapedJDEvalResult:
    """Generate and score a single scraped JD record against O*NET/ESCO standards."""
    job = rec.get("job") or {}
    classification = rec.get("classification") or {}
    integrity = rec.get("integrity") or {}

    role = str(classification.get("role") or "Software Engineer")
    std = resolve_role_standard(role)
    title = str(job.get("original_title") or role)
    company = str(job.get("company") or "")
    description_text = str(job.get("description_text") or "")
    record_id = str(integrity.get("source_record_id") or integrity.get("dedup_key") or title)
    match_confidence = str(classification.get("match_confidence") or "")

    res = ScrapedJDEvalResult(
        record_id=record_id,
        role=role,
        onet_code=std.onet_code,
        esco_code=std.esco_code,
        title=title,
        company=company,
        match_confidence=match_confidence,
    )

    t0 = time.perf_counter()
    try:
        received = receive_job_description(description_text, title=title)
        clean_text = received.clean_text
        raw_posting_warnings = lint_posting(title, description_text)

        if mode == "fallback":
            draft = fallback_rubric(title, clean_text, received=received)
            posting_warnings = lint_posting(title, clean_text)
            draft = apply_lint(
                draft,
                posting_warnings=posting_warnings,
                title=title,
                description=clean_text,
            )
        elif mode == "llm":
            draft = generate_rubric(title, description_text)
        else:
            raise ValueError(f"Unsupported mode: {mode!r}")

        res.elapsed_seconds = round(time.perf_counter() - t0, 3)

        profile = detect_jd_competencies(clean_text, role, title=title)
        quality = evaluate_rubric_quality(
            draft,
            expected_sources=profile.expected_evidence_sources,
            raw_posting_warnings=raw_posting_warnings,
        )

        mentioned = list(profile.mentioned_competencies)
        matched = sorted(find_matched_competencies(draft, mentioned))
        role_allowed = list(ROLE_STANDARDS.get(std.role_name, std).core_competencies)
        grounded_count = sum(
            1
            for dim in draft.dimensions
            if is_dimension_grounded(dim, role_allowed, jd_text=f"{title}\n{clean_text}")
        )

        mh_expected = list(profile.expected_must_haves)
        mh_correct = 0
        for comp_id in mh_expected:
            if any(
                d.must_have and dimension_matches_competency(d, comp_id)
                for d in draft.dimensions
            ):
                mh_correct += 1
        mh_generated = quality["must_have_count"]

        res.source = quality["source"]
        res.dim_count = quality["dim_count"]
        res.dim_count_valid = quality["dim_count_valid"]
        res.weight_sum = quality["weight_sum"]
        res.weight_sum_ok = quality["weight_sum_ok"]
        res.max_weight = quality["max_weight"]
        res.weight_balanced = quality["weight_balanced"]
        res.must_have_count = mh_generated
        res.must_have_cap_ok = quality["must_have_cap_ok"]
        res.soft_skill_must_have_violations = quality["soft_skill_must_have_violations"]
        res.mentioned_competencies = mentioned
        res.matched_competencies = matched
        res.onet_recall = round(len(matched) / len(mentioned), 4) if mentioned else 0.0
        res.grounded_count = grounded_count
        res.groundedness_precision = (
            round(grounded_count / res.dim_count, 4) if res.dim_count else 0.0
        )
        res.must_have_correct = mh_correct
        res.must_have_expected_count = len(mh_expected)
        res.must_have_precision = (
            round(mh_correct / mh_generated, 4) if mh_generated else 0.0
        )
        res.must_have_recall = (
            round(mh_correct / len(mh_expected), 4) if mh_expected else 0.0
        )
        res.evidence_sources_expected = list(profile.expected_evidence_sources)
        res.evidence_sources_present = quality["evidence_sources_present"]
        res.evidence_source_aligned = quality["evidence_source_aligned"]
        res.evidence_source_recall = quality["evidence_source_recall"]
        res.anchor_observability = quality["anchor_observability"]
        res.anchor_scores = quality["anchor_scores"]
        res.fairness_warnings = quality["fairness_warnings"]
        res.posting_warnings = quality["posting_warnings"]
        res.raw_posting_warnings = quality["raw_posting_warnings"]
        res.eeo_false_positive = quality["eeo_false_positive"]
    except Exception as exc:
        res.elapsed_seconds = round(time.perf_counter() - t0, 3)
        res.error = str(exc)

    return res


def compute_aggregate(
    results: list[ScrapedJDEvalResult],
    *,
    mode: str,
    model: str,
    seed: int,
    per_role: int,
    base_url: str | None = None,
) -> dict[str, Any]:
    """Compute aggregate O*NET/ESCO, structural, observability, and fairness metrics."""
    valid = [r for r in results if r.error is None]

    def avg(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    n = len(valid)
    recall = avg([r.onet_recall for r in valid])
    precision = avg([r.groundedness_precision for r in valid])
    f1 = round((2 * recall * precision / (recall + precision)) if (recall + precision) else 0.0, 4)

    mh_p = avg([r.must_have_precision for r in valid])
    mh_r = avg([r.must_have_recall for r in valid])
    mh_f1 = round((2 * mh_p * mh_r / (mh_p + mh_r)) if (mh_p + mh_r) else 0.0, 4)

    anchors_flat = [s for r in valid for s in r.anchor_scores]
    avg_anchor = round(sum(anchors_flat) / len(anchors_flat), 4) if anchors_flat else 0.0

    by_role_groups: dict[str, list[ScrapedJDEvalResult]] = defaultdict(list)
    for r in valid:
        by_role_groups[r.role].append(r)

    by_role: dict[str, dict[str, Any]] = {}
    for role, group in sorted(by_role_groups.items()):
        r_recall = avg([g.onet_recall for g in group])
        r_prec = avg([g.groundedness_precision for g in group])
        r_mh_p = avg([g.must_have_precision for g in group])
        r_mh_r = avg([g.must_have_recall for g in group])
        r_mh_f1 = round(
            (2 * r_mh_p * r_mh_r / (r_mh_p + r_mh_r)) if (r_mh_p + r_mh_r) else 0.0, 4
        )
        r_anchors = [s for g in group for s in g.anchor_scores]
        by_role[role] = {
            "n": len(group),
            "onet_code": group[0].onet_code,
            "esco_code": group[0].esco_code,
            "jd_conditioned_onet_recall": r_recall,
            "dimension_groundedness_precision": r_prec,
            "must_have_f1": r_mh_f1,
            "evidence_source_alignment_rate": avg(
                [1.0 if g.evidence_source_aligned else 0.0 for g in group]
            ),
            "anchor_observability": (
                round(sum(r_anchors) / len(r_anchors), 4) if r_anchors else 0.0
            ),
            "llm_success_rate": avg([1.0 if g.source == "llm" else 0.0 for g in group]),
        }

    summary: dict[str, Any] = {
        "mode": mode,
        "model": model if mode == "llm" else "deterministic_fallback",
        "seed": seed,
        "per_role": per_role,
        "n_jds": n,
        "n_errors": len(results) - n,
        "jd_conditioned_onet_recall": recall,
        "dimension_groundedness_precision": precision,
        "coverage_precision_f1": f1,
        "must_have_precision": mh_p,
        "must_have_recall": mh_r,
        "must_have_f1": mh_f1,
        "evidence_source_alignment_rate": avg(
            [1.0 if r.evidence_source_aligned else 0.0 for r in valid]
        ),
        "evidence_source_recall": avg([r.evidence_source_recall for r in valid]),
        "dim_count_valid_pct": avg([1.0 if r.dim_count_valid else 0.0 for r in valid]),
        "weight_sum_valid_pct": avg([1.0 if r.weight_sum_ok else 0.0 for r in valid]),
        "weight_balanced_pct": avg([1.0 if r.weight_balanced else 0.0 for r in valid]),
        "must_have_cap_valid_pct": avg([1.0 if r.must_have_cap_ok else 0.0 for r in valid]),
        "anchor_observability": avg_anchor,
        "soft_skill_must_have_violations": sum(
            r.soft_skill_must_have_violations for r in valid
        ),
        "soft_skill_must_have_violation_rate": avg(
            [1.0 if r.soft_skill_must_have_violations > 0 else 0.0 for r in valid]
        ),
        "eeo_false_positive_rate": avg(
            [1.0 if r.eeo_false_positive else 0.0 for r in valid]
        ),
        "rubric_fairness_warning_rate": avg(
            [1.0 if r.fairness_warnings else 0.0 for r in valid]
        ),
        "posting_eeo_warning_rate": avg(
            [1.0 if r.posting_warnings else 0.0 for r in valid]
        ),
        "raw_posting_eeo_warning_rate": avg(
            [1.0 if r.raw_posting_warnings else 0.0 for r in valid]
        ),
        "llm_success_count": sum(1 for r in valid if r.source == "llm"),
        "llm_success_rate": avg([1.0 if r.source == "llm" else 0.0 for r in valid]),
        "avg_elapsed_seconds": avg([r.elapsed_seconds for r in valid]),
        "by_role": by_role,
    }
    if base_url and mode == "llm":
        summary["base_url"] = base_url
    return summary


def _md_cell(value: object) -> str:
    text = " ".join(str(value or "").split())
    return text.replace("|", r"\|")


def render_markdown(agg: dict[str, Any], results: list[ScrapedJDEvalResult]) -> str:
    """Render human-readable Markdown summary for O*NET/ESCO scraped-JD evaluation."""
    lines = [
        "# M2 O*NET / ESCO Scraped-JD Evaluation Results",
        "",
        (
            f"**Mode:** `{agg.get('mode')}`  |  "
            f"**Model:** `{agg.get('model')}`  |  "
            f"**JDs:** {agg.get('n_jds', 0)}  |  "
            f"**Errors:** {agg.get('n_errors', 0)}  |  "
            f"**Seed:** {agg.get('seed', 42)}"
        ),
        "",
        "## Aggregate Metrics",
        "",
        "| Metric | Score |",
        "|---|---|",
        f"| JD-Conditioned O*NET Recall | {agg.get('jd_conditioned_onet_recall', 0):.1%} |",
        (
            "| Dimension Groundedness / Precision | "
            f"{agg.get('dimension_groundedness_precision', 0):.1%} |"
        ),
        f"| Coverage-Precision F1 | {agg.get('coverage_precision_f1', 0):.1%} |",
        f"| Must-Have F1 | {agg.get('must_have_f1', 0):.1%} |",
        (
            "| Evidence-Source Alignment Rate | "
            f"{agg.get('evidence_source_alignment_rate', 0):.1%} |"
        ),
        f"| Dimension Count Valid % (3-8) | {agg.get('dim_count_valid_pct', 0):.1%} |",
        f"| Weight Sum Valid % | {agg.get('weight_sum_valid_pct', 0):.1%} |",
        f"| Weight Balanced % (<= 0.4) | {agg.get('weight_balanced_pct', 0):.1%} |",
        f"| Anchor Observability Score | {agg.get('anchor_observability', 0):.3f} |",
        (
            "| Soft-Skill Must-Have Violations | "
            f"{agg.get('soft_skill_must_have_violations', 0)} |"
        ),
        f"| EEO False-Positive Rate (Any) | {agg.get('eeo_false_positive_rate', 0):.1%} |",
        (
            "| Rubric Fairness Warning Rate (`fairness:`) | "
            f"{agg.get('rubric_fairness_warning_rate', 0):.1%} |"
        ),
        (
            "| Cleaned Posting EEO Rate (`posting:`) | "
            f"{agg.get('posting_eeo_warning_rate', 0):.1%} |"
        ),
        (
            "| Raw Posting EEO Hit Rate | "
            f"{agg.get('raw_posting_eeo_warning_rate', 0):.1%} |"
        ),
        f"| LLM Success Rate (`source == 'llm'`) | {agg.get('llm_success_rate', 0):.1%} |",
        f"| Avg Generation Time (s) | {agg.get('avg_elapsed_seconds', 0):.2f} |",
        "",
        "## By Role (O*NET-SOC & ESCO)",
        "",
        (
            "| Role | O*NET | ESCO | N | O*NET Recall | Groundedness | "
            "MH F1 | Evid Align | Anchor Obs | LLM % |"
        ),
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for role, stats in agg.get("by_role", {}).items():
        lines.append(
            f"| {_md_cell(role)} | {_md_cell(stats['onet_code'])} | "
            f"{_md_cell(stats['esco_code'])} | {stats['n']} | "
            f"{stats['jd_conditioned_onet_recall']:.1%} | "
            f"{stats['dimension_groundedness_precision']:.1%} | "
            f"{stats['must_have_f1']:.1%} | "
            f"{stats['evidence_source_alignment_rate']:.1%} | "
            f"{stats['anchor_observability']:.3f} | "
            f"{stats['llm_success_rate']:.1%} |"
        )

    lines += [
        "",
        "## Per-JD Detail",
        "",
        (
            "| Role | Title | Src | Dims | O*NET Rec | Ground | MH F1 | "
            "Evid | Obs | EEO FP | Time(s) | Error |"
        ),
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in results:
        mh_f1 = (
            2 * r.must_have_precision * r.must_have_recall
            / (r.must_have_precision + r.must_have_recall)
            if (r.must_have_precision + r.must_have_recall) > 0
            else 0.0
        )
        clean_title = " ".join(r.title.split())
        short_title = (clean_title[:42] + "...") if len(clean_title) > 45 else clean_title
        lines.append(
            f"| {_md_cell(r.role)} | {_md_cell(short_title)} | "
            f"{_md_cell(r.source or 'err')} | {r.dim_count} | "
            f"{r.onet_recall:.1%} | {r.groundedness_precision:.1%} | {mh_f1:.1%} | "
            f"{'yes' if r.evidence_source_aligned else 'no'} | "
            f"{r.anchor_observability:.3f} | {'yes' if r.eeo_false_positive else 'no'} | "
            f"{r.elapsed_seconds:.2f} | {_md_cell(r.error)} |"
        )
    lines += ["", "---", "", "_Generated by `evaluation/m2/eval_scraped_onet.py`_"]
    return "\n".join(lines)


def run(
    *,
    mode: str = "fallback",
    per_role: int = 5,
    seed: int = 42,
    min_chars: int = 300,
    jsonl_path: Path = DEFAULT_JSONL_PATH,
    model: str | None = None,
    base_url: str | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Run stratified O*NET/ESCO evaluation on scraped JDs."""
    cfg = get_config()
    resolved_model = model or cfg.model
    resolved_url = (base_url or cfg.base_url).rstrip("/")

    samples = sample_scraped_jds(
        jsonl_path,
        per_role=per_role,
        seed=seed,
        min_chars=min_chars,
    )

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

    results: list[ScrapedJDEvalResult] = []
    try:
        for idx, rec in enumerate(samples, start=1):
            role = (rec.get("classification") or {}).get("role", "Unknown")
            title = (rec.get("job") or {}).get("original_title", "")
            print(f"  [{idx}/{len(samples)}] {role} | {title[:45]} ...", end="", flush=True)
            res = evaluate_scraped_record(rec, mode=mode)
            results.append(res)
            if res.error:
                print(f" ERROR ({res.error}) [{res.elapsed_seconds:.2f}s]")
            else:
                print(
                    f" src={res.source} recall={res.onet_recall:.2f} "
                    f"prec={res.groundedness_precision:.2f} [{res.elapsed_seconds:.2f}s]"
                )
    finally:
        if patched:
            agents_llm.generate_json = orig_generate_json

    agg = compute_aggregate(
        results,
        mode=mode,
        model=resolved_model,
        seed=seed,
        per_role=per_role,
        base_url=resolved_url if mode == "llm" else None,
    )

    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "metrics.json").write_text(json.dumps(agg, indent=2), encoding="utf-8")
        (out_dir / "per_jd.json").write_text(
            json.dumps(
                [
                    {
                        "record_id": r.record_id,
                        "role": r.role,
                        "onet_code": r.onet_code,
                        "esco_code": r.esco_code,
                        "title": r.title,
                        "company": r.company,
                        "match_confidence": r.match_confidence,
                        "source": r.source,
                        "dim_count": r.dim_count,
                        "dim_count_valid": r.dim_count_valid,
                        "weight_sum": r.weight_sum,
                        "weight_sum_ok": r.weight_sum_ok,
                        "max_weight": r.max_weight,
                        "weight_balanced": r.weight_balanced,
                        "must_have_count": r.must_have_count,
                        "must_have_cap_ok": r.must_have_cap_ok,
                        "soft_skill_must_have_violations": r.soft_skill_must_have_violations,
                        "mentioned_competencies": r.mentioned_competencies,
                        "matched_competencies": r.matched_competencies,
                        "onet_recall": r.onet_recall,
                        "grounded_count": r.grounded_count,
                        "groundedness_precision": r.groundedness_precision,
                        "must_have_correct": r.must_have_correct,
                        "must_have_expected_count": r.must_have_expected_count,
                        "must_have_precision": r.must_have_precision,
                        "must_have_recall": r.must_have_recall,
                        "evidence_sources_expected": r.evidence_sources_expected,
                        "evidence_sources_present": r.evidence_sources_present,
                        "evidence_source_aligned": r.evidence_source_aligned,
                        "evidence_source_recall": r.evidence_source_recall,
                        "anchor_observability": r.anchor_observability,
                        "fairness_warnings": r.fairness_warnings,
                        "posting_warnings": r.posting_warnings,
                        "raw_posting_warnings": r.raw_posting_warnings,
                        "eeo_false_positive": r.eeo_false_positive,
                        "elapsed_seconds": r.elapsed_seconds,
                        "error": r.error,
                    }
                    for r in results
                ],
                indent=2,
            ),
            encoding="utf-8",
        )
        (out_dir / "metrics.md").write_text(render_markdown(agg, results), encoding="utf-8")
        print(f"\n[M2 Scraped O*NET] Results written to {out_dir}/")

    return agg


def main() -> int:
    cfg = get_config()
    parser = argparse.ArgumentParser(
        description="Stage 4 M2 O*NET/ESCO evaluation on scraped Computing JDs.",
    )
    parser.add_argument(
        "--mode",
        choices=["fallback", "llm"],
        default="fallback",
        help="Evaluation mode: deterministic 'fallback' or live 'llm'.",
    )
    parser.add_argument(
        "--per-role",
        type=int,
        default=5,
        help="Maximum stratified high-confidence records to sample per role.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Deterministic random seed for sampling.",
    )
    parser.add_argument(
        "--min-chars",
        type=int,
        default=300,
        help="Minimum description_text character length for eligibility.",
    )
    parser.add_argument(
        "--jsonl",
        type=Path,
        default=DEFAULT_JSONL_PATH,
        help="Path to scraped job_descriptions.jsonl.",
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
        type=Path,
        default=None,
        help="Output directory for metrics.json, per_jd.json, and metrics.md.",
    )
    args = parser.parse_args()

    print(
        f"\n[M2 Scraped O*NET] Running mode={args.mode} "
        f"per_role={args.per_role} seed={args.seed} ..."
    )
    agg = run(
        mode=args.mode,
        per_role=args.per_role,
        seed=args.seed,
        min_chars=args.min_chars,
        jsonl_path=args.jsonl,
        model=args.model,
        base_url=args.base_url,
        out_dir=args.out,
    )
    print("\n[M2 Scraped O*NET] Aggregate Summary:")
    print(f"  JDs Evaluated          : {agg.get('n_jds', 0)}")
    print(f"  O*NET Recall           : {agg.get('jd_conditioned_onet_recall', 0):.1%}")
    print(f"  Groundedness Precision : {agg.get('dimension_groundedness_precision', 0):.1%}")
    print(f"  Must-Have F1           : {agg.get('must_have_f1', 0):.1%}")
    print(f"  Evidence Alignment     : {agg.get('evidence_source_alignment_rate', 0):.1%}")
    print(f"  Anchor Observability   : {agg.get('anchor_observability', 0):.3f}")
    print(f"  Dim Count Valid        : {agg.get('dim_count_valid_pct', 0):.1%}")
    print(f"  Weight Balanced        : {agg.get('weight_balanced_pct', 0):.1%}")
    print(f"  Soft-Skill MH Viol.    : {agg.get('soft_skill_must_have_violations', 0)}")
    print(f"  EEO False Positive     : {agg.get('eeo_false_positive_rate', 0):.1%}")
    print(f"  LLM Success Rate       : {agg.get('llm_success_rate', 0):.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
