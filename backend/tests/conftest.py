import os
from pathlib import Path

import httpx
import pytest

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

from sqlalchemy import text  # noqa: E402

from backend.app.db import engine  # noqa: E402
from backend.app.migrate import upgrade_to_head  # noqa: E402

if engine.dialect.name != "sqlite":
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
upgrade_to_head(engine)

# Background tasks that call the model are stubbed by default so a request never waits on the
# model server. Request `real_background_tasks` for the real parse, `real_assessment` for the real
# assessment (and its automatic start after a parse).
PARSE_TASKS = ("parse_in_background",)
ASSESSMENT_TASKS = ("verify_in_background", "auto_assess_in_background", "assess_in_background")


@pytest.fixture
def real_background_tasks():
    """Opt in to the real background parse."""


@pytest.fixture
def real_assessment():
    """Opt in to the real background assessment."""


@pytest.fixture(autouse=True)
def _stub_background_tasks(request, monkeypatch):
    stubbed = []
    if "real_background_tasks" not in request.fixturenames:
        stubbed += PARSE_TASKS
    if "real_assessment" not in request.fixturenames:
        stubbed += ASSESSMENT_TASKS
    for name in stubbed:
        monkeypatch.setattr(f"backend.app.routers.applications.{name}", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _unreachable_model(monkeypatch):
    """Model calls fail at once with a connection error; a refused connection takes ~2 s on
    Windows, which dominated the suite. Tests that need answers patch `generate_json`."""

    def refuse(*args, **kwargs):
        raise httpx.ConnectError("model server unreachable (test stub)")

    monkeypatch.setattr("backend.app.llm.httpx.get", refuse)
    monkeypatch.setattr("backend.app.llm.httpx.post", refuse)
