"""Backend integration tests for Phase 1 bounded hybrid rubric behavior."""

from __future__ import annotations

import json
from typing import get_args

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agents import llm as agents_llm
from agents.rubric.generate import generate_rubric
from agents.rubric.schema import Dimension, EvidenceSource
from backend.app import llm as backend_llm
from backend.app.db import SessionLocal
from backend.app.main import app as backend_app
from backend.app.models import AuditLog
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


def test_fairness_isolation_covers_critic_module():
    critic_path = test_fairness_isolation.ROOT / "agents" / "rubric" / "critic.py"
    assert critic_path in test_fairness_isolation.SCORING_MODULES
    assert test_fairness_isolation.violations(critic_path.read_text(encoding="utf-8")) == []


def test_fairness_isolation_covers_sparsity_module():
    sparsity_path = test_fairness_isolation.ROOT / "agents" / "rubric" / "sparsity.py"
    assert sparsity_path in test_fairness_isolation.SCORING_MODULES
    assert test_fairness_isolation.violations(sparsity_path.read_text(encoding="utf-8")) == []


def test_sparse_gate_api_flow_surfaces_warnings_and_allows_approval(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("RUBRIC_SPARSE_GATE_ENABLED", "true")
    with TestClient(backend_app) as api_client:
        job = api_client.post(
            "/api/jobs",
            json={
                "title": "Office Helper",
                "description": "Need someone to help around the office.",
            },
        ).json()
        jid = job["id"]

        started = api_client.post(f"/api/jobs/{jid}/rubric/generate")
        assert started.status_code == 202
        rid = started.json()["id"]

        rubric = api_client.get(f"/api/jobs/{jid}/rubric").json()
        assert rubric["status"] == "draft"
        assert any(w.startswith("sparse: ") for w in rubric["warnings"])
        assert sum(1 for w in rubric["warnings"] if w.startswith("clarification: ")) >= 2

        approved = api_client.post(f"/api/rubrics/{rid}/approve")
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"


def test_handlers_rubric_persists_audit_trace_without_raw_jd_text(
    monkeypatch: pytest.MonkeyPatch,
):
    sentinel = "UNIQUE_BACKEND_SENTINEL_4242"
    monkeypatch.setenv("RUBRIC_SPARSE_GATE_ENABLED", "true")
    with TestClient(backend_app) as api_client:
        job = api_client.post(
            "/api/jobs",
            json={"title": "Office Assistant", "description": sentinel},
        ).json()
        jid = job["id"]
        started = api_client.post(f"/api/jobs/{jid}/rubric/generate")
        assert started.status_code == 202
        rid = started.json()["id"]

    with SessionLocal() as db:
        entry = db.scalars(
            select(AuditLog)
            .where(
                AuditLog.entity_type == "rubric",
                AuditLog.entity_id == rid,
                AuditLog.action == "rubric_generated",
            )
            .order_by(AuditLog.id.desc())
        ).first()
    assert entry is not None
    detail = entry.detail
    assert detail["is_sparse_posting"] is True
    assert detail["clarification_count"] >= 2
    trace = detail["trace"]
    assert isinstance(trace, list) and len(trace) >= 5
    stages = [item["stage"] for item in trace]
    assert stages[0] == "receive"
    assert "sparse_gate" in stages
    assert stages[-1] == "lint"
    assert sentinel not in json.dumps(detail)


def test_fake_ollama_supports_critic_and_revise(fake_model, monkeypatch: pytest.MonkeyPatch):
    draft = generate_rubric(
        "Backend engineer",
        "Builds Python APIs and maintains relational databases.",
        mode="single",
        critic_enabled=True,
        critic_max_iters=2,
    )
    assert draft.source == "llm"
    summary = client.get("/_calls").json()
    assert summary["by_kind"]["rubric"] == 1
    assert summary["by_kind"]["rubric_critic"] == 1

    # Inject a vague initial dimension via fake response so fake_ollama triggers rubric_revise
    fake_server.calls.clear()
    orig_answer_rubric = fake_server.ANSWERS["rubric"]

    def vague_initial_rubric(prompt: str) -> dict:
        base = orig_answer_rubric(prompt)
        dims = [dict(d) for d in base["dimensions"]]
        dims[0] = {
            **dims[0],
            "anchors": [
                {"level": 1, "description": "None."},
                {"level": 2, "description": "Good."},
                {"level": 3, "description": "Good understanding and familiar skills."},
                {"level": 4, "description": "Strong experience with APIs."},
                {"level": 5, "description": "Excellent and proficient."},
            ],
        }
        return {"dimensions": dims, "notes": base.get("notes", [])}

    monkeypatch.setitem(fake_server.ANSWERS, "rubric", vague_initial_rubric)
    revised_draft = generate_rubric(
        "Backend engineer",
        "Builds Python APIs and maintains relational databases.",
        mode="single",
        critic_enabled=True,
        critic_max_iters=2,
    )
    assert revised_draft.source == "llm"
    rev_summary = client.get("/_calls").json()
    assert rev_summary["by_kind"]["rubric_revise"] == 1
    assert rev_summary["by_kind"]["rubric_critic"] == 2
    assert "good understanding" not in revised_draft.dimensions[0].anchors[2].description.lower()


def test_offline_conftest_redirect_works_with_critic_enabled():
    draft = generate_rubric(
        "Backend engineer",
        "Builds Python APIs and PostgreSQL databases.",
        mode="single",
        critic_enabled=True,
        critic_max_iters=2,
    )
    assert draft.source == "fallback"
    assert len(draft.dimensions) >= 3
