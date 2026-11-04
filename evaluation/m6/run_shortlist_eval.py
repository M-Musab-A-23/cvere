"""Score the M6 ranking on the labelled set from a cached assessment run. No model calls.

    python -m evaluation.m6.run_shortlist_eval
    python -m evaluation.m6.run_shortlist_eval --run data/eval/m4_hybrid_3b
    python -m evaluation.m6.run_shortlist_eval --out data/eval/m6_shortlist --top 5

Reads the per-CV JSON files an M4 run saved (levels, confidences, flags, coverage), ranks them
with agents.ranking.rank, and compares with the intended order in labels.json. "Intended top"
means intended_rank <= --top (default 5). Writes metrics.json and metrics.md.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from agents.ranking.rank import INSUFFICIENT, CandidateInput, DimInput, rank_candidates

DEFAULT_RUN = Path("data/eval/m4_hybrid_3b")
DEFAULT_LABELS = Path("data/eval/labelled/labels.json")
DEFAULT_OUT = Path("data/eval/m6_shortlist")
FIXTURE_RUBRIC = Path(__file__).parent.parent / "m4" / "fixtures" / "rubric_backend.json"
KS = (3, 5)


def precision_recall_at_k(ranked: list, relevant: set, k: int) -> tuple[float, float]:
    """Precision: share of the first k that are relevant. Recall: share of all relevant found in
    the first k."""
    hits = len(set(ranked[:k]) & relevant)
    return hits / k, (hits / len(relevant) if relevant else 0.0)


def load_candidates(run_dir: Path, rubric: list[dict]) -> dict[str, CandidateInput]:
    """One CandidateInput per cached CV, keyed by slug. Application ids follow sorted slugs."""
    by_key = {d["key"]: d for d in rubric}
    out = {}
    for number, path in enumerate(sorted(run_dir.glob("*.json")), start=1):
        if path.name == "metrics.json":
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("error"):
            continue
        dims = [
            DimInput(
                o["dimension_key"],
                by_key[o["dimension_key"]]["name"],
                by_key[o["dimension_key"]]["weight"],
                o["level"],
                o["confidence"],
                by_key[o["dimension_key"]].get("must_have", False),
            )
            for o in record["outcomes"]
        ]
        out[path.stem] = CandidateInput(
            application_id=number,
            fit_adjusted=record["fit_adjusted"],
            coverage=record["coverage"],
            fit=record["overall_fit"],
            flags=record["flags"],
            dimensions=dims,
        )
    return out


def evaluate(candidates: dict[str, CandidateInput], labels: dict, top: int, target: int) -> dict:
    ranked = rank_candidates(list(candidates.values()), shortlist_target=target)
    slug_of = {c.application_id: slug for slug, c in candidates.items()}
    order = [slug_of[i["application_id"]] for i in ranked]
    relevant = {s for s in order if labels[s]["intended_rank"] <= top}
    result: dict = {
        "candidates": len(order),
        "top": top,
        "relevant": sorted(relevant),
        "shortlist_target": target,
        "at_k": {},
    }
    for k in KS:
        precision, recall = precision_recall_at_k(order, relevant, k)
        cut = ranked[k - 1] if k <= len(ranked) else None
        tied_at_cut = bool(
            cut
            and cut["tie_group"] is not None
            and k < len(ranked)
            and ranked[k]["tie_group"] == cut["tie_group"]
        )
        result["at_k"][k] = {
            "precision": precision,
            "recall": recall,
            "tie_straddles_cutoff": tied_at_cut,
        }
    suggested = [slug_of[i["application_id"]] for i in ranked if i["suggested"]]
    hits = len(set(suggested) & relevant)
    result["suggested"] = {
        "slugs": suggested,
        "count": len(suggested),
        "precision": hits / len(suggested) if suggested else None,
        "recall": hits / len(relevant) if relevant else None,
    }
    result["consider_with_gaps"] = [
        slug_of[i["application_id"]] for i in ranked if i.get("consider_with_gaps")
    ]
    result["tiers"] = dict(Counter(i["tier"] for i in ranked))
    result["relevant_insufficient"] = sorted(
        slug_of[i["application_id"]]
        for i in ranked
        if i["tier"] == INSUFFICIENT and slug_of[i["application_id"]] in relevant
    )
    result["stability"] = dict(Counter(i["stability"]["label"] for i in ranked))
    result["tie_groups"] = len({i["tie_group"] for i in ranked if i["tie_group"] is not None})
    result["rows"] = [
        {
            "rank": i["rank"],
            "slug": slug_of[i["application_id"]],
            "group": labels[slug_of[i["application_id"]]]["group"],
            "intended_rank": labels[slug_of[i["application_id"]]]["intended_rank"],
            "tier": i["tier"],
            "fit_adjusted": i["fit_adjusted"],
            "band": i["band"],
            "coverage": i["coverage"],
            "tie_group": i["tie_group"],
            "stability": i["stability"],
            "suggested": i["suggested"],
            "flags": sorted({f["type"] for f in i["flags"]}),
        }
        for i in ranked
    ]
    return result


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def render(result: dict, run: str) -> str:
    lines = [
        "# M6 shortlist evaluation",
        "",
        f"Cached run: `{run}` (no new model calls). {result['candidates']} candidates. "
        f"Intended top = intended_rank <= {result['top']}: {', '.join(result['relevant'])}.",
        "",
        "## Precision and recall",
        "",
        "Precision@k = intended-top candidates among the first k ranked / k. "
        f"Recall@k = those found / {len(result['relevant'])} (all intended-top).",
        "",
        "| k | precision | recall | a tie group straddles the cut-off |",
        "|---|---|---|---|",
    ]
    for k, row in result["at_k"].items():
        straddle = "yes" if row["tie_straddles_cutoff"] else "no"
        lines.append(f"| {k} | {_pct(row['precision'])} | {_pct(row['recall'])} | {straddle} |")
    s = result["suggested"]
    lines += [
        "",
        f"Suggested shortlist (target {result['shortlist_target']}): {s['count']} candidates, "
        f"precision {_pct(s['precision'])}, recall {_pct(s['recall'])}. "
        f"Suggested: {', '.join(s['slugs']) or 'none'}. "
        "Candidates with a must-have gap are never suggested; "
        f"consider, with gaps: {', '.join(result['consider_with_gaps']) or 'none'}.",
        "",
        "## Tier distribution",
        "",
        "| tier | candidates |",
        "|---|---|",
    ]
    for tier in ("strong_match", "possible_match", "insufficient_evidence", "unlikely_match"):
        lines.append(f"| {tier} | {result['tiers'].get(tier, 0)} |")
    lost = result["relevant_insufficient"]
    lines += [
        "",
        f"Intended-top candidates in insufficient_evidence: {len(lost)}"
        + (f" ({', '.join(lost)})" if lost else ""),
        "",
        "## Stability under +/-15% weight changes",
        "",
        "| label | candidates |",
        "|---|---|",
    ]
    for label in ("stable", "moderate", "sensitive"):
        lines.append(f"| {label} | {result['stability'].get(label, 0)} |")
    lines += [
        "",
        f"Tie groups: {result['tie_groups']}.",
        "",
        "## Ranking",
        "",
        "| rank | CV | group | intended | tier | fit | band | cov | tie | rank range | "
        "stability | suggested | flags |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in result["rows"]:
        st = r["stability"]
        lines.append(
            f"| {r['rank']} | {r['slug']} | {r['group']} | {r['intended_rank']} | {r['tier']} | "
            f"{r['fit_adjusted']} | {r['band'][0]}-{r['band'][1]} | {r['coverage']:.0%} | "
            f"{r['tie_group'] or ''} | {st['min_rank']}-{st['max_rank']} | {st['label']} | "
            f"{'yes' if r['suggested'] else ''} | {', '.join(r['flags'])} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--rubric", type=Path, default=FIXTURE_RUBRIC)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--target", type=int, default=5, help="job shortlist target")
    args = parser.parse_args()

    rubric = json.loads(args.rubric.read_text(encoding="utf-8"))["dimensions"]
    labels = json.loads(args.labels.read_text(encoding="utf-8"))
    candidates = load_candidates(args.run, rubric)
    missing = sorted(set(candidates) - set(labels))
    if missing:
        raise SystemExit(f"No labels for: {', '.join(missing)}")
    result = evaluate(candidates, labels, args.top, args.target)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "metrics.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    text = render(result, str(args.run))
    (args.out / "metrics.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
