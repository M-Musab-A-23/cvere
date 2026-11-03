import os

import httpx
import pytest

# Use a throwaway database for tests, and point the model client at a port with nothing on it.
os.environ["DATABASE_URL"] = "sqlite:///./test_cvere.db"
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:1"

# Background tasks that call the model. Tests stub them by default so a request never waits on an
# unreachable model server; request `real_background_tasks` to run the real code instead.
SLOW_BACKGROUND_TASKS = ("parse_in_background",)


@pytest.fixture
def real_background_tasks():
    """Opt in to the real background parse (and assessment) in a test or module."""


@pytest.fixture(autouse=True)
def _stub_background_tasks(request, monkeypatch):
    if "real_background_tasks" in request.fixturenames:
        return
    for name in SLOW_BACKGROUND_TASKS:
        monkeypatch.setattr(f"backend.app.routers.applications.{name}", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _unreachable_model(monkeypatch):
    """Model calls fail at once with a connection error; a refused connection takes ~2 s on
    Windows, which dominated the suite. Tests that need answers patch `generate_json`."""

    def refuse(*args, **kwargs):
        raise httpx.ConnectError("model server unreachable (test stub)")

    monkeypatch.setattr("backend.app.llm.httpx.get", refuse)
    monkeypatch.setattr("backend.app.llm.httpx.post", refuse)
