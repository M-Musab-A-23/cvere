"""Unified 30-JD Arm A-E ablation harness for M2 Dynamic Rubric Generator.

Evaluates arms identically over a frozen 30-JD multi-domain manifest
(21 real scraped Computing JDs + 9 curated healthcare, logistics, reception,
and sparse JDs), with per-trial JSONL checkpointing, ``--resume``, multi-run
mean/std + variance metrics, p95 latency, LLM calls per rubric, and a
draft-vs-approved recruiter edit proxy.

Usage:
    python -m evaluation.m2.run_ablation --arms A --runs 1 --out data/eval/m2_ablation_arm_a
    python -m evaluation.m2.run_ablation --arms A B C D E --runs 2 --resume
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
import time
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

import httpx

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
NON_TECH_FIXTURES = Path(__file__).parent / "fixtures" / "ablation_non_tech_jds.json"

SCRAPED_ROLE_QUOTAS: dict[str, int] = {
    "Assistant Professor (Computer Science)": 1,
    "Lecturer (Computer Science)": 2,
    "DevOps Engineer": 6,
    "Machine Learning Engineer": 6,
    "Software Engineer": 6,
}

ARMS: dict[str, dict[str, Any]] = {
    "A": {
        "label": "A: fallback_only",
        "kind": "fallback",
        "mode": "single",
        "critic_enabled": False,
        "sparse_gate_enabled": False,
    },
    "B": {
        "label": "B: single_shot_llm",
        "kind": "llm",
        "mode": "single",
        "critic_enabled": False,
        "sparse_gate_enabled": False,
    },
    "C": {
        "label": "C: per_dimension",
        "kind": "llm",
        "mode": "per_dimension",
        "critic_enabled": False,
        "sparse_gate_enabled": False,
    },
    "D": {
        "label": "D: per_dim+critic",
        "kind": "llm",
        "mode": "per_dimension",
        "critic_enabled": True,
        "sparse_gate_enabled": False,
    },
    "E": {
        "label": "E: per_dim+critic+sparse",
        "kind": "llm",
        "mode": "per_dimension",
        "critic_enabled": True,
        "sparse_gate_enabled": True,
    },
}


@dataclass
class AblationTrialRecord:
    """Single `(arm, jd_id, run_idx)` evaluation measurement."""

    arm: str
    jd_id: str
    run_idx: int
    role: str
    title: str
    origin: str
    is_sparse_expected: bool
    source: str = ""
    dim_count: int = 0
    onet_recall: float = 0.0
    groundedness_precision: float = 0.0
    f1: float = 0.0
    must_have_f1: float = 0.0
    evidence_source_aligned: float = 0.0
    anchor_observability: float = 0.0
    llm_success: float = 0.0
    has_fairness_warning: float = 0.0
    has_posting_warning: float = 0.0
    is_sparse_posting: bool = False
    clarification_count: int = 0
    elapsed_seconds: float = 0.0
    llm_calls: int = 0
    dim_keys: list[str] = field(default_factory=list)
    error: str | None = None


def _round_robin_limit(items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Select `limit` items round-robin across role groups so every domain appears early."""
    if limit >= len(items):
        return items
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        buckets[item["role"]].append(item)
    ordered_roles = list(buckets.keys())
    selected: list[dict[str, Any]] = []
    idx = 0
    while len(selected) < limit:
        added = False
        for role in ordered_roles:
            bucket = buckets[role]
            if idx < len(bucket):
                selected.append(bucket[idx])
                added = True
                if len(selected) >= limit:
                    break
        if not added:
            break
        idx += 1
    return selected


