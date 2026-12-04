"""Verification in the pipeline: order, status, modes, endpoints, recovery and the request log."""

import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from agents.parsing.schema import Link
from agents.parsing.schema import Profile as ProfileSchema
from agents.parsing.structure import ParseResult
from backend.app.config import settings
from backend.app.db import SessionLocal
from backend.app.handlers import recover
from backend.app.main import app
from backend.app.models import Application, AuditLog, Profile, Verification, VerificationStatus
from backend.app.queue_service import INTERRUPTED

from .helpers import interrupt_job, new_open_job
from .test_assessment_api import PARSED_PROFILE, fake_model
from .test_parsing import apply, make_pdf

API = "https://api.github.com"
GITHUB_FORM = {"github_url": "https://github.com/jane"}
PROFILE = {
    **PARSED_PROFILE,
    "projects": [
        {"name": "Shop", "link": "https://github.com/jane/shop", "technologies": ["Python"]}
    ],
    "experience": [{"title": "Developer", "organization": "Acme", "start": "2024", "end": "2021"}],
}
HEADERS = {"x-ratelimit-remaining": "50"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "http_cache_dir", str(tmp_path / "http"))
    with TestClient(app) as client:
        client.pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
        yield client


@pytest.fixture
def live(client, monkeypatch, real_background_tasks, real_assessment):
    monkeypatch.setattr("backend.app.llm.generate_json", fake_model(profile=PROFILE))
    # The parser only keeps links found in the PDF, so hand it the parsed profile directly.
    monkeypatch.setattr(
        "backend.app.handlers.structure_profile_detailed",
        lambda text, uris, document: ParseResult(
            profile=ProfileSchema(
                **PROFILE, links=[Link(url="https://github.com/jane/shop", kind="code_repository")]
            ),
            model_used=True,
            clean_text=text,
        ),
    )
    return client


def mode(monkeypatch, value):
    monkeypatch.setattr(settings, "verification_mode", value)


def apply_new(client, **extra):
    job_id = new_open_job(client)
    response = apply(client, job_id, client.pdf, **extra)
    assert response.status_code == 202, response.text
    return job_id, response.json()["id"]


def actions(app_id):
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter_by(entity_id=app_id).order_by(AuditLog.id).all()
        return [r.action for r in rows]


def github(user_repos=True):
    respx.get(f"{API}/users/jane").respond(
        200, json={"created_at": "2019-02-03T00:00:00Z", "public_repos": 2}, headers=HEADERS
    )
    respx.get(f"{API}/users/jane/repos").respond(
        200,
        json=[
            {
                "name": "shop",
                "full_name": "jane/shop",
                "html_url": "https://github.com/jane/shop",
                "fork": False,
                "pushed_at": "2026-10-01T00:00:00Z",
            }
        ],
        headers=HEADERS,
    )
    respx.get(f"{API}/repos/jane/shop/languages").respond(
        200, json={"Python": 4096}, headers=HEADERS
    )
    respx.get(f"{API}/repos/jane/shop").respond(
        200,
        json={"full_name": "jane/shop", "private": False, "owner": {"login": "jane"}},
        headers=HEADERS,
    )
    respx.get(f"{API}/repos/jane/shop/contributors").respond(
        200, json=[{"login": "jane", "contributions": 12}], headers=HEADERS
    )
    no_dependency_files()


def no_dependency_files():
    respx.get(url__regex=rf"{API}/repos/jane/shop/contents/.*").respond(404, headers=HEADERS)


def verification(client, app_id):
    return client.get(f"/api/applications/{app_id}/verification").json()


def evidence(client, app_id, claim_id):
    body = client.get(f"/api/applications/{app_id}/assessment").json()
    return next(e for e in body["evidence"] if e["claim_id"] == claim_id)


