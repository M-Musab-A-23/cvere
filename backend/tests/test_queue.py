"""The job queue and its workers, driven with a fake clock and fake handlers. No real model."""

import threading
import time
from datetime import datetime, timedelta

import pytest

from backend.app import queue_service
from backend.app.db import SessionLocal
from backend.app.models import QueueJob, QueueKind, QueueStatus
from backend.app.worker import (
    Followup,
    Handler,
    JobCancelled,
    JobRunner,
    check_deadline,
    recover_jobs,
    wake_workers,
)

K = QueueKind


class FakeClock:
    """Seconds for the running-time limit, and a datetime for the timestamps; both move only when
    a test says so."""

    def __init__(self):
        self.seconds = 1_000.0
        self.start = datetime(2026, 1, 1, 12, 0, 0)

    def __call__(self) -> float:
        return self.seconds

    def now(self) -> datetime:
        return self.start + timedelta(seconds=self.seconds - 1_000.0)

    def advance(self, seconds: float) -> None:
        self.seconds += seconds


@pytest.fixture
def clock():
    return FakeClock()


def add(kind, target=1, **fields):
    with SessionLocal() as db:
        job = queue_service.enqueue(db, kind, target, **fields)
        db.commit()
        return job.id


def row(job_id) -> QueueJob:
    with SessionLocal() as db:
        job = db.get(QueueJob, job_id)
        db.expunge(job)
        return job


def runner(handlers, clock, kinds=tuple(K), **kwargs):
    return JobRunner(kinds, handlers, clock=clock, now=clock.now, **kwargs)


def recording(log, **overrides):
    """A handler for every kind that appends (kind, target) to `log`."""
    handlers = {}
    for kind in K:

        def run(ctx, kind=kind):
            log.append((kind.value, ctx.target_id))

        handlers[kind] = Handler(run=run)
    handlers.update({QueueKind(k): v for k, v in overrides.items()})
    return handlers


# ---------- priority ----------
def test_jobs_run_by_priority_then_oldest_first(clock):
    ids = [
        add(K.verify, 1),
        add(K.parse, 1),
        add(K.assess, 1),
        add(K.rank, 1),
        add(K.parse, 2),
        add(K.rubric, 1),
    ]
    log = []
    assert runner(recording(log), clock).drain() == 6
    assert log == [
        ("rank", 1),  # rubric and rank first, oldest of the two first
        ("rubric", 1),
        ("parse", 1),
        ("parse", 2),
        ("verify", 1),  # then verify and assess in the order they were queued
        ("assess", 1),
    ]
    assert all(row(i).status == QueueStatus.done for i in ids)


def test_priorities_follow_the_rules():
    p = queue_service.PRIORITY
    assert p[K.rubric] > p[K.parse] and p[K.rank] > p[K.parse]
    assert p[K.parse] > p[K.verify] and p[K.parse] > p[K.assess]
    assert p[K.rubric] > p[K.interview_kit] > p[K.parse]


def test_each_lane_takes_only_its_own_kinds(clock):
    for kind in K:
        add(kind, 7)
    log = []
    model = runner(recording(log), clock, kinds=queue_service.MODEL_LANE)
    other = runner(recording(log), clock, kinds=queue_service.OTHER_LANE)
    assert model.drain() == 4
    assert {k for k, _ in log} == {"parse", "rubric", "assess", "interview_kit"}
    log.clear()
    assert other.drain() == 4
    assert {k for k, _ in log} == {"verify", "rank", "expire_offers", "retention_sweep"}


def test_every_kind_belongs_to_exactly_one_lane():
    assert set(queue_service.MODEL_LANE).isdisjoint(queue_service.OTHER_LANE)
    assert {*queue_service.MODEL_LANE, *queue_service.OTHER_LANE} == set(K)
    # only the model lane makes model calls, and it has a single worker (see main.py)
    assert K.verify not in queue_service.MODEL_LANE and K.rank not in queue_service.MODEL_LANE


# ---------- timeouts ----------
def test_time_spent_waiting_in_the_queue_does_not_count_toward_the_timeout(clock):
    job_id = add(K.parse, 1)
    clock.advance(10_000)  # queued for hours; the limit is 100 seconds of running

    def run(ctx):
        clock.advance(50)  # 50 seconds of actual work
        check_deadline()

    runner({**recording([]), K.parse: Handler(run=run)}, clock, timeouts={K.parse: 100}).drain()
    job = row(job_id)
    assert job.status == QueueStatus.done and job.last_error is None


