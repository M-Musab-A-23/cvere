"""Field-level F1 benchmark for the JD Receiver & Parser on 10 hand-labelled JDs.

Measures:
  - Required (minimum_qualifications) Precision, Recall, F1
  - Preferred (preferred_qualifications) Precision, Recall, F1
  - Responsibilities Precision, Recall, F1
  - Cross-section mislabeling rates (preferred leaked into required, required demoted to preferred)
  - Scalar accuracy (min_years, degree_level, seniority)
  - Grounding Faithfulness Score

Usage:
    python -m evaluation.m2.eval_jd_parser --mode ollama --limit 4
    python -m evaluation.m2.eval_jd_parser --mode ollama --out data/eval/jd_parser_ollama
    python -m evaluation.m2.eval_jd_parser --mode fallback --out data/eval/jd_parser_fallback
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agents.llm import get_config, make_ollama_callable
from agents.rubric import parser as parser_mod
from agents.rubric.grounding import check_faithfulness
from agents.rubric.parser import parse_job_description
from agents.rubric.receiver import receive_job_description

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "jd_parser_labelled.json"

_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
    "using",
    "experience",
    "knowledge",
    "skills",
    "proficiency",
    "strong",
    "ability",
    "working",
    "required",
    "preferred",
    "hands",
    "prior",
    "plus",
    "years",
    "year",
}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9+#./-]+", text.lower())
    return {w.strip("./-") for w in words if len(w) >= 2 and w not in _STOPWORDS}


def _item_matches(pred: str, gold: str) -> bool:
    """True if predicted item semantically matches gold item."""
    p_low = " ".join(pred.lower().split())
    g_low = " ".join(gold.lower().split())
    if p_low == g_low or p_low in g_low or g_low in p_low:
        return True
    p_tok = _tokens(pred)
    g_tok = _tokens(gold)
    if not p_tok or not g_tok:
        return False
    inter = len(p_tok & g_tok)
    jaccard = inter / len(p_tok | g_tok)
    containment = inter / min(len(p_tok), len(g_tok))
    return jaccard >= 0.35 or containment >= 0.60


def _bipartite_prf(preds: list[str], golds: list[str]) -> tuple[int, float, float, float]:
    """Greedy 1-to-1 matching to compute (tp, precision, recall, f1)."""
    if not preds and not golds:
        return 0, 1.0, 1.0, 1.0
    if not preds or not golds:
        return 0, 0.0, 0.0, 0.0

    matched_gold: set[int] = set()
    tp = 0
    for pred in preds:
        for gi, gold in enumerate(golds):
            if gi not in matched_gold and _item_matches(pred, gold):
                matched_gold.add(gi)
                tp += 1
                break

    prec = tp / len(preds)
    rec = tp / len(golds)
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return tp, round(prec, 4), round(rec, 4), round(f1, 4)


def _count_cross_matches(preds: list[str], other_golds: list[str]) -> int:
    return sum(1 for p in preds if any(_item_matches(p, g) for g in other_golds))


@dataclass
class JDEvalResult:
    jd_id: str
    method: str = ""
    attempts: int = 1
    elapsed_s: float = 0.0
    req_p: float = 0.0
    req_r: float = 0.0
    req_f1: float = 0.0
    pref_p: float = 0.0
    pref_r: float = 0.0
    pref_f1: float = 0.0
    resp_p: float = 0.0
    resp_r: float = 0.0
    resp_f1: float = 0.0
    pref_leaked_into_req: int = 0
    req_demoted_to_pref: int = 0
    min_years_ok: bool = False
    degree_ok: bool = False
    seniority_ok: bool = False
    faithfulness: float = 0.0
    error: str | None = None
    notes: list[str] = field(default_factory=list)


def evaluate_suite(
    mode: str = "ollama",
    model: str | None = None,
    base_url: str | None = None,
    out_dir: Path | None = None,
    limit: int | None = None,
    jd_ids: list[str] | None = None,
) -> dict[str, Any]:
    jds = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    if jd_ids:
        wanted = set(jd_ids)
        jds = [jd for jd in jds if jd["id"] in wanted]
    if limit is not None:
        if limit < 0:
            raise ValueError(f"limit must be non-negative, got {limit}")
        jds = jds[:limit]

    cfg = get_config()
    resolved_model = model or cfg.model
    resolved_base_url = (base_url or cfg.base_url).rstrip("/")
    orig_generate = parser_mod.llm.generate_json

    if mode == "ollama":
        parser_mod.llm.generate_json = make_ollama_callable(
            base_url=resolved_base_url,
            model=resolved_model,
            think=cfg.think,
            max_tokens=cfg.max_tokens,
            timeout=cfg.timeout,
            server_retries=cfg.server_retries,
        )
    elif mode == "fallback":

        def _offline(*a, **kw):
            raise ConnectionRefusedError("Fallback-only benchmark mode")

        parser_mod.llm.generate_json = _offline
    else:
        raise ValueError(f"Unsupported mode: {mode!r}")

    results: list[JDEvalResult] = []
    try:
        for jd in jds:
            jd_id = jd["id"]
            gt = jd["ground_truth"]
            print(f"  [{mode}] Evaluating {jd_id} ...", end="", flush=True)
            t0 = time.perf_counter()
            res = JDEvalResult(jd_id=jd_id)
            try:
                received = receive_job_description(jd["raw_text"], title=jd["title"])
                parsed = parse_job_description(received.raw_text, title=received.cleaned_title)
                faith = check_faithfulness(parsed, received.raw_text)

                res.elapsed_s = round(time.perf_counter() - t0, 2)
                res.method = parsed.extraction_metadata.method
                res.attempts = parsed.extraction_metadata.attempts
                res.faithfulness = faith.faithfulness_score

                pred_req = [x.raw_quote or x.text for x in parsed.minimum_qualifications]
                pred_pref = [x.raw_quote or x.text for x in parsed.preferred_qualifications]
                pred_resp = [x.raw_quote or x.text for x in parsed.responsibilities]

                _, res.req_p, res.req_r, res.req_f1 = _bipartite_prf(
                    pred_req, gt["minimum_qualifications"]
                )
                _, res.pref_p, res.pref_r, res.pref_f1 = _bipartite_prf(
                    pred_pref, gt["preferred_qualifications"]
                )
                _, res.resp_p, res.resp_r, res.resp_f1 = _bipartite_prf(
                    pred_resp, gt["responsibilities"]
                )

                res.pref_leaked_into_req = _count_cross_matches(
                    pred_req, gt["preferred_qualifications"]
                )
                res.req_demoted_to_pref = _count_cross_matches(
                    pred_pref, gt["minimum_qualifications"]
                )

                res.min_years_ok = parsed.experience_requirement.min_years == gt["min_years"]
                res.degree_ok = parsed.degree_requirement.level == gt["degree_level"]
                res.seniority_ok = parsed.job_metadata.seniority == gt["seniority"]
            except Exception as exc:
                res.elapsed_s = round(time.perf_counter() - t0, 2)
                res.error = str(exc)

            results.append(res)
            print(
                f" req_F1={res.req_f1:.2f} pref_F1={res.pref_f1:.2f} "
                f"resp_F1={res.resp_f1:.2f} faith={res.faithfulness:.2f} "
                f"leak={res.pref_leaked_into_req} demote={res.req_demoted_to_pref} "
                f"[{res.elapsed_s:.1f}s]"
            )
    finally:
        parser_mod.llm.generate_json = orig_generate

    def avg(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    n = len(results)
    denom = n if n > 0 else 1
    summary: dict[str, Any] = {
        "mode": mode,
        "model": resolved_model if mode == "ollama" else "rule_based_fallback",
    }
    if mode == "ollama":
        summary["base_url"] = resolved_base_url
    summary.update(
        {
            "n_jds": n,
            "required_precision": avg([r.req_p for r in results]),
            "required_recall": avg([r.req_r for r in results]),
            "required_f1": avg([r.req_f1 for r in results]),
            "preferred_precision": avg([r.pref_p for r in results]),
            "preferred_recall": avg([r.pref_r for r in results]),
            "preferred_f1": avg([r.pref_f1 for r in results]),
            "responsibilities_f1": avg([r.resp_f1 for r in results]),
            "macro_field_f1": round(
                (
                    avg([r.req_f1 for r in results])
                    + avg([r.pref_f1 for r in results])
                    + avg([r.resp_f1 for r in results])
                )
                / 3.0,
                4,
            ),
            "total_pref_leaked_into_req": sum(r.pref_leaked_into_req for r in results),
            "total_req_demoted_to_pref": sum(r.req_demoted_to_pref for r in results),
            "min_years_accuracy": (
                round(sum(1 for r in results if r.min_years_ok) / denom, 4) if n else 0.0
            ),
            "degree_accuracy": (
                round(sum(1 for r in results if r.degree_ok) / denom, 4) if n else 0.0
            ),
            "seniority_accuracy": (
                round(sum(1 for r in results if r.seniority_ok) / denom, 4) if n else 0.0
            ),
            "avg_faithfulness": avg([r.faithfulness for r in results]),
            "avg_attempts": avg([float(r.attempts) for r in results]),
            "llm_success_count": sum(1 for r in results if r.method == "llm"),
            "fallback_count": sum(1 for r in results if r.method == "rule_based_fallback"),
        }
    )

    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        (out_dir / "per_jd.json").write_text(
            json.dumps([r.__dict__ for r in results], indent=2), encoding="utf-8"
        )
        (out_dir / "metrics.md").write_text(_render_md(summary, results), encoding="utf-8")

    return summary


def _render_md(summary: dict[str, Any], results: list[JDEvalResult]) -> str:
    req_f1 = summary["required_f1"]
    req_p = summary["required_precision"]
    req_r = summary["required_recall"]
    pref_f1 = summary["preferred_f1"]
    pref_p = summary["preferred_precision"]
    pref_r = summary["preferred_recall"]
    lines = [
        "# JD Parser Field-Level F1 Evaluation",
        "",
        (
            f"**Mode:** `{summary['mode']}`  |  "
            f"**Model:** `{summary['model']}`  |  "
            f"**JDs:** {summary['n_jds']}"
        ),
        "",
        "## Aggregate Field-Level Metrics",
        "",
        "| Metric | Score |",
        "|---|---|",
        f"| Required (`minimum_qualifications`) F1 | {req_f1:.1%} (P={req_p:.1%}, R={req_r:.1%}) |",
        (
            "| Preferred (`preferred_qualifications`) F1 | "
            f"{pref_f1:.1%} (P={pref_p:.1%}, R={pref_r:.1%}) |"
        ),
        f"| Responsibilities F1 | {summary['responsibilities_f1']:.1%} |",
        f"| Macro Field F1 | {summary['macro_field_f1']:.1%} |",
        f"| Preferred Leaked into Required | {summary['total_pref_leaked_into_req']} |",
        f"| Required Demoted to Preferred | {summary['total_req_demoted_to_pref']} |",
        f"| Min Years Accuracy | {summary['min_years_accuracy']:.1%} |",
        f"| Degree Level Accuracy | {summary['degree_accuracy']:.1%} |",
        f"| Seniority Accuracy | {summary['seniority_accuracy']:.1%} |",
        f"| Avg Faithfulness | {summary['avg_faithfulness']:.3f} |",
        f"| Avg Attempts | {summary['avg_attempts']:.2f} |",
        "",
        "## Per-JD Detail",
        "",
        (
            "| JD ID | Method | Att | Req F1 | Pref F1 | Resp F1 | "
            "Leak | Demote | Years | Deg | Faith |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.jd_id} | {r.method} | {r.attempts} | {r.req_f1:.2f} | {r.pref_f1:.2f} | "
            f"{r.resp_f1:.2f} | {r.pref_leaked_into_req} | {r.req_demoted_to_pref} | "
            f"{r.min_years_ok} | {r.degree_ok} | {r.faithfulness:.2f} |"
        )
    return "\n".join(lines)


def main() -> int:
    cfg = get_config()
    parser = argparse.ArgumentParser(description="Evaluate JD parser field-level F1.")
    parser.add_argument("--mode", choices=["ollama", "fallback"], default="ollama")
    parser.add_argument(
        "--model",
        default=None,
        help=f"Ollama model override (default from agents/.env: {cfg.model})",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help=f"Ollama base URL override (default from agents/.env: {cfg.base_url})",
    )
    parser.add_argument("--limit", type=int, default=None, help="Evaluate only the first N JDs.")
    parser.add_argument(
        "--jd-ids",
        nargs="+",
        default=None,
        help="Evaluate only the specified JD IDs.",
    )
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    out_dir = Path(args.out) if args.out else None
    resolved_model = (args.model or cfg.model) if args.mode == "ollama" else "rule_based_fallback"
    resolved_url = (args.base_url or cfg.base_url).rstrip("/")
    target = f" base_url={resolved_url}" if args.mode == "ollama" else ""
    print(f"\n[JD Parser Eval] mode={args.mode} model={resolved_model}{target} ...")
    summary = evaluate_suite(
        mode=args.mode,
        model=args.model,
        base_url=args.base_url,
        out_dir=out_dir,
        limit=args.limit,
        jd_ids=args.jd_ids,
    )

    print("\n[Summary]")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
