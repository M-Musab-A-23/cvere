import os
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

# The tests run on a throwaway database that is built by the Alembic migrations, the same way a
# real database is, so every run checks that the migrations produce the schema the models need
# (and `alembic check` in CI checks that no model change is missing a migration). The default is a
# SQLite file; TEST_DATABASE_URL points the run at another database, such as PostgreSQL in CI.
# Whatever it is, it is emptied first, so its name must say it is for tests.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite:///./test_cvere.db")
if TEST_DATABASE_URL.startswith("sqlite"):
    Path("test_cvere.db").unlink(missing_ok=True)
elif "test" not in TEST_DATABASE_URL.rsplit("/", 1)[-1].lower():
    raise RuntimeError("TEST_DATABASE_URL must name a database with 'test' in its name")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:1"
# Most tests script the model with holistic-style answers; others select a mode themselves.
os.environ["ASSESSMENT_MODE"] = "holistic"
# Verification is off unless a test turns it on, and never reaches the network or the real cache.
os.environ["VERIFICATION_MODE"] = "off"
os.environ["GITHUB_TOKEN"] = ""
os.environ["HTTP_CACHE_DIR"] = "data/cache/test_http"
os.environ["HTTP_RATE_INTERVAL"] = "0"
os.environ["VERIFICATION_RESOLVE_HOSTS"] = "false"
# The two background workers do not run in tests (see _run_queue_inline).
os.environ["JOB_WORKERS"] = "false"
# The tests talk to http://testserver; the cookie must travel over plain http.
os.environ["COOKIE_SECURE"] = "false"

from sqlalchemy import text  # noqa: E402

from backend.app.db import engine  # noqa: E402
from backend.app.migrate import upgrade_to_head  # noqa: E402

if engine.dialect.name != "sqlite":
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
upgrade_to_head(engine)

# The two background workers do not run in tests. Jobs are added to the real queue, and by default
# only the jobs that finish at once and never wait on the model are run on the spot: rubric
# generation, ranking and interview kits (the model is unreachable, so these use their fallback).
# Request `real_background_tasks` to run parse jobs too, and `real_assessment` to run verify and
# assess jobs (and so the whole chain). A job that is not run stays queued, which is what the
# tests of queue positions and of the stubbed tasks rely on.


@pytest.fixture(autouse=True)
def _empty_queue():
    """Each test starts with an empty job queue, so jobs left by earlier tests cannot be taken."""
    from backend.app.db import SessionLocal
    from backend.app.models import QueueJob

    with SessionLocal() as db:
        db.query(QueueJob).delete()
        db.commit()


@pytest.fixture(autouse=True)
def _no_earlier_failed_logins():
    """Every test client has the same address, so failed logins left by earlier tests would add
    up to the per-IP login limit. Each test starts without them."""
    from backend.app.db import SessionLocal
    from backend.app.models import AuditLog

    with SessionLocal() as db:
        db.query(AuditLog).filter(AuditLog.action == "login_failed").delete()
        db.commit()


@pytest.fixture(autouse=True)
def _fast_password_hashing(monkeypatch):
    """Cheap argon2 settings, so the many users the tests make do not slow the suite down."""
    from argon2 import PasswordHasher

    from backend.app import auth

    monkeypatch.setattr(auth, "_hasher", PasswordHasher(time_cost=1, memory_cost=1024))
    monkeypatch.setattr(auth, "_dummy_hash", None)


@pytest.fixture
def anonymous():
    """Opt out of the automatic login: the client sends no session and no CSRF header unless the
    test logs in itself. Used by the tests of login, sessions, CSRF and public access."""


@pytest.fixture(autouse=True)
def _default_login(request, monkeypatch):
    """Every test client is logged in as an admin, unless the test asks for `anonymous`. The
    session is a real row, found through the real dependency, so protected routes are exercised
    exactly as in production; `helpers.login_as` switches the client to another user."""
    from backend.app import auth
    from backend.tests import helpers

    anonymous = "anonymous" in request.fixturenames
    helpers.clear_sessions()
    token = None if anonymous else helpers.start_session(helpers.default_admin_id())

    def with_login(original):
        def send(self, method, url, **kwargs):
            if token is not None:
                if not self.cookies.get(auth.SESSION_COOKIE):
                    self.cookies.set(auth.SESSION_COOKIE, token)
                    self.cookies.set(auth.CSRF_COOKIE, auth.csrf_token_for(token))
                current = self.cookies.get(auth.SESSION_COOKIE)
                headers = dict(kwargs.get("headers") or {})
                if auth.CSRF_HEADER not in headers:
                    headers[auth.CSRF_HEADER] = auth.csrf_token_for(current)
                kwargs["headers"] = headers
            return original(self, method, url, **kwargs)

        return send

    monkeypatch.setattr(TestClient, "request", with_login(TestClient.request))


@pytest.fixture
def real_background_tasks():
    """Opt in to the real parse job."""


@pytest.fixture
def real_assessment():
    """Opt in to the real verify and assess jobs (and the ranking they lead to)."""


