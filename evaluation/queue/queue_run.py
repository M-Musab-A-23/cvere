"""Real check of the job queue: apply several CVs at once and watch the queue drain.

    # 1. a throwaway database and a server (Ollama must be running):
    #    DATABASE_URL=sqlite:///./data/queue_check.db alembic upgrade head
    #    DATABASE_URL=sqlite:///./data/queue_check.db UPLOAD_DIR=data/uploads_queue \
    #      VERIFICATION_MODE=offline uvicorn backend.app.main:app --port 8001
    # 2. run the check:
    python -m evaluation.queue.queue_run --db data/queue_check.db --cvs 6

It creates a job and approves a generated rubric, applies the CVs from data/eval/labelled at the
same moment from separate threads, asks for a second rubric a little later (the priority rule says
it must go ahead of the CVs still waiting), and waits until the queue is empty. Then it reads the
queue table and reports each job's wait, run time and attempts, whether any job failed, retried or
timed out, whether the jobs ran in priority order, and the total time.

Writes data/eval/m7_queue/report.json and report.md.
"""

import argparse
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx

CVS = Path("data/eval/labelled")
JOB = Path("data/samples/job_backend.json")
OUT = Path("data/eval/m7_queue")
PRIORITY = {"rubric": 30, "rank": 30, "parse": 20, "verify": 10, "assess": 10}
MODEL_LANE = {"parse", "rubric", "assess"}


def wait(label, probe, timeout, every=3.0):
    started = time.time()
    while time.time() - started < timeout:
        value = probe()
        if value:
            return value
        time.sleep(every)
    raise SystemExit(f"Timed out waiting for {label}")


def parse_time(value):
    return datetime.fromisoformat(value) if value else None


def read_jobs(db_path):
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    rows = connection.execute("SELECT * FROM queue_jobs ORDER BY id").fetchall()
    connection.close()
    return [dict(r) for r in rows]