def test_a_job_that_runs_past_its_limit_times_out_and_is_tried_again(clock):
    job_id = add(K.parse, 1)

    def run(ctx):
        clock.advance(101)
        check_deadline()
        raise AssertionError("should have timed out")

    runner({**recording([]), K.parse: Handler(run=run)}, clock, timeouts={K.parse: 100}).run_one()
    job = row(job_id)
    assert job.status == QueueStatus.queued and job.attempts == 1
    assert "Timed out after 100 seconds" in job.last_error


def test_the_timeout_is_not_swallowed_by_broad_exception_handlers(clock):
    add(K.assess, 1)
    caught = []

    def run(ctx):
        clock.advance(500)
        try:
            check_deadline()
        except Exception:  # what the section agents do to fall back to simpler scoring
            caught.append(True)

    runner({**recording([]), K.assess: Handler(run=run)}, clock, timeouts={K.assess: 100}).run_one()
    assert caught == []


def test_check_deadline_does_nothing_outside_a_job():
    check_deadline()


# ---------- retry, then fail ----------
def test_a_failing_job_is_tried_again_once_and_then_fails(clock):
    job_id = add(K.assess, 5)
    calls = {"run": 0, "reset": 0, "fail": []}

    def run(ctx):
        calls["run"] += 1
        raise RuntimeError("model exploded")

    handler = Handler(
        run=run,
        reset=lambda ctx: calls.__setitem__("reset", calls["reset"] + 1),
        fail=lambda ctx, error: calls["fail"].append((ctx.target_id, error)),
    )
    r = runner({**recording([]), K.assess: handler}, clock)

    r.run_one()
    job = row(job_id)
    assert (job.status, job.attempts, job.max_attempts) == (QueueStatus.queued, 1, 2)
    assert job.last_error == "RuntimeError: model exploded"
    assert calls == {"run": 1, "reset": 1, "fail": []}

    r.run_one()
    job = row(job_id)
    assert (job.status, job.attempts) == (QueueStatus.failed, 2)
    assert job.finished_at is not None
    assert calls["run"] == 2 and calls["reset"] == 1
    assert calls["fail"] == [(5, "RuntimeError: model exploded")]
    assert r.run_one() is None  # a failed job is not taken again


def test_a_job_that_succeeds_on_the_second_attempt_is_done(clock):
    job_id = add(K.parse, 1)
    attempts = []

    def run(ctx):
        attempts.append(ctx.attempt)
        if ctx.attempt == 1:
            raise RuntimeError("flaky")

    runner({**recording([]), K.parse: Handler(run=run)}, clock).drain()
    assert attempts == [1, 2] and row(job_id).status == QueueStatus.done


def test_a_failure_hook_can_continue_the_pipeline(clock):
    add(K.verify, 3)
    log = []

    def boom(ctx):
        raise RuntimeError("blocked")

    verify = Handler(run=boom, fail=lambda ctx, e: Followup(K.assess, ctx.target_id))
    runner(recording(log, verify=verify), clock).drain()
    assert log == [("assess", 3)]


def test_a_cancelled_job_is_marked_cancelled_not_failed(clock):
    job_id = add(K.assess, 9)

    def run(ctx):
        raise JobCancelled("application deleted")

    runner({**recording([]), K.assess: Handler(run=run)}, clock).drain()
    job = row(job_id)
    assert job.status == QueueStatus.cancelled and job.last_error == "application deleted"


# ---------- restart recovery ----------
def test_jobs_left_running_are_requeued_or_failed_on_restart(clock):
    fresh = add(K.parse, 1)
    spent = add(K.assess, 2)
    waiting = add(K.verify, 3)
    finished = add(K.rank, 4)
    with SessionLocal() as db:
        db.get(QueueJob, fresh).status = QueueStatus.running
        db.get(QueueJob, fresh).attempts = 1
        db.get(QueueJob, spent).status = QueueStatus.running
        db.get(QueueJob, spent).attempts = 2
        db.get(QueueJob, finished).status = QueueStatus.done
        db.commit()
    seen = {"reset": [], "fail": []}
    handlers = {
        kind: Handler(
            run=lambda ctx: None,
            reset=lambda ctx: seen["reset"].append((ctx.kind.value, ctx.target_id)),
            fail=lambda ctx, error: seen["fail"].append((ctx.kind.value, ctx.target_id, error)),
        )
        for kind in K
    }

    assert recover_jobs(handlers, now=clock.now) == {"requeued": 1, "failed": 1}

    assert row(fresh).status == QueueStatus.queued and row(fresh).started_at is None
    failed = row(spent)
    assert failed.status == QueueStatus.failed
    assert failed.last_error == "Interrupted by server restart" and failed.finished_at
    assert row(waiting).status == QueueStatus.queued and row(finished).status == QueueStatus.done
    assert seen["reset"] == [("parse", 1)]
    assert seen["fail"] == [("assess", 2, "Interrupted by server restart")]
    assert recover_jobs(handlers, now=clock.now) == {"requeued": 0, "failed": 0}


