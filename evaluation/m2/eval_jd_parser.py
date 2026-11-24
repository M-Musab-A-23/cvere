"""Field-level F1 benchmark for the JD Receiver & Parser on 10 hand-labelled JDs.

Measures:
  - Required (minimum_qualifications) Precision, Recall, F1
  - Preferred (preferred_qualifications) Precision, Recall, F1
  - Responsibilities Precision, Recall, F1
  - Cross-section mislabeling rates (preferred leaked into required, required demoted to preferred)
  - Scalar accuracy (min_years, degree_level, seniority)
  - Grounding Faithfulness Score

Usage:
    python -m evaluation.m2.eval_jd_parser --mode gemini --out data/eval/jd_parser_gemini
    python -m evaluation.m2.eval_jd_parser --mode fallback --out data/eval/jd_parser_fallback
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx
from dotenv import load_dotenv

from agents.rubric import parser as parser_mod
from agents.rubric.grounding import check_faithfulness
from agents.rubric.parser import parse_job_description
from agents.rubric.receiver import receive_job_description

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "jd_parser_labelled.json"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into",
    "is", "of", "on", "or", "the", "to", "with", "using", "experience", "knowledge",
    "skills", "proficiency", "strong", "ability", "working", "required", "preferred",
    "hands", "prior", "plus", "years", "year",
}


def _tokens(text: str) -> Set[str]:
    words = re.findall(r"[a-z0-9+#./-]+", text.lower())
    return {w.strip("./-") for w in words if len(w) >= 2 and w not in _STOPWORDS}


def _item_matches(pred: str, gold: str) -> bool:
    """True if predicted item semantically matches gold item (>= 0.45 token overlap or high containment)."""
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


def _bipartite_prf(preds: List[str], golds: List[str]) -> Tuple[int, float, float, float]:
    """Greedy 1-to-1 matching to compute (tp, precision, recall, f1)."""
    if not preds and not golds:
        return 0, 1.0, 1.0, 1.0
    if not preds or not golds:
        return 0, 0.0, 0.0, 0.0

    matched_gold: Set[int] = set()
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


def _count_cross_matches(preds: List[str], other_golds: List[str]) -> int:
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
    error: Optional[str] = None
    notes: List[str] = field(default_factory=list)


def _make_gemini_callable(api_key: str, model: str):
    """Create a drop-in replacement for parser_mod.llm.generate_json backed by Gemini REST API."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def _call(prompt: str, system: Optional[str] = None, temperature: float = 0.1, timeout: float = 180.0) -> str:
        payload: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}

        for retry_idx in range(3):
            resp = httpx.post(
                url,
                headers={"x-goog-api-key": api_key},
                json=payload,
                timeout=timeout,
            )
            if resp.status_code in (429, 503) and retry_idx < 2:
                time.sleep(10.0 * (retry_idx + 1))
                continue
            resp.raise_for_status()
            break
        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"Gemini returned no candidates: {data}")
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(part.get("text", "") for part in parts)

    return _call


def _load_gemini_key() -> Optional[str]:
    for env_path in (Path("agents/.env"), Path(".env"), Path("backend/.env")):
        if env_path.is_file():
            load_dotenv(env_path, override=False)
    return os.environ.get("GEMINI_API_KEY")