# ---------- the pipeline ----------
@respx.mock
def test_verification_runs_before_the_assessment_and_feeds_it(live, monkeypatch):
    mode(monkeypatch, "online")
    github()
    _, app_id = apply_new(live, **GITHUB_FORM)

    order = actions(app_id)
    assert (
        order.index("cv_parsed")
        < order.index("verification_started")
        < order.index("verification_completed")
        < order.index("assessment_started")
        < order.index("assessment_completed")
    )
    body = verification(live, app_id)
    assert body["status"] == "done" and body["mode"] == "online"
    assert body["started_at"] and body["finished_at"] and body["error"] is None
    assert body["counts"]["externally_supported"] >= 2 and body["counts"]["checks"] >= 4

    skill = evidence(live, app_id, "skill-python")
    assert skill["verdict"] == "supported" and skill["externally_supported"] is True
    assert skill["verified_by"] == ["cv_internal", "skill_from_code"]
    project = evidence(live, app_id, "proj-0")
    assert project["verdict"] == "supported" and "github_repo" in project["verified_by"]
    assert project["verifications"][0]["evidence"][0]["url"] == "https://github.com/jane/shop"
    # the date check still runs: the end is before the start
    assert evidence(live, app_id, "exp-0")["verdict"] == "contradicted"


@respx.mock
def test_confidence_rises_for_claims_an_outside_source_supported(live, monkeypatch):
    mode(monkeypatch, "online")
    github()
    _, app_id = apply_new(live, **GITHUB_FORM)
    body = live.get(f"/api/applications/{app_id}/assessment").json()
    cited = [
        d
        for d in body["dimensions"]
        if d["level"] and any(e["externally_supported"] for e in d["evidence"])
    ]
    assert cited, "a dimension cites an externally supported claim"
    assert all(d["confidence"] >= 0.8 for d in cited if len(d["evidence"]) == 1)


@respx.mock
def test_mode_off_skips_verification_and_makes_no_request(live, monkeypatch):
    mode(monkeypatch, "off")
    _, app_id = apply_new(live, **GITHUB_FORM)
    body = verification(live, app_id)
    assert body["status"] == "skipped" and body["mode"] == "off" and body["requests"] == []
    assert body["counts"] == {} and all(not c["results"] for c in body["claims"])
    assert respx.calls.call_count == 0
    assert live.get(f"/api/applications/{app_id}/assessment").json()["status"] == "done"
    assert evidence(live, app_id, "exp-0")["verified_by"] == ["cv_internal"]
    assert "verification_skipped" in actions(app_id)


@respx.mock
def test_mode_offline_runs_only_checks_without_network(live, monkeypatch):
    mode(monkeypatch, "offline")
    _, app_id = apply_new(live, **GITHUB_FORM)
    body = verification(live, app_id)
    assert body["status"] == "done" and body["mode"] == "offline" and body["requests"] == []
    assert respx.calls.call_count == 0
    names = {r["verifier"] for c in body["claims"] for r in c["results"]}
    assert names == {"date_consistency"}
    assert body["counts"]["externally_supported"] == 0
    assert evidence(live, app_id, "exp-0")["verdict"] == "contradicted"


@respx.mock
def test_a_failed_verification_does_not_stop_the_assessment(live, monkeypatch):
    mode(monkeypatch, "online")

    def boom(*args, **kwargs):
        raise RuntimeError("verifier registry broke")

    monkeypatch.setattr("backend.app.verification_service.run_verifiers", boom)
    _, app_id = apply_new(live, **GITHUB_FORM)
    body = verification(live, app_id)
    assert body["status"] == "failed" and "verifier registry broke" in body["error"]
    assert "verification_failed" in actions(app_id)
    assert live.get(f"/api/applications/{app_id}/assessment").json()["status"] == "done"