def test_a_requeued_interrupted_job_runs_again_on_its_last_attempt(clock):
    job_id = add(K.parse, 1)
    with SessionLocal() as db:
        db.get(QueueJob, job_id).status = QueueStatus.running
        db.get(QueueJob, job_id).attempts = 1
        db.commit()
    log = []
    recover_jobs(recording(log), now=clock.now)
    runner(recording(log), clock).drain()
    assert log == [("parse", 1)]
    job = row(job_id)
    assert job.status == QueueStatus.done and job.attempts == 2


# ---------- duplicate protection ----------
def test_enqueueing_the_same_kind_and_target_returns_the_job_already_waiting():
    first = add(K.assess, 4)
    assert add(K.assess, 4) == first
    assert add(K.assess, 5) != first  # another target
    assert add(K.verify, 4) != first  # another kind
    with SessionLocal() as db:
        assert db.query(QueueJob).filter_by(kind=K.assess, target_id=4).count() == 1


def test_a_running_job_also_blocks_a_duplicate_but_a_finished_one_does_not():
    first = add(K.assess, 4)
    with SessionLocal() as db:
        db.get(QueueJob, first).status = QueueStatus.running
        db.commit()
    assert add(K.assess, 4) == first
    with SessionLocal() as db:
        db.get(QueueJob, first).status = QueueStatus.done
        db.commit()
    again = add(K.assess, 4)
    assert again != first and row(again).status == QueueStatus.queued


# ---------- chaining ----------
def test_the_pipeline_chains_parse_verify_assess_rank_in_priority_order(clock):
    log = []

    def step(next_kind):
        def run(ctx):
            log.append((ctx.kind.value, ctx.target_id))
            return Followup(next_kind, ctx.target_id) if next_kind else None

        return Handler(run=run)

    handlers = {
        K.parse: step(K.verify),
        K.verify: step(K.assess),
        K.assess: step(K.rank),
        K.rank: step(None),
        K.rubric: step(None),
    }
    add(K.parse, 1)
    add(K.parse, 2)
    runner(handlers, clock).drain()
    assert log == [
        ("parse", 1),
        ("parse", 2),  # both CVs are acknowledged before any slow step
        ("verify", 1),
        ("verify", 2),
        ("assess", 1),
        ("rank", 1),  # a ranking waits for no one
        ("assess", 2),
        ("rank", 2),
    ]


def test_the_next_job_is_added_in_the_same_step_that_marks_one_done(clock):
    job_id = add(K.parse, 1)
    handlers = {**recording([]), K.parse: Handler(run=lambda ctx: Followup(K.verify, 1))}
    runner(handlers, clock, kinds=(K.parse,)).run_one()
    with SessionLocal() as db:
        assert db.get(QueueJob, job_id).status == QueueStatus.done
        follow = db.query(QueueJob).filter_by(kind=K.verify, target_id=1).one()
        assert follow.status == QueueStatus.queued and follow.priority == 10


# ---------- positions and statistics ----------
def test_queue_positions_count_within_each_lane():
    parse_a, parse_b = add(K.parse, 1), add(K.parse, 2)
    assess = add(K.assess, 1)
    verify, rank = add(K.verify, 1), add(K.rank, 1)
    rubric = add(K.rubric, 1)
    with SessionLocal() as db:
        where = queue_service.positions(db)
    assert [where[i] for i in (rubric, parse_a, parse_b, assess)] == [1, 2, 3, 4]
    assert [where[i] for i in (rank, verify)] == [1, 2]


def test_stats_count_by_status_and_kind_and_report_the_running_job(clock):
    running = add(K.parse, 1)
    add(K.parse, 2)
    add(K.assess, 1)
    add(K.verify, 1)
    done = add(K.rank, 1)
    with SessionLocal() as db:
        db.get(QueueJob, running).status = QueueStatus.running
        db.get(QueueJob, running).started_at = clock.now() - timedelta(seconds=42)
        db.get(QueueJob, done).status = QueueStatus.done
        db.commit()
        data = queue_service.stats(db, now=clock.now())
    assert data["counts"] == {"queued": 3, "running": 1, "done": 1, "failed": 0, "cancelled": 0}
    assert data["by_kind"]["parse"]["queued"] == 1 and data["by_kind"]["parse"]["running"] == 1
    assert data["model"]["busy"] is True and data["model"]["queued"] == 2
    assert data["model"]["running"]["id"] == running
    assert data["model"]["running"]["elapsed_seconds"] == 42
    assert [r["lane"] for r in data["running"]] == ["model"]