def load_ablation_dataset(
    jsonl_path: Path | None = DEFAULT_JSONL_PATH,
    *,
    fixture_path: Path = NON_TECH_FIXTURES,
    seed: int = 42,
    min_chars: int = 300,
    limit: int | None = None,
    jd_ids: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    """Load the frozen 30-JD multi-domain ablation manifest (21 scraped + 9 non-tech/sparse)."""
    dataset: list[dict[str, Any]] = []

    if jsonl_path is not None and jsonl_path.is_file():
        tiers: dict[str, dict[str, list[tuple[str, dict[str, Any]]]]] = defaultdict(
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
                role = str(classification.get("role") or "")
                if role not in SCRAPED_ROLE_QUOTAS:
                    continue
                conf = (classification.get("match_confidence") or "").lower()
                bucket = "high" if conf == "high" else "other"
                integrity = rec.get("integrity") or {}
                sort_key = str(integrity.get("source_record_id") or f"{idx:06d}")
                tiers[role][bucket].append((sort_key, rec))

        rng = random.Random(seed)
        for role, quota in SCRAPED_ROLE_QUOTAS.items():
            high_pool = [r for _, r in sorted(tiers[role]["high"], key=lambda item: item[0])]
            other_pool = [r for _, r in sorted(tiers[role]["other"], key=lambda item: item[0])]
            if len(high_pool) > quota:
                picked = rng.sample(high_pool, quota)
            else:
                picked = list(high_pool)
                need = quota - len(picked)
                if need > 0 and other_pool:
                    if len(other_pool) > need:
                        picked.extend(rng.sample(other_pool, need))
                    else:
                        picked.extend(other_pool)
            for rec in picked:
                job = rec.get("job") or {}
                classification = rec.get("classification") or {}
                integrity = rec.get("integrity") or {}
                title = str(job.get("original_title") or role)
                rec_id = str(
                    integrity.get("source_record_id") or integrity.get("dedup_key") or title
                )
                dataset.append(
                    {
                        "jd_id": rec_id,
                        "role": role,
                        "title": title,
                        "company": str(job.get("company") or ""),
                        "description_text": str(job.get("description_text") or ""),
                        "requirements": "",
                        "match_confidence": str(classification.get("match_confidence") or ""),
                        "is_sparse_expected": False,
                        "origin": "scraped",
                    }
                )

    if fixture_path.is_file():
        fixtures = json.loads(fixture_path.read_text(encoding="utf-8"))
        for item in fixtures:
            dataset.append(
                {
                    "jd_id": str(item["id"]),
                    "role": str(item["role"]),
                    "title": str(item["title"]),
                    "company": str(item.get("company") or ""),
                    "description_text": str(item["description_text"]),
                    "requirements": str(item.get("requirements") or ""),
                    "match_confidence": "curated",
                    "is_sparse_expected": bool(item.get("is_sparse_expected", False)),
                    "origin": "fixture",
                }
            )

    if jd_ids is not None:
        by_id = {str(item["jd_id"]): item for item in dataset}
        ordered = [by_id[jid] for jid in jd_ids if jid in by_id]
        dataset = ordered

    if limit is not None:
        if limit <= 0:
            raise ValueError(f"limit must be positive, got {limit}")
        dataset = _round_robin_limit(dataset, limit)

    return dataset


@contextmanager
def _llm_context(*, use_fake_ollama: bool, timeout_s: float | None = None) -> Iterator[str]:
    """Wire `agents.llm` to either fake_ollama TestClient or configured live Ollama."""
    if use_fake_ollama:
        from fastapi.testclient import TestClient

        from tests.fake_ollama import server as fake_server

        fake_client = TestClient(fake_server.app)
        orig_post = agents_llm.httpx.post
        orig_env_path = agents_llm.AGENTS_ENV_PATH

        def fake_post(url: str, json: Any = None, timeout: Any = None) -> httpx.Response:
            answer = fake_client.post("/api/generate", json=json)
            return httpx.Response(
                answer.status_code,
                content=answer.content,
                request=httpx.Request("POST", url),
            )

        agents_llm.AGENTS_ENV_PATH = Path("__nonexistent_fake_ablation_env__")
        agents_llm.httpx.post = fake_post
        try:
            yield f"fake:{fake_server.MODEL}"
        finally:
            agents_llm.httpx.post = orig_post
            agents_llm.AGENTS_ENV_PATH = orig_env_path
        return

    cfg = get_config()
    orig_gen = agents_llm.generate_json
    agents_llm.generate_json = make_ollama_callable(
        base_url=cfg.base_url,
        model=cfg.model,
        think=cfg.think,
        max_tokens=cfg.max_tokens,
        timeout=timeout_s or cfg.timeout,
        server_retries=cfg.server_retries,
    )
    try:
        yield f"{cfg.model}@{cfg.base_url}"
    finally:
        agents_llm.generate_json = orig_gen


def evaluate_single_trial(
    item: Mapping[str, Any],
    *,
    arm: str,
    run_idx: int,
    time_budget_s: float = 300.0,
) -> AblationTrialRecord:
    """Execute one evaluation trial for `(arm, jd_id, run_idx)`."""
    spec = ARMS[arm]
    role = str(item["role"])
    title = str(item["title"])
    desc = str(item["description_text"])
    reqs = str(item.get("requirements") or "")
    std = resolve_role_standard(role)

    record = AblationTrialRecord(
        arm=arm,
        jd_id=str(item["jd_id"]),
        run_idx=run_idx,
        role=role,
        title=title,
        origin=str(item.get("origin") or "scraped"),
        is_sparse_expected=bool(item.get("is_sparse_expected", False)),
    )

    t0 = time.perf_counter()
    try:
        received = receive_job_description(desc, title=title, requirements=reqs)
        clean_text = received.clean_text

        if spec["kind"] == "fallback":
            draft = fallback_rubric(title, clean_text, reqs, received=received)
            post_warnings = lint_posting(title, clean_text, reqs)
            draft = apply_lint(
                draft,
                posting_warnings=post_warnings,
                title=title,
                description=clean_text,
                requirements=reqs,
            )
            llm_calls = 0
        else:
            draft = generate_rubric(
                title,
                desc,
                reqs,
                mode=spec["mode"],
                critic_enabled=spec["critic_enabled"],
                critic_max_iters=2,
                sparse_gate_enabled=spec["sparse_gate_enabled"],
                time_budget_s=time_budget_s,
            )
            llm_calls = sum(int(entry.llm_calls) for entry in draft.trace)

        record.elapsed_seconds = round(time.perf_counter() - t0, 3)
        record.llm_calls = llm_calls
        record.is_sparse_posting = bool(draft.is_sparse_posting)
        record.clarification_count = len(draft.clarification_requests)
        record.dim_keys = [dim.key for dim in draft.dimensions]

        profile = detect_jd_competencies(clean_text, role, title=title)
        quality = evaluate_rubric_quality(
            draft,
            expected_sources=profile.expected_evidence_sources,
        )

        mentioned = list(profile.mentioned_competencies)
        matched = sorted(find_matched_competencies(draft, mentioned))
        role_allowed = list(ROLE_STANDARDS.get(std.role_name, std).core_competencies)
        grounded_count = sum(
            1
            for dim in draft.dimensions
            if is_dimension_grounded(dim, role_allowed, jd_text=f"{title}\n{clean_text}")
        )

        recall = round(len(matched) / len(mentioned), 4) if mentioned else 0.0
        precision = round(grounded_count / quality["dim_count"], 4) if quality["dim_count"] else 0.0
        f1 = round(
            (2 * recall * precision / (recall + precision)) if (recall + precision) else 0.0,
            4,
        )

        mh_expected = list(profile.expected_must_haves)
        mh_correct = sum(
            1
            for comp_id in mh_expected
            if any(
                d.must_have and dimension_matches_competency(d, comp_id) for d in draft.dimensions
            )
        )
        mh_gen = quality["must_have_count"]
        mh_p = (mh_correct / mh_gen) if mh_gen else 0.0
        mh_r = (mh_correct / len(mh_expected)) if mh_expected else 0.0
        mh_f1 = round((2 * mh_p * mh_r / (mh_p + mh_r)) if (mh_p + mh_r) else 0.0, 4)

        record.source = quality["source"]
        record.dim_count = quality["dim_count"]
        record.onet_recall = recall
        record.groundedness_precision = precision
        record.f1 = f1
        record.must_have_f1 = mh_f1
        record.evidence_source_aligned = 1.0 if quality["evidence_source_aligned"] else 0.0
        record.anchor_observability = float(quality["anchor_observability"])
        record.llm_success = 1.0 if quality["source"] == "llm" else 0.0
        record.has_fairness_warning = 1.0 if quality["fairness_warnings"] else 0.0
        record.has_posting_warning = 1.0 if quality["posting_warnings"] else 0.0
    except Exception as exc:
        record.elapsed_seconds = round(time.perf_counter() - t0, 3)
        record.error = str(exc)

    return record


def _mean_std(vals: Sequence[float]) -> tuple[float, float]:
    if not vals:
        return 0.0, 0.0
    mean_val = sum(vals) / len(vals)
    std_val = statistics.stdev(vals) if len(vals) >= 2 else 0.0
    return round(mean_val, 4), round(std_val, 4)


def _p95(vals: Sequence[float]) -> float:
    if not vals:
        return 0.0
    ordered = sorted(vals)
    idx = max(0, min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1))
    return round(ordered[idx], 3)


def _compute_run_variance(valid: Sequence[AblationTrialRecord]) -> float:
    """Mean pairwise Jaccard distance (1 - J) across multi-run dimension key sets."""
    by_jd: dict[str, list[set[str]]] = defaultdict(list)
    for rec in valid:
        by_jd[rec.jd_id].append(set(rec.dim_keys))

    distances: list[float] = []
    for key_sets in by_jd.values():
        if len(key_sets) < 2:
            continue
        for a, b in combinations(key_sets, 2):
            union = a | b
            jaccard = (len(a & b) / len(union)) if union else 1.0
            distances.append(1.0 - jaccard)
    if not distances:
        return 0.0
    return round(sum(distances) / len(distances), 4)


def compute_arm_summary(
    arm: str,
    records: Sequence[AblationTrialRecord],
) -> dict[str, Any]:
    """Compute per-arm summary statistics including mean/std, p95 latency, and variance."""
    valid = [r for r in records if r.error is None]
    recall_m, recall_s = _mean_std([r.onet_recall for r in valid])
    prec_m, prec_s = _mean_std([r.groundedness_precision for r in valid])
    f1_m, f1_s = _mean_std([r.f1 for r in valid])
    mh_m, mh_s = _mean_std([r.must_have_f1 for r in valid])
    ev_m, ev_s = _mean_std([r.evidence_source_aligned for r in valid])
    obs_m, obs_s = _mean_std([r.anchor_observability for r in valid])
    llm_m, _ = _mean_std([r.llm_success for r in valid])
    fair_m, _ = _mean_std([r.has_fairness_warning for r in valid])
    post_m, _ = _mean_std([r.has_posting_warning for r in valid])
    lat_vals = [r.elapsed_seconds for r in valid]
    lat_m, lat_s = _mean_std(lat_vals)
    calls_m, calls_s = _mean_std([float(r.llm_calls) for r in valid])

    sparse_expected = [r for r in valid if r.is_sparse_expected]
    non_sparse = [r for r in valid if not r.is_sparse_expected]
    sparse_tp_rate = (
        round(
            sum(1 for r in sparse_expected if r.is_sparse_posting) / len(sparse_expected),
            4,
        )
        if sparse_expected
        else 0.0
    )
    sparse_fp_rate = (
        round(
            sum(1 for r in non_sparse if r.is_sparse_posting) / len(non_sparse),
            4,
        )
        if non_sparse
        else 0.0
    )

    return {
        "arm": arm,
        "label": ARMS[arm]["label"],
        "n_trials": len(valid),
        "n_unique_jds": len({r.jd_id for r in valid}),
        "n_errors": sum(1 for r in records if r.error is not None),
        "recall_mean": recall_m,
        "recall_std": recall_s,
        "precision_mean": prec_m,
        "precision_std": prec_s,
        "f1_mean": f1_m,
        "f1_std": f1_s,
        "must_have_f1_mean": mh_m,
        "must_have_f1_std": mh_s,
        "evidence_align_mean": ev_m,
        "evidence_align_std": ev_s,
        "anchor_obs_mean": obs_m,
        "anchor_obs_std": obs_s,
        "llm_success_rate": llm_m,
        "fairness_warning_rate": fair_m,
        "cleaned_posting_eeo_rate": post_m,
        "avg_seconds": round(lat_m, 2),
        "std_seconds": round(lat_s, 2),
        "p95_seconds": round(_p95(lat_vals), 2),
        "avg_llm_calls": round(calls_m, 2),
        "std_llm_calls": round(calls_s, 2),
        "run_variance": _compute_run_variance(valid),
        "sparse_recall_expected": sparse_tp_rate,
        "sparse_false_positive_rate": sparse_fp_rate,
    }


def compute_recruiter_edit_proxy(
    draft_dims: Sequence[Any],
    approved_dims: Sequence[Any],
) -> dict[str, Any]:
    """Compute dimension-level additions, removals, edits, and edit rate from stored versions."""

    def _as_dict(item: Any) -> dict[str, Any]:
        if hasattr(item, "model_dump"):
            return item.model_dump()
        return dict(item)

    draft_by_key = {str(_as_dict(d)["key"]): _as_dict(d) for d in draft_dims}
    approved_by_key = {str(_as_dict(d)["key"]): _as_dict(d) for d in approved_dims}

    added_keys = sorted(set(approved_by_key) - set(draft_by_key))
    removed_keys = sorted(set(draft_by_key) - set(approved_by_key))
    edited_keys: list[str] = []
    unchanged_keys: list[str] = []

    compare_fields = ("name", "description", "weight", "must_have", "evidence_sources", "anchors")
    for key in sorted(set(draft_by_key) & set(approved_by_key)):
        d_item = draft_by_key[key]
        a_item = approved_by_key[key]
        if any(d_item.get(field) != a_item.get(field) for field in compare_fields):
            edited_keys.append(key)
        else:
            unchanged_keys.append(key)

    union_count = len(set(draft_by_key) | set(approved_by_key))
    changed_count = len(added_keys) + len(removed_keys) + len(edited_keys)
    edit_rate = round(changed_count / union_count, 4) if union_count else 0.0

    return {
        "total_draft_dims": len(draft_by_key),
        "total_approved_dims": len(approved_by_key),
        "added_keys": added_keys,
        "removed_keys": removed_keys,
        "edited_keys": edited_keys,
        "unchanged_keys": unchanged_keys,
        "edit_rate": edit_rate,
    }


def _pct_ms(mean_val: float, std_val: float, runs: int) -> str:
    if runs >= 2:
        return f"{mean_val * 100:.1f}% +/- {std_val * 100:.1f}%"
    return f"{mean_val * 100:.1f}%"


def _num_ms(mean_val: float, std_val: float, runs: int, fmt: str = ".3f") -> str:
    if runs >= 2:
        return f"{mean_val:{fmt}} +/- {std_val:{fmt}}"
    return f"{mean_val:{fmt}}"


def render_ablation_markdown(report: Mapping[str, Any]) -> str:
    """Render an ASCII-clean Markdown summary table for the Arm A-E ablation."""
    runs = int(report["runs"])
    lines = [
        "# M2 Bounded Hybrid Ablation Results",
        "",
        f"- Model target: `{report['model_target']}`",
        f"- Unique JDs per arm: `{report['n_jds']}` (Scraped: `{report['n_scraped']}`, "
        f"Curated non-tech/sparse: `{report['n_fixture']}`)",
        f"- Runs per JD (LLM arms): `{runs}` (Arm A runs once as deterministic fallback)",
        "",
        "| Arm | Trials | Recall | Precision | F1 | Must-Have F1 | Evidence Align | "
        "Anchor Obs | LLM Success | EEO Warn (Fair/Post) | Avg (s) | p95 (s) | "
        "LLM Calls | Variance | Sparse (TP/FP) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm_key in report["arms_order"]:
        s = report["arms"][arm_key]
        arm_runs = 1 if arm_key == "A" else runs
        lines.append(
            f"| {s['label']} | {s['n_trials']} | "
            f"{_pct_ms(s['recall_mean'], s['recall_std'], arm_runs)} | "
            f"{_pct_ms(s['precision_mean'], s['precision_std'], arm_runs)} | "
            f"{_pct_ms(s['f1_mean'], s['f1_std'], arm_runs)} | "
            f"{_pct_ms(s['must_have_f1_mean'], s['must_have_f1_std'], arm_runs)} | "
            f"{_pct_ms(s['evidence_align_mean'], s['evidence_align_std'], arm_runs)} | "
            f"{_num_ms(s['anchor_obs_mean'], s['anchor_obs_std'], arm_runs, '.3f')} | "
            f"{s['llm_success_rate'] * 100:.1f}% | "
            f"{s['fairness_warning_rate'] * 100:.1f}% / "
            f"{s['cleaned_posting_eeo_rate'] * 100:.1f}% | "
            f"{s['avg_seconds']:.2f} | {s['p95_seconds']:.2f} | "
            f"{s['avg_llm_calls']:.1f} | {s['run_variance']:.3f} | "
            f"{s['sparse_recall_expected'] * 100:.0f}% / "
            f"{s['sparse_false_positive_rate'] * 100:.0f}% |"
        )
    lines.append("")
    return "\n".join(lines)


def run_ablation(
    *,
    arms: Sequence[str] = ("A", "B", "C", "D", "E"),
    runs: int = 1,
    limit: int | None = None,
    jd_ids: Sequence[str] | None = None,
    seed: int = 42,
    jsonl_path: Path | None = DEFAULT_JSONL_PATH,
    fixture_path: Path = NON_TECH_FIXTURES,
    out_dir: Path | None = None,
    resume: bool = False,
    use_fake_ollama: bool = False,
    time_budget_s: float = 300.0,
    timeout_s: float | None = None,
) -> dict[str, Any]:
    """Execute selected ablation arms with optional JSONL checkpointing & resume."""
    if runs < 1:
        raise ValueError(f"runs must be >= 1, got {runs}")
    valid_arms = [a.upper() for a in arms]
    for arm in valid_arms:
        if arm not in ARMS:
            raise ValueError(f"Unknown arm {arm!r}; expected subset of {tuple(ARMS)}")

    dataset = load_ablation_dataset(
        jsonl_path=jsonl_path,
        fixture_path=fixture_path,
        seed=seed,
        limit=limit,
        jd_ids=jd_ids,
    )
    if not dataset:
        raise ValueError("Ablation dataset is empty")

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = (out_dir / "checkpoints.jsonl") if out_dir is not None else None

    completed: dict[tuple[str, str, int], AblationTrialRecord] = {}
    if resume and ckpt_path is not None and ckpt_path.is_file():
        for raw_line in ckpt_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                rec = AblationTrialRecord(**data)
            except Exception:
                continue
            if rec.error is None:
                completed[(rec.arm, rec.jd_id, rec.run_idx)] = rec

    all_records: dict[str, list[AblationTrialRecord]] = {arm: [] for arm in valid_arms}

    with _llm_context(use_fake_ollama=use_fake_ollama, timeout_s=timeout_s) as model_target:
        for arm in valid_arms:
            arm_runs = 1 if ARMS[arm]["kind"] == "fallback" else runs
            for run_idx in range(arm_runs):
                for item in dataset:
                    key = (arm, str(item["jd_id"]), run_idx)
                    if key in completed:
                        rec = completed[key]
                    else:
                        rec = evaluate_single_trial(
                            item,
                            arm=arm,
                            run_idx=run_idx,
                            time_budget_s=time_budget_s,
                        )
                        if ckpt_path is not None:
                            with ckpt_path.open("a", encoding="utf-8") as fh:
                                fh.write(json.dumps(asdict(rec), ensure_ascii=False) + "\n")
                    all_records[arm].append(rec)

    summaries = {arm: compute_arm_summary(arm, all_records[arm]) for arm in valid_arms}
    report: dict[str, Any] = {
        "model_target": model_target,
        "seed": seed,
        "runs": runs,
        "n_jds": len(dataset),
        "n_scraped": sum(1 for item in dataset if item["origin"] == "scraped"),
        "n_fixture": sum(1 for item in dataset if item["origin"] == "fixture"),
        "arms_order": valid_arms,
        "arms": summaries,
        "records": {arm: [asdict(r) for r in recs] for arm, recs in all_records.items()},
    }

    if out_dir is not None:
        (out_dir / "metrics.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (out_dir / "metrics.md").write_text(
            render_ablation_markdown(report),
            encoding="utf-8",
        )

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run M2 bounded hybrid ablation across Arms A-E.")
    parser.add_argument("--arms", nargs="+", default=["A"], choices=list(ARMS.keys()))
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--jd-ids", nargs="+", default=None)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--jsonl", type=Path, default=DEFAULT_JSONL_PATH)
    parser.add_argument("--fixtures", type=Path, default=NON_TECH_FIXTURES)
    parser.add_argument("--out", type=Path, default=Path("data/eval/m2_ablation"))
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--fake-ollama", action="store_true")
    parser.add_argument("--time-budget", type=float, default=300.0)
    parser.add_argument("--timeout", type=float, default=None)
    args = parser.parse_args(argv)

    report = run_ablation(
        arms=args.arms,
        runs=args.runs,
        limit=args.limit,
        jd_ids=args.jd_ids,
        seed=args.seed,
        jsonl_path=args.jsonl,
        fixture_path=args.fixtures,
        out_dir=args.out,
        resume=args.resume,
        use_fake_ollama=args.fake_ollama,
        time_budget_s=args.time_budget,
        timeout_s=args.timeout,
    )
    print(render_ablation_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
