"""Live check of credential verification against a running server (M5).

    # 1. start the server with verification off, on a throwaway database:
    #    DATABASE_URL=sqlite:///./data/demo_m5.db UPLOAD_DIR=data/uploads_m5 \
    #      VERIFICATION_MODE=off uvicorn backend.app.main:app
    python -m evaluation.m5.live_check setup            # job, rubric, applications
    python -m evaluation.m5.live_check snapshot before
    # 2. restart the server with VERIFICATION_MODE=online, then:
    python -m evaluation.m5.live_check reverify
    python -m evaluation.m5.live_check snapshot after
    python -m evaluation.m5.live_check report

Needs Ollama for the model steps. Writes state and snapshots to data/eval/m5_live/.
"""

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

SAMPLES = Path("data/samples")
OUT = Path("data/eval/m5_live")
DEMO_CV = SAMPLES / "verification_demo.pdf"
STATE = OUT / "state.json"
LOW_CONFIDENCE = 0.5


def client(base: str) -> httpx.Client:
    return httpx.Client(base_url=base + "/api", timeout=60)


def wait(label: str, probe, timeout: float = 1800, every: float = 5):
    started = time.time()
    while time.time() - started < timeout:
        value = probe()
        if value:
            return value
        time.sleep(every)
    raise SystemExit(f"Timed out waiting for {label}")


def setup(http: httpx.Client) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    job = json.loads((SAMPLES / "job_backend.json").read_text(encoding="utf-8"))
    job_id = http.post("/jobs", json=job).raise_for_status().json()["id"]
    http.post(f"/jobs/{job_id}/rubric/generate").raise_for_status()
    rubric = wait(
        "the rubric",
        lambda: (r := http.get(f"/jobs/{job_id}/rubric").json())["status"] != "generating" and r,
    )
    print(f"rubric v{rubric['version']} ({rubric['status']}, source {rubric['source']})")
    approval = {"approved_by": "Live check"}
    http.post(f"/rubrics/{rubric['id']}/approve", json=approval).raise_for_status()
    http.post(f"/jobs/{job_id}/publish").raise_for_status()

    cvs = [DEMO_CV, *sorted(p for p in SAMPLES.glob("*.pdf") if p != DEMO_CV)]
    ids = {}
    for number, cv in enumerate(cvs, start=1):
        name = "Muhammad Musab Abdullah" if cv == DEMO_CV else cv.stem.replace("_", " ").title()
        reply = http.post(
            f"/jobs/{job_id}/applications",
            data={
                "full_name": name,
                "email": f"candidate{number}@example.com",
                "consent": "true",
                **({"github_url": "https://github.com/M-Musab-A-23"} if cv == DEMO_CV else {}),
            },
            files={"cv": (cv.name, cv.read_bytes(), "application/pdf")},
        )
        reply.raise_for_status()
        ids[cv.stem] = reply.json()["id"]
        print(f"applied {cv.name} as application {ids[cv.stem]}")
    STATE.write_text(json.dumps({"job_id": job_id, "applications": ids}), encoding="utf-8")

    def finished():
        rows = http.get(f"/jobs/{job_id}/applications").json()
        done = all(
            r["parse_status"] != "pending" and r["assessment_status"] in ("done", "failed")
            for r in rows
        )
        return rows if done and len(rows) == len(ids) else None

    rows = wait("the assessments", finished, timeout=3600, every=15)
    for row in rows:
        print(row["id"], row["parse_status"], row["assessment_status"], row["verification_status"])


def state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8"))


