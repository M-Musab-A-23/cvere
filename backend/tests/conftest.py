import os
from pathlib import Path

import httpx
import pytest

# Use a throwaway database for tests, and point the model client at a port with nothing on it.
# The schema changes between milestones and create_all does not alter tables, so start clean.
Path("test_cvere.db").unlink(missing_ok=True)
os.environ["DATABASE_URL"] = "sqlite:///./test_cvere.db"
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:1"
# Most tests script the model with holistic-style answers; others select a mode themselves.
os.environ["ASSESSMENT_MODE"] = "holistic"
# Verification is off unless a test turns it on, and never reaches the network or the real cache.
os.environ["VERIFICATION_MODE"] = "off"
os.environ["GITHUB_TOKEN"] = ""
os.environ["HTTP_CACHE_DIR"] = "data/cache/test_http"
os.environ["HTTP_RATE_INTERVAL"] = "0"
os.environ["VERIFICATION_RESOLVE_HOSTS"] = "false"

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