@respx.mock
def test_github_rate_limit_leaves_claims_unverifiable_never_contradicted(live, monkeypatch):
    mode(monkeypatch, "online")
    respx.get(f"{API}/users/jane").respond(
        403, json={"message": "API rate limit exceeded"}, headers={"x-ratelimit-remaining": "0"}
    )
    _, app_id = apply_new(live, **GITHUB_FORM)
    body = verification(live, app_id)
    assert body["status"] == "done" and body["counts"]["contradicted"] == 1  # the dates only
    github_results = [
        r for c in body["claims"] for r in c["results"] if r["verifier"].startswith("github")
    ]
    assert github_results and {r["verdict"] for r in github_results} == {"unverifiable"}
    assert evidence(live, app_id, "proj-0")["verdict"] != "contradicted"
    assert live.get(f"/api/applications/{app_id}/assessment").json()["status"] == "done"


# ---------- the request log ----------
@respx.mock
def test_every_request_is_logged_without_a_query_string(live, monkeypatch):
    mode(monkeypatch, "online")
    github()
    _, app_id = apply_new(live, **GITHUB_FORM)
    requests = verification(live, app_id)["requests"]
    assert requests
    for entry in requests:
        assert set(entry) >= {"domain", "path", "status", "elapsed_ms", "verifier", "at"}
        assert entry["domain"] == "api.github.com" and "?" not in entry["path"]
    assert {"/users/jane", "/users/jane/repos", "/repos/jane/shop/contributors"} <= {
        e["path"] for e in requests
    }
    with SessionLocal() as db:
        logged = db.query(AuditLog).filter_by(action="verification_request", entity_id=app_id)
        assert logged.count() == len(requests)
        assert "per_page" not in json.dumps([row.detail for row in logged])


@respx.mock
def test_the_request_log_never_contains_the_candidate_or_the_token(live, monkeypatch):
    mode(monkeypatch, "online")
    monkeypatch.setattr(settings, "github_token", "ghp_supersecret")
    github()
    _, app_id = apply_new(live, **GITHUB_FORM)
    text = json.dumps(verification(live, app_id)["requests"], default=str)
    assert "ghp_supersecret" not in text and "Doe" not in text and "jane.doe" not in text
    sent = respx.calls.last.request
    assert sent.headers["authorization"] == "Bearer ghp_supersecret"
    assert sent.headers["user-agent"] == "CVere-Verifier/0.1"


# ---------- re-verification ----------
@respx.mock
def test_verify_endpoint_reruns_verification_then_the_assessment(live, monkeypatch):
    mode(monkeypatch, "online")
    github()
    _, app_id = apply_new(live, **GITHUB_FORM)
    first_end = live.get(f"/api/applications/{app_id}/assessment").json()["finished_at"]

    response = live.post(f"/api/applications/{app_id}/verify")
    assert response.status_code == 202 and response.json() == {
        "status": "pending",
        "mode": "online",
    }
    assert verification(live, app_id)["status"] == "done"
    order = actions(app_id)
    assert order.count("verification_started") == 2 and order.count("assessment_started") == 2
    assert order[-1] == "assessment_completed" or "ranking" in order[-1]
    assert live.get(f"/api/applications/{app_id}/assessment").json()["finished_at"] >= first_end


@respx.mock
def test_a_second_run_reads_the_cache_and_logs_it(live, monkeypatch):
    mode(monkeypatch, "online")
    github()
    _, app_id = apply_new(live, **GITHUB_FORM)
    made = respx.calls.call_count
    live.post(f"/api/applications/{app_id}/verify")
    assert respx.calls.call_count == made, "answered from the 24 hour cache"
    log = verification(live, app_id)["requests"]
    assert log and all(entry["cached"] for entry in log)


def test_verify_returns_409_while_a_verification_is_running(client):
    job_id, app_id = apply_new(client)
    mark_parsed(app_id)
    assert client.post(f"/api/applications/{app_id}/verify").status_code == 202  # stays pending
    assert client.post(f"/api/applications/{app_id}/verify").status_code == 409
    with SessionLocal() as db:
        db.get(Application, app_id).verification.status = VerificationStatus.running
        db.commit()
    response = client.post(f"/api/applications/{app_id}/verify")
    assert response.status_code == 409 and "in progress" in response.json()["detail"]


