"""CORS: only the configured front end origins may call the API from a browser, and only they get
credentials."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.config import Settings, settings
from backend.app.main import app

ALLOWED = settings.cors_origins[0]


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def preflight(client, origin, method="POST", headers="content-type,x-csrf-token"):
    return client.options(
        "/api/auth/login",
        headers={
            "origin": origin,
            "access-control-request-method": method,
            "access-control-request-headers": headers,
        },
    )


def test_the_front_end_origin_may_call_with_credentials(client):
    response = preflight(client, ALLOWED)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "x-csrf-token" in response.headers["access-control-allow-headers"].lower()
    simple = client.get("/api/health", headers={"origin": ALLOWED})
    assert simple.headers["access-control-allow-origin"] == ALLOWED
    assert simple.headers["access-control-allow-credentials"] == "true"


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "http://localhost:5174", "null", ALLOWED + ".evil.example"]
)
def test_any_other_origin_gets_no_cors_headers(client, origin):
    response = preflight(client, origin)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
    simple = client.get("/api/health", headers={"origin": origin})
    assert "access-control-allow-origin" not in simple.headers
    assert "access-control-allow-credentials" not in simple.headers


def test_unlisted_methods_and_headers_are_refused(client):
    assert preflight(client, ALLOWED, method="TRACE").status_code == 400
    assert preflight(client, ALLOWED, headers="x-forwarded-host").status_code == 400


@pytest.mark.parametrize(
    "value",
    [
        '["*"]',
        '["https://*.example.org"]',
        '["example.org"]',
        '["https://example.org/app"]',
        '["ftp://example.org"]',
        '["https://user@example.org"]',
    ],
)
def test_a_wildcard_or_malformed_origin_is_refused(monkeypatch, value):
    monkeypatch.setenv("CORS_ORIGINS", value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_origins_are_normalised(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", '["https://cvere.example.org/", "http://localhost:5173"]')
    assert Settings(_env_file=None).cors_origins == [
        "https://cvere.example.org",
        "http://localhost:5173",
    ]
