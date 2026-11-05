"""Workers that take jobs from the queue and run them.

Two workers run in the app lifespan, one per lane (see `queue_service`): the model lane, which
makes every model call, one job at a time, and a second one for the jobs that never call the
model. `JobRunner.run_one` does one job and is what the tests drive, with a fake clock and fake
handlers; `start` and `stop` run it on a thread.

Timeouts. Each kind of job has a limit for the time it is actually running. The clock starts when
a worker takes the job, never when it was queued, so a long queue cannot time a job out. Python
cannot stop a running thread, so the limit is cooperative: code that does slow work calls
`check_deadline()` between its steps (the model client does before each call), and the job fails
with "Timed out" when the limit has passed. A job that fails, times out or raises is queued again
until it has used its attempts (2 by default), then it fails and its handler records the failure on
the application or rubric.

Chaining. A handler returns the job that follows it (parse -> verify -> assess -> rank). The runner
marks the job done and adds the next one in one transaction, so a stop between the two steps
cannot lose the pipeline.
"""

import logging
import threading
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import queue_service
from .config import settings
from .db import SessionLocal
from .errors import redact_paths
from .models import QueueJob, QueueKind, QueueStatus

logger = logging.getLogger(__name__)


def default_timeouts() -> dict[QueueKind, float]:
    """Seconds a job may spend running (not queued), per kind, from the settings."""
    return {
        QueueKind.parse: float(settings.job_timeout_parse),
        QueueKind.rubric: float(settings.job_timeout_rubric),
        QueueKind.assess: float(settings.job_timeout_assess),
        QueueKind.verify: float(settings.job_timeout_verify),
        QueueKind.rank: float(settings.job_timeout_rank),
        QueueKind.interview_kit: float(settings.job_timeout_interview_kit),
        QueueKind.expire_offers: float(settings.job_timeout_expire_offers),
        QueueKind.retention_sweep: float(settings.job_timeout_retention_sweep),
    }


PERIODIC_SECONDS = 600.0  # how often a lane looks for its daily jobs
IDLE_WAIT_SECONDS = 2.0  # how long an idle worker sleeps before looking at the queue again


class JobTimeout(BaseException):
    """Raised by `check_deadline`. A BaseException so the broad `except Exception` blocks in the
    code it interrupts (which fall back to simpler scoring) cannot swallow it."""


class JobCancelled(Exception):
    """A handler raises this when the job no longer applies (its target was deleted)."""


@dataclass
class Followup:
    """The job to add when this one finishes."""

    kind: QueueKind | str
    target_id: int
    payload: dict = field(default_factory=dict)


@dataclass
class JobContext:
    job_id: int
    kind: QueueKind
    target_id: int
    attempt: int
    max_attempts: int
    payload: dict


@dataclass
class Handler:
    """What the worker does for one kind of job.

    run     does the work; raise to fail the attempt; return the follow-up job(s), if any.
    fail    called once when the job has failed for good; records it on the target. May return a
            follow-up (verification failing must not stop the assessment).
    reset   called when a failed attempt is queued again, to put the target back to "pending".
    """

    run: Callable[[JobContext], Followup | list[Followup] | None]
    fail: Callable[[JobContext, str], Followup | list[Followup] | None] | None = None
    reset: Callable[[JobContext], None] | None = None


_deadline: ContextVar[tuple[float, float, Callable[[], float]] | None] = ContextVar(
    "job_deadline", default=None
)


def check_deadline() -> None:
    """Raise JobTimeout if the job running in this thread has used up its running time."""
    state = _deadline.get()
    if state is not None:
        limit, deadline, clock = state
        if clock() > deadline:
            raise JobTimeout(f"Timed out after {limit:g} seconds of running")


_wake_events: list[threading.Event] = []
_wake_lock = threading.Lock()


def wake_workers() -> None:
    """Tell idle workers to look at the queue now. Call it after committing new jobs."""
    with _wake_lock:
        for event in _wake_events:
            event.set()


def _as_list(result) -> list[Followup]:
    if result is None:
        return []
    return list(result) if isinstance(result, (list, tuple)) else [result]


