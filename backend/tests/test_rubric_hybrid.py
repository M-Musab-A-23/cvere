"""Backend integration tests for Phase 1 bounded hybrid rubric behavior."""

from __future__ import annotations

from typing import get_args

import httpx
import pytest
from fastapi.testclient import TestClient

from agents import llm as agents_llm
from agents.rubric.generate import generate_rubric
from agents.rubric.schema import Dimension, EvidenceSource
from backend.app import llm as backend_llm
from backend.tests import test_fairness_isolation
from tests.fake_ollama import server as fake_server

client = TestClient(fake_server.app)


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch):
    fake_server.calls.clear()

    def post(url, json=None, timeout=None):
        answer = client.post("/api/generate", json=json)
        return httpx.Response(
            answer.status_code,
            content=answer.content,
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(backend_llm.httpx, "post", post)
    monkeypatch.setattr(agents_llm.httpx, "post", post)


def test_conftest_isolated_defaults_preserve_single_mode():
    cfg = agents_llm.get_config()
    assert cfg.rubric_mode == "single"
    assert cfg.rubric_critic_enabled is False
    assert cfg.rubric_critic_max_iters == 2
    assert cfg.rubric_gen_time_budget_s == 300.0
    assert cfg.rubric_sparse_gate_enabled is False
    assert cfg.rubric_taxonomy_enabled is False


def test_fake_ollama_supports_single_and_per_dimension_mode(fake_model):
    single = generate_rubric("Backend engineer", "Builds Python APIs", mode="single")
    assert single.source == "llm"

    fake_server.calls.clear()
    per_dim = generate_rubric("Backend engineer", "Builds Python APIs", mode="per_dimension")
    assert per_dim.source == "llm"
    assert [d.key for d in per_dim.dimensions][:2] == ["python", "api_development"]

    summary = client.get("/_calls").json()
    assert summary["by_kind"]["rubric_skeleton"] == 1
    assert summary["by_kind"]["rubric_dimension"] == len(per_dim.dimensions)


def test_dimension_serialization_and_evidence_sources_unchanged(fake_model):
    draft = generate_rubric("Backend engineer", "Builds Python APIs", mode="per_dimension")
    expected_keys = {
        "key",
        "name",
        "description",
        "weight",
        "must_have",
        "evidence_sources",
        "anchors",
    }
    for dim in draft.dimensions:
        assert isinstance(dim, Dimension)
        assert set(dim.model_dump().keys()) == expected_keys

    assert set(get_args(EvidenceSource)) == {
        "cv",
        "links",
        "code_repos",
        "publications",
        "certifications",
        "interview",
    }


def test_fairness_isolation_covers_quality_module():
    quality_path = test_fairness_isolation.ROOT / "agents" / "rubric" / "quality.py"
    assert quality_path in test_fairness_isolation.SCORING_MODULES
    assert test_fairness_isolation.violations(quality_path.read_text(encoding="utf-8")) == []
