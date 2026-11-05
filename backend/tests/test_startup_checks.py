"""Production refuses to start with a default or empty SECRET_KEY or other unsafe settings."""

import pytest
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.config import DEV_SECRET_KEY, Settings, settings
from backend.app.main import app
from backend.app.startup_checks import check_production, production_problems

GOOD_KEY = "k" * 16 + "Q7v_2xLr9pZm4sTb"  # 32 characters


def production(**overrides) -> Settings:
    values = {
        "environment": "production",
        "secret_key": GOOD_KEY,
        "database_url": "postgresql+psycopg://cvere:S3cure-pass@db:5432/cvere",
        "cookie_secure": None,
        "public_base_url": "https://careers.example.org",
        "cors_origins": ["https://careers.example.org"],
        **overrides,
    }
    return Settings(_env_file=None, **values)


def test_a_complete_production_configuration_passes():
    assert production_problems(production()) == []
    check_production(production())


def test_development_checks_nothing():
    assert production_problems(Settings(_env_file=None, environment="development")) == []


@pytest.mark.parametrize("key", ["", "   ", DEV_SECRET_KEY, "changeme", "secret", "x" * 31])
def test_a_default_empty_or_short_secret_key_refuses_to_start(key):
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        check_production(production(secret_key=key))


def test_the_default_settings_are_not_fit_for_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    problems = production_problems(Settings(_env_file=None))
    assert any("SECRET_KEY" in p for p in problems)
    assert any("PUBLIC_BASE_URL" in p for p in problems)
    assert any("CORS_ORIGINS" in p for p in problems)


@pytest.mark.parametrize(
    "overrides, word",
    [
        ({"database_url": "postgresql+psycopg://cvere:cvere@db/cvere"}, "DATABASE_URL"),
        ({"cookie_secure": False}, "COOKIE_SECURE"),
        ({"public_base_url": "http://careers.example.org"}, "PUBLIC_BASE_URL"),
        ({"cors_origins": ["http://localhost:5173"]}, "CORS_ORIGINS"),
    ],
)
def test_other_unsafe_production_settings(overrides, word):
    problems = production_problems(production(**overrides))
    assert len(problems) == 1 and word in problems[0]


def test_the_app_does_not_start_in_production_with_the_default_key(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", DEV_SECRET_KEY)
    with pytest.raises(RuntimeError, match="Refusing to start in production"):
        with TestClient(app):
            pass


def test_the_csrf_token_is_keyed_by_the_secret(monkeypatch):
    token = auth.csrf_token_for("session-token")
    monkeypatch.setattr(settings, "secret_key", GOOD_KEY)
    assert auth.csrf_token_for("session-token") != token
    assert len(auth.csrf_token_for("session-token")) == 64


def test_me_sets_the_csrf_cookie_again_after_the_key_changed(monkeypatch):
    with TestClient(app) as client:
        response = client.get("/api/auth/me")
        assert response.status_code == 200 and auth.CSRF_COOKIE not in response.cookies
        session = client.cookies.get(auth.SESSION_COOKIE)
        monkeypatch.setattr(settings, "secret_key", GOOD_KEY)
        response = client.get("/api/auth/me")
        assert response.cookies[auth.CSRF_COOKIE] == auth.csrf_token_for(session)


def test_every_setting_is_documented_in_env_example():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / ".env.example").read_text(encoding="utf-8")
    missing = [name for name in Settings.model_fields if f"{name.upper()}=" not in text]
    assert missing == []


def test_env_example_loads_as_it_is():
    from pathlib import Path

    example = Path(__file__).resolve().parents[2] / ".env.example"
    loaded = Settings(_env_file=example)
    assert loaded.environment == "development" and loaded.secret_key == DEV_SECRET_KEY
    assert production_problems(loaded) == []
