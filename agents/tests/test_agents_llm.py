"""Unit tests for scoped `agents.llm` Ollama client and `eval_jd_parser` integration."""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
import pytest

from agents import llm as agents_llm
from agents.rubric import parser as parser_mod
from agents.tests.conftest import SAMPLE_CV_JD_WITH_BOILERPLATE
from agents.tests.test_jd_parser import _valid_llm_payload
from backend.app.config import settings as backend_settings
from evaluation.m2 import eval_jd_parser

REMOTE_ENV_LINES = (
    "LLM_BASE_URL=http://10.202.37.250:11434",
    "LLM_MODEL=qwen35-4b:latest",
    "LLM_THINK=false",
    "LLM_MAX_TOKENS=3072",
    "LLM_TIMEOUT=240",
)


@pytest.fixture
def remote_agents_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point `agents.llm` at a temporary agents/.env for a remote Ollama server.

    The tests that use it used to read the developer's own agents/.env, so they failed on a
    clean checkout and in CI. The file and the cleared LLM_* variables make them independent
    of the machine.
    """
    for key in ("LLM_BASE_URL", "LLM_MODEL", "LLM_THINK", "LLM_MAX_TOKENS", "LLM_TIMEOUT"):
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / "agents.env"
    env_file.write_text("\n".join(REMOTE_ENV_LINES), encoding="utf-8")
    monkeypatch.setattr(agents_llm, "AGENTS_ENV_PATH", env_file)
    return env_file


def test_load_config_reads_agents_env_without_mutating_env_or_backend_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_THINK", raising=False)
    monkeypatch.delenv("LLM_MAX_TOKENS", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "LLM_BASE_URL=http://10.202.37.127:11434/",
                "LLM_MODEL=qwen35-4b:latest",
                "LLM_THINK=false",
                "LLM_MAX_TOKENS=2048",
                "LLM_TIMEOUT=180",
            ]
        ),
        encoding="utf-8",
    )

    before_backend_url = backend_settings.llm_base_url
    before_backend_model = backend_settings.llm_model
    before_env_snapshot = dict(os.environ)

    cfg = agents_llm.load_config(env_file)

    assert cfg.base_url == "http://10.202.37.127:11434"
    assert cfg.model == "qwen35-4b:latest"
    assert cfg.think is False
    assert cfg.max_tokens >= 2048
    assert cfg.timeout >= 180.0
    assert dict(os.environ) == before_env_snapshot
    assert backend_settings.llm_base_url == before_backend_url
    assert backend_settings.llm_model == before_backend_model


def test_load_config_falls_back_to_env_and_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    missing_env = tmp_path / "missing.env"
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_THINK", raising=False)
    monkeypatch.delenv("LLM_MAX_TOKENS", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT", raising=False)
    monkeypatch.delenv("LLM_SERVER_RETRIES", raising=False)

    defaults = agents_llm.load_config(missing_env)
    assert defaults.base_url == "http://localhost:11434"
    assert defaults.model == "qwen2.5:3b"
    assert defaults.max_tokens == 1500
    assert defaults.server_retries == 2
    assert defaults.timeout == 180.0
    assert defaults.think is None

    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9999")
    monkeypatch.setenv("LLM_THINK", "true")
    from_env = agents_llm.load_config(missing_env)
    assert from_env.base_url == "http://127.0.0.1:9999"
    assert from_env.think is True


def test_real_agents_env_config_targets_remote_ollama(remote_agents_env: Path):
    cfg = agents_llm.get_config()
    assert cfg.base_url.startswith("http://")
    assert cfg.base_url.endswith(":11434")
    assert cfg.base_url != "http://localhost:11434"
    assert cfg.model == "qwen35-4b:latest"
    assert cfg.think is False
    assert cfg.max_tokens >= 2048
    assert cfg.timeout >= 180.0


def test_generate_json_sends_think_false_and_retries_5xx(
    monkeypatch: pytest.MonkeyPatch, remote_agents_env: Path
):
    calls: list[dict] = []
    expected_base = agents_llm.get_config().base_url

    class FakeResponse:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                req = httpx.Request("POST", f"{expected_base}/api/generate")
                resp = httpx.Response(self.status_code, request=req)
                raise httpx.HTTPStatusError("server error", request=req, response=resp)

        def json(self) -> dict:
            return self._body

    replies = iter(
        [
            FakeResponse(503, {"error": "restarting"}),
            FakeResponse(200, {"response": '{"ok": true}'}),
        ]
    )

    def fake_post(url: str, *, json: dict, timeout: float):
        calls.append({"url": url, "json": json, "timeout": timeout})
        return next(replies)

    monkeypatch.setattr("agents.llm.httpx.post", fake_post)
    monkeypatch.setattr("agents.llm.time.sleep", lambda _s: None)

    out = agents_llm.generate_json(
        prompt="Extract JD",
        system="You are a parser",
        temperature=0.1,
    )

    assert out == '{"ok": true}'
    assert len(calls) == 2
    assert calls[0]["url"] == f"{expected_base}/api/generate"
    payload = calls[0]["json"]
    assert payload["model"] == "qwen35-4b:latest"
    assert payload["stream"] is False
    assert payload["format"] == "json"
    assert payload["think"] is False
    assert payload["system"] == "You are a parser"
    assert payload["options"] == {
        "temperature": 0.1,
        "num_predict": agents_llm.get_config().max_tokens,
    }

    # Explicit think=None omits the field
    calls.clear()
    monkeypatch.setattr(
        "agents.llm.httpx.post",
        lambda url, *, json, timeout: calls.append(json) or FakeResponse(200, {"response": "{}"}),
    )
    agents_llm.generate_json(prompt="hi", think=None)
    assert "think" not in calls[0]


def test_is_available_handles_success_and_network_error(monkeypatch: pytest.MonkeyPatch):
    class OkResp:
        status_code = 200

    monkeypatch.setattr("agents.llm.httpx.get", lambda *a, **kw: OkResp())
    assert agents_llm.is_available() is True

    def boom(*_a, **_kw):
        raise httpx.ConnectError("unreachable")

    monkeypatch.setattr("agents.llm.httpx.get", boom)
    assert agents_llm.is_available() is False


def test_parser_uses_agents_llm_and_preserves_monkeypatch(monkeypatch: pytest.MonkeyPatch):
    assert parser_mod.llm is agents_llm

    monkeypatch.setattr(
        parser_mod.llm,
        "generate_json",
        lambda **_kw: json.dumps(_valid_llm_payload(SAMPLE_CV_JD_WITH_BOILERPLATE)),
    )
    parsed = parser_mod.parse_job_description(SAMPLE_CV_JD_WITH_BOILERPLATE)
    assert parsed.extraction_metadata.method == "llm"
    assert parsed.extraction_metadata.is_fallback is False


def test_eval_jd_parser_fallback_and_limit_subsetting():
    summary = eval_jd_parser.evaluate_suite(mode="fallback", limit=3)
    assert summary["mode"] == "fallback"
    assert summary["model"] == "rule_based_fallback"
    assert "base_url" not in summary
    assert summary["n_jds"] == 3
    assert summary["llm_success_count"] == 0
    assert summary["fallback_count"] == 3

    subset = eval_jd_parser.evaluate_suite(
        mode="fallback",
        jd_ids=["jd_01_backend_standard", "jd_03_frontend_react"],
        limit=1,
    )
    assert subset["n_jds"] == 1
    assert subset["fallback_count"] == 1


def test_eval_jd_parser_ollama_mode_wires_agents_env_and_restores_parser(
    monkeypatch: pytest.MonkeyPatch, remote_agents_env: Path
):
    captured_payloads: list[dict] = []
    orig_generate = parser_mod.llm.generate_json

    class FakeResp:
        status_code = 200

        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return {"response": "{}"}

    def fake_post(url: str, *, json: dict, timeout: float):
        captured_payloads.append({"url": url, "json": json, "timeout": timeout})
        return FakeResp()

    monkeypatch.setattr("agents.llm.httpx.post", fake_post)
    summary = eval_jd_parser.evaluate_suite(mode="ollama", limit=1)

    expected_base = agents_llm.get_config().base_url
    assert parser_mod.llm.generate_json is orig_generate
    assert summary["mode"] == "ollama"
    assert summary["model"] == "qwen35-4b:latest"
    assert summary["base_url"] == expected_base
    assert summary["n_jds"] == 1
    assert len(captured_payloads) >= 1
    assert captured_payloads[0]["url"] == f"{expected_base}/api/generate"
    assert captured_payloads[0]["json"]["think"] is False
    assert captured_payloads[0]["json"]["model"] == "qwen35-4b:latest"