def snapshot(http: httpx.Client, name: str) -> None:
    info = state()
    job_id = info["job_id"]
    ranking = http.get(f"/jobs/{job_id}/ranking").json()
    groups = Counter(c["tie_group"] for c in ranking["candidates"] if c["tie_group"] is not None)
    per_application = {}
    for slug, app_id in info["applications"].items():
        body = http.get(f"/applications/{app_id}/assessment").json()
        scored = [d for d in body["dimensions"] if d["level"] is not None]
        per_application[slug] = {
            "application_id": app_id,
            "scored_dimensions": len(scored),
            "low_confidence_dimensions": sum(
                1 for d in scored if d["confidence"] is None or d["confidence"] < LOW_CONFIDENCE
            ),
            "fit_adjusted": body["fit_adjusted"],
            "rank": next(
                (c["rank"] for c in ranking["candidates"] if c["application_id"] == app_id), None
            ),
            "tier": next(
                (c["tier"] for c in ranking["candidates"] if c["application_id"] == app_id), None
            ),
            "confidences": {d["dimension_key"]: d["confidence"] for d in scored},
        }
    result = {
        "snapshot_id": ranking["snapshot_id"],
        "candidates": len(ranking["candidates"]),
        "largest_tie_group": max(groups.values(), default=0),
        "tie_groups": len(groups),
        "low_confidence_dimensions_total": sum(
            a["low_confidence_dimensions"] for a in per_application.values()
        ),
        "applications": per_application,
    }
    (OUT / f"{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        f"{name}: low-confidence dimensions {result['low_confidence_dimensions_total']}, "
        f"largest tie group {result['largest_tie_group']}, tie groups {result['tie_groups']}"
    )


def reverify(http: httpx.Client) -> None:
    app_id = state()["applications"][DEMO_CV.stem]
    http.post(f"/applications/{app_id}/verify").raise_for_status()

    def finished():
        v = http.get(f"/applications/{app_id}/verification").json()
        a = http.get(f"/applications/{app_id}/assessment").json()
        verified = v["status"] in ("done", "failed", "skipped")
        return v if verified and a["status"] in ("done", "failed") else None

    result = wait("verification and assessment", finished, timeout=1800, every=5)
    print("verification:", result["status"], result["counts"])
    time.sleep(8)  # the ranking refresh runs after the assessment


def report(http: httpx.Client) -> None:
    info = state()
    app_id = info["applications"][DEMO_CV.stem]
    body = http.get(f"/applications/{app_id}/verification").json()
    print(f"status {body['status']}, mode {body['mode']}, counts {body['counts']}\n")
    print("| claim | verdict | verifier | verdict | reason |\n|---|---|---|---|---|")
    for claim in body["claims"]:
        for result in claim["results"]:
            if result["verifier"] == "skill_from_code" and result["verdict"] == "unverifiable":
                continue
            print(
                f"| {claim['claim_id']} | {claim['verdict']} | {result['verifier']} | "
                f"{result['verdict']} | {result['reason']} |"
            )
    skipped = [
        c["claim_id"]
        for c in body["claims"]
        for r in c["results"]
        if r["verifier"] == "skill_from_code" and r["verdict"] == "unverifiable"
    ]
    print(f"\nskills not found in code (unverifiable): {', '.join(skipped)}")
    print("\nrequests per domain:")
    live = Counter(r["domain"] for r in body["requests"] if not r["cached"])
    cached = Counter(r["domain"] for r in body["requests"] if r["cached"])
    for domain in sorted(set(live) | set(cached)):
        print(f"  {domain}: {live[domain]} made, {cached[domain]} from cache")
    print("\nrequest log:")
    for r in body["requests"]:
        where = f"{r['domain']}{r['path']}"
        print(f"  {r['verifier']:16} {where} -> {r['status']} {r['elapsed_ms']} ms")
    for name in ("before", "after"):
        path = OUT / f"{name}.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            demo = data["applications"][DEMO_CV.stem]
            print(
                f"\n{name}: low-confidence dimensions (all candidates) "
                f"{data['low_confidence_dimensions_total']}, demo candidate "
                f"{demo['low_confidence_dimensions']} of {demo['scored_dimensions']} scored, "
                f"largest tie group {data['largest_tie_group']}, demo rank {demo['rank']} "
                f"({demo['tier']}), fit {demo['fit_adjusted']}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["setup", "snapshot", "reverify", "report"])
    parser.add_argument("name", nargs="?", default="snapshot")
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    with client(args.base) as http:
        if args.step == "setup":
            setup(http)
        elif args.step == "snapshot":
            snapshot(http, args.name)
        elif args.step == "reverify":
            reverify(http)
        else:
            report(http)


if __name__ == "__main__":
    sys.exit(main())