def test_current_jobs_prefers_the_running_job_and_gives_the_position():
    add(K.parse, 1)
    mine = add(K.parse, 2)
    kinds = (K.parse, K.verify, K.assess)
    with SessionLocal() as db:
        found = queue_service.current_jobs(db, kinds, [2, 3])
    assert set(found) == {2}
    assert found[2]["id"] == mine and found[2]["queue_position"] == 2
    verifying = add(K.verify, 2)  # two jobs for one target: the running one is shown
    with SessionLocal() as db:
        db.get(QueueJob, verifying).status = QueueStatus.running
        db.commit()
        found = queue_service.current_jobs(db, kinds, [2])
    assert found[2]["id"] == verifying and found[2]["status"] == "running"
    assert found[2]["queue_position"] is None


# ---------- the worker thread ----------
def test_a_worker_thread_runs_jobs_when_woken_and_shuts_down_cleanly():
    done = threading.Event()
    handlers = {kind: Handler(run=lambda ctx: done.set()) for kind in K}
    r = JobRunner((K.rank,), handlers, idle_wait=30.0, name="test")  # polls only every 30 s
    r.start()
    try:
        add(K.rank, 1)
        wake_workers()
        assert done.wait(5), "the worker did not wake up"
    finally:
        started = time.monotonic()
        assert r.stop(timeout=5) is True
    assert time.monotonic() - started < 5
    assert r._thread is None


def test_stop_leaves_a_job_that_will_not_finish_for_the_next_start_to_recover():
    entered, release = threading.Event(), threading.Event()

    def run(ctx):
        entered.set()
        release.wait(10)

    handlers = {kind: Handler(run=run) for kind in K}
    r = JobRunner((K.rank,), handlers, idle_wait=0.05, name="test")
    job_id = add(K.rank, 1)
    r.start()
    assert entered.wait(5)
    try:
        assert r.stop(timeout=0.1) is False  # still inside the job
        assert row(job_id).status == QueueStatus.running
    finally:
        release.set()
    deadline = time.monotonic() + 5
    while row(job_id).status != QueueStatus.done and time.monotonic() < deadline:
        time.sleep(0.05)  # the thread finishes the job and exits on its own
    assert row(job_id).status == QueueStatus.done


def test_stopping_a_worker_that_never_started_is_harmless():
    assert JobRunner((K.rank,), {}, name="idle").stop() is True


def test_model_calls_never_overlap_with_the_production_workers(monkeypatch):
    """The real worker setup: parse, rubric and assess jobs share one worker, so a model call
    (stood in for here by the handler body) never runs beside another, while verify and rank jobs
    run on the other worker at the same time."""
    from backend.app import handlers as real

    active = {"model": 0, "peak": 0, "other_during_model": 0}
    guard = threading.Lock()
    finished = threading.Semaphore(0)

    def model_job(ctx):
        with guard:
            active["model"] += 1
            active["peak"] = max(active["peak"], active["model"])
        time.sleep(0.05)
        with guard:
            active["model"] -= 1
        finished.release()

    def other_job(ctx):
        with guard:
            active["other_during_model"] += active["model"]
        time.sleep(0.02)
        finished.release()

    fakes = {
        K.parse: Handler(run=model_job),
        K.rubric: Handler(run=model_job),
        K.assess: Handler(run=model_job),
        K.verify: Handler(run=other_job),
        K.rank: Handler(run=other_job),
    }
    monkeypatch.setattr(real, "HANDLERS", fakes)
    runners = real.build_runners()
    assert [r.kinds for r in runners] == [queue_service.MODEL_LANE, queue_service.OTHER_LANE]
    for target in range(4):
        add(K.parse, target)
        add(K.assess, target)
        add(K.verify, target)
    for r in runners:
        r.start()
    try:
        wake_workers()
        for _ in range(12):
            assert finished.acquire(timeout=10)
    finally:
        for r in runners:
            assert r.stop(timeout=5)
    assert active["peak"] == 1
    assert active["other_during_model"] > 0  # the second worker ran beside the model worker