class JobRunner:
    def __init__(
        self,
        kinds: tuple[QueueKind, ...],
        handlers: dict[QueueKind, Handler],
        session_factory: Callable[[], Session] = SessionLocal,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = queue_service.utcnow,
        timeouts: dict[QueueKind, float] | None = None,
        idle_wait: float = IDLE_WAIT_SECONDS,
        name: str = "jobs",
        periodic: Callable[[Session, datetime], None] | None = None,
    ):
        self.kinds = kinds
        self.handlers = handlers
        self.session_factory = session_factory
        self.clock = clock
        self.now = now
        self.timeouts = {**default_timeouts(), **(timeouts or {})}
        self.idle_wait = idle_wait
        self.name = name
        # called now and then with a session and the time, to add the daily jobs of this lane
        self.periodic = periodic
        self._last_periodic = float("-inf")
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None

    # ----- one job -----
    def run_one(self) -> QueueJob | None:
        """Take the next job of this runner's lane and run it. Returns the finished job row (a
        detached copy of its final state), or None when the queue had nothing for this lane."""
        with self.session_factory() as db:
            job = queue_service.claim_next(db, self.kinds, self.now())
            if job is None:
                db.rollback()
                return None
            db.commit()
            context = JobContext(
                job.id, job.kind, job.target_id, job.attempts, job.max_attempts, dict(job.payload)
            )
        try:
            self._execute(context)
        except Exception:  # never let one job stop the worker
            logger.exception("Job %s (%s) could not be settled", context.job_id, context.kind)
        with self.session_factory() as db:
            final = db.get(QueueJob, context.job_id)
            db.expunge(final)
            return final

    def _execute(self, context: JobContext) -> None:
        handler = self.handlers[context.kind]
        limit = self.timeouts[context.kind]
        token = _deadline.set((limit, self.clock() + limit, self.clock))
        error = None
        followups: list[Followup] = []
        cancelled = None
        try:
            followups = _as_list(handler.run(context))
        except JobCancelled as exc:
            cancelled = str(exc) or "Cancelled"
        except JobTimeout as exc:
            error = str(exc)
            logger.error("Job %s (%s) %s", context.job_id, context.kind.value, error)
        except Exception as exc:
            error = redact_paths(f"{type(exc).__name__}: {exc}")
            logger.exception("Job %s (%s) failed", context.job_id, context.kind.value)
        finally:
            _deadline.reset(token)

        with self.session_factory() as db:
            job = db.get(QueueJob, context.job_id)
            retry = False
            if cancelled is not None:
                queue_service.mark_cancelled(job, cancelled, self.now())
            elif error is None:
                queue_service.mark_done(job, self.now())
                db.flush()  # a follow-up of this kind must not be taken for a duplicate of it
                for item in followups:
                    queue_service.enqueue(
                        db, item.kind, item.target_id, item.payload, now=self.now()
                    )
            else:
                retry = queue_service.fail_or_retry(job, error, self.now())
            db.commit()
        if error is None:
            if followups:
                wake_workers()
            return
        if retry:
            self._call(handler.reset, context)
            wake_workers()
            return
        followups = _as_list(self._call(handler.fail, context, error))
        if followups:
            with self.session_factory() as db:
                for item in followups:
                    queue_service.enqueue(
                        db, item.kind, item.target_id, item.payload, now=self.now()
                    )
                db.commit()
            wake_workers()

    @staticmethod
    def _call(function, *args):
        if function is None:
            return None
        try:
            return function(*args)
        except Exception:
            logger.exception("A job hook failed")
            return None

    # ----- many jobs -----
    def drain(self, limit: int = 10_000) -> int:
        """Run jobs until the lane has none left. For tests and scripts; returns how many ran."""
        count = 0
        while count < limit and self.run_one() is not None:
            count += 1
        return count

    # ----- thread -----
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        with _wake_lock:
            _wake_events.append(self._wake)
        self._thread = threading.Thread(target=self._loop, name=f"cvere-{self.name}", daemon=True)
        self._thread.start()

    def run_periodic(self) -> None:
        """Let the lane add its daily jobs (a no-op without a `periodic` hook)."""
        if self.periodic is None:
            return
        with self.session_factory() as db:
            self.periodic(db, self.now())
            db.commit()
        wake_workers()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                if self.periodic and self.clock() - self._last_periodic >= PERIODIC_SECONDS:
                    self._last_periodic = self.clock()
                    self.run_periodic()
                ran = self.run_one() is not None
            except Exception:
                logger.exception("Worker %s hit an error", self.name)
                ran = False
            if not ran:
                self._wake.wait(self.idle_wait)

    def stop(self, timeout: float = 10.0) -> bool:
        """Stop taking jobs and wait up to `timeout` seconds for the running one. Returns True if
        the thread ended. A job that is still running stays "running" in the table and is
        recovered at the next start."""
        self._stop.set()
        self._wake.set()
        with _wake_lock:
            if self._wake in _wake_events:
                _wake_events.remove(self._wake)
        thread, self._thread = self._thread, None
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()


def recover_jobs(
    handlers: dict[QueueKind, Handler],
    session_factory: Callable[[], Session] = SessionLocal,
    now: Callable[[], datetime] = queue_service.utcnow,
) -> dict[str, int]:
    """At start-up: jobs left "running" by a stop go back to the queue if they have attempts left,
    otherwise they fail with "Interrupted by server restart" and their handler records it.

    Returns {"requeued": n, "failed": n}."""
    requeued, failed = [], []
    with session_factory() as db:
        jobs = db.scalars(
            select(QueueJob).where(QueueJob.status == QueueStatus.running).order_by(QueueJob.id)
        ).all()
        for job in jobs:
            context = JobContext(
                job.id, job.kind, job.target_id, job.attempts, job.max_attempts, dict(job.payload)
            )
            if queue_service.fail_or_retry(job, queue_service.INTERRUPTED, now()):
                requeued.append(context)
            else:
                failed.append(context)
        db.commit()
    for context in requeued:
        JobRunner._call(handlers[context.kind].reset, context)
    followups = []
    for context in failed:
        followups.extend(
            _as_list(
                JobRunner._call(handlers[context.kind].fail, context, queue_service.INTERRUPTED)
            )
        )
    if followups:
        with session_factory() as db:
            for item in followups:
                queue_service.enqueue(db, item.kind, item.target_id, item.payload, now=now())
            db.commit()
    return {"requeued": len(requeued), "failed": len(failed)}