def evaluate_suite(mode: str, model: str, out_dir: Optional[Path] = None) -> Dict[str, Any]:
    jds = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    orig_generate = parser_mod.llm.generate_json

    if mode == "gemini":
        api_key = _load_gemini_key()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY not found in agents/.env, .env, or environment")
        parser_mod.llm.generate_json = _make_gemini_callable(api_key, model)
    else:
        def _offline(*a, **kw):
            raise ConnectionRefusedError("Fallback-only benchmark mode")
        parser_mod.llm.generate_json = _offline

    results: List[JDEvalResult] = []
    try:
        for jd in jds:
            jd_id = jd["id"]
            gt = jd["ground_truth"]
            print(f"  [{mode}] Evaluating {jd_id} ...", end="", flush=True)
            t0 = time.perf_counter()
            res = JDEvalResult(jd_id=jd_id)
            try:
                received = receive_job_description(jd["raw_text"], title=jd["title"])
                parsed = parse_job_description(received.clean_text, title=received.cleaned_title)
                faith = check_faithfulness(parsed, received.clean_text)

                res.elapsed_s = round(time.perf_counter() - t0, 2)
                res.method = parsed.extraction_metadata.method
                res.attempts = parsed.extraction_metadata.attempts
                res.faithfulness = faith.faithfulness_score

                pred_req = [x.raw_quote or x.text for x in parsed.minimum_qualifications]
                pred_pref = [x.raw_quote or x.text for x in parsed.preferred_qualifications]
                pred_resp = [x.raw_quote or x.text for x in parsed.responsibilities]

                _, res.req_p, res.req_r, res.req_f1 = _bipartite_prf(pred_req, gt["minimum_qualifications"])
                _, res.pref_p, res.pref_r, res.pref_f1 = _bipartite_prf(pred_pref, gt["preferred_qualifications"])
                _, res.resp_p, res.resp_r, res.resp_f1 = _bipartite_prf(pred_resp, gt["responsibilities"])

                res.pref_leaked_into_req = _count_cross_matches(pred_req, gt["preferred_qualifications"])
                res.req_demoted_to_pref = _count_cross_matches(pred_pref, gt["minimum_qualifications"])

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
                f"leak={res.pref_leaked_into_req} demote={res.req_demoted_to_pref} [{res.elapsed_s:.1f}s]"
            )
            if mode == "gemini":
                time.sleep(1.0)
    finally:
        parser_mod.llm.generate_json = orig_generate

    def avg(vals: List[float]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    n = len(results)
    summary = {
        "mode": mode,
        "model": model if mode == "gemini" else "rule_based_fallback",
        "n_jds": n,
        "required_precision": avg([r.req_p for r in results]),
        "required_recall": avg([r.req_r for r in results]),
        "required_f1": avg([r.req_f1 for r in results]),
        "preferred_precision": avg([r.pref_p for r in results]),
        "preferred_recall": avg([r.pref_r for r in results]),
        "preferred_f1": avg([r.pref_f1 for r in results]),
        "responsibilities_f1": avg([r.resp_f1 for r in results]),
        "macro_field_f1": round(
            (avg([r.req_f1 for r in results]) + avg([r.pref_f1 for r in results]) + avg([r.resp_f1 for r in results])) / 3.0,
            4,
        ),
        "total_pref_leaked_into_req": sum(r.pref_leaked_into_req for r in results),
        "total_req_demoted_to_pref": sum(r.req_demoted_to_pref for r in results),
        "min_years_accuracy": round(sum(1 for r in results if r.min_years_ok) / n, 4),
        "degree_accuracy": round(sum(1 for r in results if r.degree_ok) / n, 4),
        "seniority_accuracy": round(sum(1 for r in results if r.seniority_ok) / n, 4),
        "avg_faithfulness": avg([r.faithfulness for r in results]),
        "avg_attempts": avg([float(r.attempts) for r in results]),
        "llm_success_count": sum(1 for r in results if r.method == "llm"),
        "fallback_count": sum(1 for r in results if r.method == "rule_based_fallback"),
    }

    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        (out_dir / "per_jd.json").write_text(
            json.dumps([r.__dict__ for r in results], indent=2), encoding="utf-8"
        )
        (out_dir / "metrics.md").write_text(_render_md(summary, results), encoding="utf-8")

    return summary


def _render_md(summary: Dict[str, Any], results: List[JDEvalResult]) -> str:
    lines = [
        "# JD Parser Field-Level F1 Evaluation",
        "",
        f"**Mode:** `{summary['mode']}`  |  **Model:** `{summary['model']}`  |  **JDs:** {summary['n_jds']}",
        "",
        "## Aggregate Field-Level Metrics",
        "",
        "| Metric | Score |",
        "|---|---|",
        f"| Required (`minimum_qualifications`) F1 | {summary['required_f1']:.1%} (P={summary['required_precision']:.1%}, R={summary['required_recall']:.1%}) |",
        f"| Preferred (`preferred_qualifications`) F1 | {summary['preferred_f1']:.1%} (P={summary['preferred_precision']:.1%}, R={summary['preferred_recall']:.1%}) |",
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
        "| JD ID | Method | Att | Req F1 | Pref F1 | Resp F1 | Leak | Demote | Years | Deg | Faith |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.jd_id} | {r.method} | {r.attempts} | {r.req_f1:.2f} | {r.pref_f1:.2f} | {r.resp_f1:.2f} | "
            f"{r.pref_leaked_into_req} | {r.req_demoted_to_pref} | {r.min_years_ok} | {r.degree_ok} | {r.faithfulness:.2f} |"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate JD parser field-level F1.")
    parser.add_argument("--mode", choices=["gemini", "fallback"], default="gemini")
    parser.add_argument("--model", default=DEFAULT_GEMINI_MODEL)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    out_dir = Path(args.out) if args.out else None
    print(f"\n[JD Parser Eval] mode={args.mode} model={args.model} ...")
    summary = evaluate_suite(args.mode, args.model, out_dir=out_dir)

    print("\n[Summary]")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
