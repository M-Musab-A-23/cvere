import pytest

from backend.app import llm
from backend.app.config import settings


class FakeResponse:
    def __init__(self, text, status_code=200):
        self._text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            request = llm.httpx.Request("POST", "http://x")
            raise llm.httpx.HTTPStatusError(
                "error", request=request, response=llm.httpx.Response(self.status_code)
            )

    def json(self):
        return {"response": self._text}


@pytest.fixture
def served(monkeypatch, tmp_path):
    """A fake model server that counts requests and answers with the request number."""
    monkeypatch.setattr(settings, "llm_cache", True)
    monkeypatch.setattr(settings, "llm_cache_dir", str(tmp_path / "cache"))
    monkeypatch.setattr(settings, "llm_model", "model-a")
    requests = []

    def post(url, json, timeout):
        requests.append(json)
        return FakeResponse(f'{{"n": {len(requests)}}}')

    monkeypatch.setattr(llm.httpx, "post", post)
    return requests


def test_second_identical_call_is_answered_from_the_cache(served):
    first = llm.generate_json("hello", system="s", temperature=0.1)
    before = llm.stats.snapshot()
    second = llm.generate_json("hello", system="s", temperature=0.1)
    assert first == second == '{"n": 1}'
    assert len(served) == 1
    delta = llm.stats.since(before)
    assert (delta.calls, delta.cache_hits) == (1, 1)
    assert delta.real_seconds == 0.0


def test_a_different_prompt_temperature_or_model_is_a_miss(served, monkeypatch):
    llm.generate_json("hello", temperature=0.1)
    llm.generate_json("hello!", temperature=0.1)
    llm.generate_json("hello", temperature=0.5)
    monkeypatch.setattr(settings, "llm_model", "model-b")
    llm.generate_json("hello", temperature=0.1)
    assert len(served) == 4


def test_cache_is_off_by_default_setting(served, monkeypatch):
    monkeypatch.setattr(settings, "llm_cache", False)
    llm.generate_json("hello")
    llm.generate_json("hello")
    assert len(served) == 2


def test_failed_calls_are_not_cached(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "llm_cache", True)
    monkeypatch.setattr(settings, "llm_cache_dir", str(tmp_path))
    with pytest.raises(llm.httpx.ConnectError):
        llm.generate_json("hello")  # the test suite's unreachable-model stub
    assert list(tmp_path.glob("*.json")) == []


def test_corrupt_cache_entry_is_ignored(served, tmp_path):
    key = llm.cache_key("model-a", "hello", 0.1)
    path = tmp_path / "cache" / f"{key}.json"
    path.parent.mkdir(parents=True)
    path.write_text("not json")
    assert llm.generate_json("hello", temperature=0.1) == '{"n": 1}'
    assert llm.generate_json("hello", temperature=0.1) == '{"n": 1}'
    assert len(served) == 1


def test_a_server_error_is_retried_and_a_later_success_is_returned(monkeypatch):
    monkeypatch.setattr(llm, "SERVER_RETRY_PAUSE", 0)
    monkeypatch.setattr(settings, "llm_cache", False)
    answers = iter([FakeResponse("", 500), FakeResponse("", 503), FakeResponse('{"ok": 1}')])
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: next(answers))
    assert llm.generate_json("hello") == '{"ok": 1}'


def test_a_persistent_server_error_is_raised_after_the_retries(monkeypatch):
    monkeypatch.setattr(llm, "SERVER_RETRY_PAUSE", 0)
    monkeypatch.setattr(settings, "llm_cache", False)
    monkeypatch.setattr(settings, "llm_server_retries", 1)
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        return FakeResponse("", 500)

    monkeypatch.setattr(llm.httpx, "post", post)
    with pytest.raises(llm.httpx.HTTPStatusError):
        llm.generate_json("hello")
    assert len(calls) == 2


def test_a_client_error_is_not_retried(monkeypatch):
    monkeypatch.setattr(settings, "llm_cache", False)
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        return FakeResponse("", 404)

    monkeypatch.setattr(llm.httpx, "post", post)
    with pytest.raises(llm.httpx.HTTPStatusError):
        llm.generate_json("hello")
    assert len(calls) == 1