@pytest.fixture(autouse=True)
def _run_queue_inline(request, monkeypatch):
    from backend.app.handlers import HANDLERS
    from backend.app.models import QueueKind
    from backend.app.worker import JobRunner

    kinds = [QueueKind.rubric, QueueKind.rank, QueueKind.interview_kit]
    if "real_background_tasks" in request.fixturenames:
        kinds.append(QueueKind.parse)
    if "real_assessment" in request.fixturenames:
        kinds += [QueueKind.verify, QueueKind.assess]
    runner = JobRunner(tuple(kinds), HANDLERS, name="inline")
    state = {"wanted": False, "running": False}

    def wake():
        state["wanted"] = True

    def after_request(original):
        """Like a background task, the jobs run once the response has been returned."""

        def request(self, *args, **kwargs):
            response = original(self, *args, **kwargs)
            if state["wanted"] and not state["running"]:
                state["running"] = True
                try:
                    while state["wanted"]:
                        state["wanted"] = False
                        runner.drain()
                finally:
                    state["running"] = False
            return response

        return request

    for module in ("applications", "rubrics", "ranking", "interviews", "privacy"):
        monkeypatch.setattr(f"backend.app.routers.{module}.wake_workers", wake)
    monkeypatch.setattr("backend.app.worker.wake_workers", wake)
    monkeypatch.setattr(TestClient, "request", after_request(TestClient.request))


@pytest.fixture(autouse=True)
def _unreachable_model(monkeypatch):
    """Model calls fail at once with a connection error; a refused connection takes ~2 s on
    Windows, which dominated the suite. Tests that need answers patch `generate_json`."""

    def refuse(*args, **kwargs):
        raise httpx.ConnectError("model server unreachable (test stub)")

    monkeypatch.setattr("backend.app.llm.httpx.get", refuse)
    monkeypatch.setattr("backend.app.llm.httpx.post", refuse)
    monkeypatch.setattr("agents.llm.AGENTS_ENV_PATH", Path("__nonexistent_agents_env__"))
    monkeypatch.setattr("agents.llm.httpx.get", refuse)
    monkeypatch.setattr("agents.llm.httpx.post", refuse)


@pytest.fixture
def clock(monkeypatch):
    """A fake clock for `auth.now`, which the decision, offer and review code reads. Returns a
    function that moves it; the test sessions are kept alive as it moves."""
    from datetime import datetime, timedelta

    from backend.app import auth
    from backend.app.db import SessionLocal
    from backend.app.models import UserSession

    state = {"now": datetime(2026, 11, 20, 9, 0)}
    monkeypatch.setattr(auth, "now", lambda: state["now"])

    def keep_sessions_alive():
        with SessionLocal() as db:
            for session in db.query(UserSession).all():
                session.last_seen_at = state["now"]
                session.expires_at = state["now"] + timedelta(days=90)
            db.commit()

    keep_sessions_alive()

    def move(**delta):
        state["now"] += timedelta(**delta)
        keep_sessions_alive()
        return state["now"]

    move.now = lambda: state["now"]
    return move


# ---------- no secrets in any response ----------
# Every response any test receives is scanned, so an endpoint that starts to return a password
# hash, a token hash or session data fails the test that called it. tests/test_sensitive_data.py
# checks the declared response schemas the same way.
SECRET_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "token_hash",
        "status_token_hash",
        "session",
        "sessions",
        "session_id",
        "session_token",
        "csrf",
        "csrf_token",
        "user_agent",
        "secret",
        "secret_key",
        "github_token",
    }
)


def secret_findings(value, where: str = "$") -> list[str]:
    """Where in a decoded JSON body a secret appears: a key that names one, a key ending in
    _hash, or an argon2 password hash as a value."""
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            name = str(key).lower()
            if name in SECRET_KEYS or name.endswith("_hash"):
                found.append(f"{where}.{key}")
            found += secret_findings(item, f"{where}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += secret_findings(item, f"{where}[{index}]")
    elif isinstance(value, str) and value.startswith("$argon2"):
        found.append(f"{where} (a password hash)")
    return found


@pytest.fixture(autouse=True)
def _no_secrets_in_responses(monkeypatch):
    from backend.app import auth

    def scanned(original):
        def request(self, *args, **kwargs):
            response = original(self, *args, **kwargs)
            if "json" in response.headers.get("content-type", ""):
                try:
                    body = response.json()
                except ValueError:
                    body = None
                findings = secret_findings(body)
                assert not findings, f"secret data in the response: {findings}"
            try:
                session = self.cookies.get(auth.SESSION_COOKIE)
            except httpx.CookieConflict:  # a test that logs in on two hosts; nothing to compare
                session = None
            if session and response.headers.get("content-type", "").startswith(
                ("application/json", "text/")
            ):
                assert session not in response.text, "the session token is in the response body"
            return response

        return request

    monkeypatch.setattr(TestClient, "request", scanned(TestClient.request))