def test_verify_can_be_repeated_after_a_run_finished_or_failed(client):
    _, app_id = apply_new(client)
    mark_parsed(app_id)
    for status in (VerificationStatus.done, VerificationStatus.failed, VerificationStatus.skipped):
        client.post(f"/api/applications/{app_id}/verify")
        with SessionLocal() as db:
            db.get(Application, app_id).verification.status = status
            db.commit()
    assert client.post(f"/api/applications/{app_id}/verify").status_code == 202


def test_verify_returns_409_while_an_assessment_runs_and_404_for_unknown(client):
    _, app_id = apply_new(client)
    mark_parsed(app_id)
    client.post(f"/api/applications/{app_id}/assess")  # stays pending: the task is stubbed
    response = client.post(f"/api/applications/{app_id}/verify")
    assert response.status_code == 409 and "assessment" in response.json()["detail"]
    assert client.post("/api/applications/99999/verify").status_code == 404
    assert client.get("/api/applications/99999/verification").status_code == 404


def test_verify_needs_a_parsed_cv(client):
    _, app_id = apply_new(client)
    response = client.post(f"/api/applications/{app_id}/verify")
    assert response.status_code == 409 and "parsed" in response.json()["detail"]


def test_verification_of_an_application_that_never_ran_is_none(client):
    _, app_id = apply_new(client)
    assert client.get(f"/api/applications/{app_id}/verification").json() == {
        "status": "none",
        "mode": None,
        "started_at": None,
        "finished_at": None,
        "error": None,
        "counts": {},
        "claims": [],
        "requests": [],
    }


def mark_parsed(app_id):
    with SessionLocal() as db:
        profile = db.query(Profile).filter_by(application_id=app_id).one()
        profile.data = {**PROFILE, "parse_status": "parsed", "parse_error": None}
        db.commit()


# ---------- recovery ----------
def test_startup_recovery_fails_stale_verifications_once(client):
    _, app_id = apply_new(client)
    mark_parsed(app_id)
    client.post(f"/api/applications/{app_id}/verify")
    with SessionLocal() as db:
        db.get(Application, app_id).verification.status = VerificationStatus.running
        db.commit()
    interrupt_job("verify", app_id)
    recover()
    body = verification(client, app_id)
    assert body["status"] == "failed" and body["error"] == INTERRUPTED
    recover()
    assert actions(app_id).count("verification_failed") == 1
    assert client.post(f"/api/applications/{app_id}/verify").status_code == 202


def test_recovery_leaves_finished_verifications_alone(client):
    _, app_id = apply_new(client)
    with SessionLocal() as db:
        db.add(Verification(application_id=app_id, status=VerificationStatus.done))
        db.commit()
    recover()
    assert verification(client, app_id)["status"] == "done"


# ---------- lists ----------
@respx.mock
def test_applications_list_shows_verification_status_and_external_support(live, monkeypatch):
    mode(monkeypatch, "online")
    github()
    job_id, app_id = apply_new(live, **GITHUB_FORM)
    [row] = live.get(f"/api/jobs/{job_id}/applications").json()
    assert row["verification_status"] == "done" and row["verification_mode"] == "online"
    assert row["externally_supported"] >= 2


def test_applications_list_without_verification(client):
    job_id, _ = apply_new(client)
    [row] = client.get(f"/api/jobs/{job_id}/applications").json()
    assert row["verification_status"] is None and row["externally_supported"] == 0


def test_a_transport_error_on_every_request_still_finishes(live, monkeypatch):
    mode(monkeypatch, "online")
    with respx.mock:
        respx.route().mock(side_effect=httpx.ConnectError("offline"))
        _, app_id = apply_new(live, **GITHUB_FORM)
    body = verification(live, app_id)
    assert body["status"] == "done"
    assert all(
        r["verdict"] != "contradicted" or r["verifier"] == "date_consistency"
        for c in body["claims"]
        for r in c["results"]
    )