def priority_violations(jobs):
    """Jobs that started while a job of the same lane and a higher priority had been waiting."""
    problems = []
    for job in jobs:
        started = parse_time(job["started_at"])
        if started is None:
            continue
        lane = job["kind"] in MODEL_LANE
        for other in jobs:
            if other["id"] == job["id"] or (other["kind"] in MODEL_LANE) != lane:
                continue
            if PRIORITY[other["kind"]] <= PRIORITY[job["kind"]]:
                continue
            created = parse_time(other["created_at"])
            other_start = parse_time(other["started_at"])
            # compare at one-second resolution: the table keeps whole seconds on SQLite
            if created and other_start and created < started and other_start > started:
                problems.append(
                    f"{job['kind']} #{job['id']} started at {started:%H:%M:%S} while "
                    f"{other['kind']} #{other['id']} had waited since {created:%H:%M:%S}"
                )
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", default="http://127.0.0.1:8001")
    parser.add_argument("--db", default="data/queue_check.db")
    parser.add_argument("--cvs", type=int, default=6)
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    http = httpx.Client(base_url=args.base + "/api", timeout=60)
    health = http.get("/health").json()
    print(f"server ok, model {health['llm_model']}, available {health['llm_available']}")
    if not health["llm_available"]:
        raise SystemExit("Ollama is not reachable from the server")

    job = json.loads(JOB.read_text(encoding="utf-8"))
    job_id = http.post("/jobs", json=job).raise_for_status().json()["id"]
    http.post(f"/jobs/{job_id}/rubric/generate").raise_for_status()
    rubric = wait(
        "the rubric",
        lambda: (r := http.get(f"/jobs/{job_id}/rubric").json())["status"] != "generating" and r,
        timeout=1200,
    )
    http.post(
        f"/rubrics/{rubric['id']}/approve", json={"approved_by": "Queue check"}
    ).raise_for_status()
    http.post(f"/jobs/{job_id}/publish").raise_for_status()
    print(f"job {job_id}, rubric v{rubric['version']} approved (source {rubric['source']})")

    cvs = sorted(CVS.glob("*.pdf"))[: args.cvs]
    barrier_start = time.time()

    def apply(item):
        number, cv = item
        began = time.time()
        reply = http.post(
            f"/jobs/{job_id}/applications",
            data={
                "full_name": cv.stem.replace("_", " ").title(),
                "email": f"queue{number}@example.com",
                "consent": "true",
            },
            files={"cv": (cv.name, cv.read_bytes(), "application/pdf")},
        )
        return cv.stem, reply.status_code, reply.json().get("id"), time.time() - began

    started_at = time.time()
    with ThreadPoolExecutor(max_workers=len(cvs)) as pool:
        futures = [pool.submit(apply, item) for item in enumerate(cvs, start=1)]
        results = [f.result() for f in futures]
    acknowledged = time.time() - started_at
    for name, status, app_id, seconds in results:
        print(f"applied {name}: HTTP {status}, application {app_id}, answered in {seconds:.2f}s")
    assert all(status == 202 for _, status, _, _ in results), "an application was not accepted"
    ids = {name: app_id for name, _, app_id, _ in results}

    samples = []
    second_rubric = None
    deadline = started_at + args.timeout
    while time.time() < deadline:
        queue = http.get("/jobs/queue").json()
        samples.append(
            {
                "t": round(time.time() - started_at, 1),
                "queued": queue["counts"]["queued"],
                "running": [f"{r['kind']}#{r['target_id']}" for r in queue["running"]],
                "elapsed": [round(r["elapsed_seconds"]) for r in queue["running"]],
            }
        )
        if second_rubric is None and time.time() - started_at > 15:
            second_rubric = http.post(f"/jobs/{job_id}/rubric/generate").json()
            print(f"asked for rubric v{second_rubric['id']} at t={samples[-1]['t']}s")
        rows = http.get(f"/jobs/{job_id}/applications").json()
        settled = (
            len(rows) == len(ids)
            and all(r["parse_status"] != "pending" for r in rows)
            and all(r["assessment_status"] in ("done", "failed") for r in rows)
            and queue["counts"]["queued"] == 0
            and queue["counts"]["running"] == 0
        )
        if settled:
            break
        time.sleep(5)
    else:
        raise SystemExit("The queue did not drain in time")
    total = time.time() - started_at
    rows = http.get(f"/jobs/{job_id}/applications").json()

    jobs = read_jobs(args.db)
    problems = priority_violations(jobs)
    failed = [j for j in jobs if j["status"] == "failed"]
    retried = [j for j in jobs if j["attempts"] > 1]
    timed_out = [j for j in jobs if "Timed out" in (j["last_error"] or "")]

    lines = [
        "# Job queue check",
        "",
        f"{len(cvs)} CVs applied at once; the CVs were all answered with 202 within "
        f"{acknowledged:.1f} s. Model {health['llm_model']}, assessment mode hybrid, "
        "verification offline.",
        "",
        f"Total time from the first application to an empty queue: {total:.0f} s "
        f"({total / 60:.1f} min).",
        "",
        "| # | kind | target | priority | waited (s) | ran (s) | attempts | status |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for j in jobs:
        created, started, finished = (
            parse_time(j["created_at"]),
            parse_time(j["started_at"]),
            parse_time(j["finished_at"]),
        )
        waited = (started - created).total_seconds() if started and created else None
        ran = (finished - started).total_seconds() if finished and started else None
        wait_s = "" if waited is None else round(waited)
        run_s = "" if ran is None else round(ran)
        lines.append(
            f"| {j['id']} | {j['kind']} | {j['target_id']} | {j['priority']} | "
            f"{wait_s} | {run_s} | {j['attempts']} | {j['status']} |"
        )
    order = [
        f"{j['kind']}#{j['target_id']}" for j in sorted(jobs, key=lambda j: j["started_at"] or "")
    ]
    lines += [
        "",
        "Order the jobs started in: " + ", then ".join(order),
        "",
        f"- failed jobs: {len(failed)}; jobs that needed a second attempt: {len(retried)}; "
        f"jobs that timed out: {len(timed_out)}",
        f"- jobs that started while a higher-priority job of the same worker was waiting: "
        f"{len(problems)}",
    ]
    lines += [f"  - {p}" for p in problems]
    lines += [
        "",
        "| application | parse | assessment | verification |",
        "|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['id']} | {row['parse_status']} | {row['assessment_status']} | "
            f"{row['verification_status']} |"
        )
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "report.json").write_text(
        json.dumps(
            {
                "total_seconds": round(total, 1),
                "acknowledged_within_seconds": round(acknowledged, 2),
                "jobs": jobs,
                "samples": samples,
                "priority_violations": problems,
                "failed": len(failed),
                "retried": len(retried),
                "timed_out": len(timed_out),
                "start": barrier_start,
            },
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    print("\n".join(lines))


if __name__ == "__main__":
    main()
