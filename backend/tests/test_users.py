"""User administration: create, deactivate, reactivate, change role, reset password."""

import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import AuditLog, User, UserRole, UserSession
from backend.tests.helpers import default_admin_id, login_as, make_user


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client  # logged in as the default admin


def audit(action, entity_id):
    with SessionLocal() as db:
        return (
            db.query(AuditLog)
            .filter_by(action=action, entity_id=entity_id)
            .order_by(AuditLog.id)
            .all()
        )


def create(client, role="recruiter", name="New Person", email=None):
    email = email or f"new.{role}.{uuid.uuid4().hex[:8]}@example.com"
    return client.post("/api/users", json={"email": email, "full_name": name, "role": role})


def test_create_shows_a_one_time_password_that_must_be_changed(client):
    response = create(client, "recruiter", "Sara Khan", "Sara.Khan.new@Example.com")
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "sara.khan.new@example.com" and body["role"] == "recruiter"
    assert body["must_change_password"] is True and len(body["one_time_password"]) >= 10
    assert "password_hash" not in body

    with SessionLocal() as db:
        user = db.get(User, body["id"])
        assert body["one_time_password"] not in user.password_hash  # stored hashed
    assert "one_time_password" not in str(client.get("/api/users").json())

    (entry,) = audit("user_created", body["id"])
    assert entry.actor_user_id == default_admin_id() and entry.detail["role"] == "recruiter"
    assert body["one_time_password"] not in str(entry.detail)

    # the new user logs in with it, and can do nothing until the password is changed
    with TestClient(app) as fresh:
        fresh.cookies.clear()
        login = fresh.post(
            "/api/auth/login",
            json={"email": body["email"], "password": body["one_time_password"]},
        )
        assert login.status_code == 200 and login.json()["must_change_password"] is True


def test_duplicate_and_invalid_emails_are_refused(client):
    first = create(client, email="dup.user@example.com").json()
    assert first["email"] == "dup.user@example.com"
    assert create(client, email="DUP.user@example.com").status_code == 409
    assert create(client, email="not-an-email").status_code == 422
    bad_role = {"email": "a@b.co", "full_name": "X", "role": "boss"}
    assert client.post("/api/users", json=bad_role).status_code == 422


def test_deactivating_a_user_ends_their_sessions_at_once(client):
    victim = make_user("recruiter")
    with TestClient(app) as theirs:
        login_as(theirs, victim)
        assert theirs.get("/api/auth/me").status_code == 200
        response = client.post(f"/api/users/{victim['id']}/deactivate")
        assert response.status_code == 200 and response.json()["is_active"] is False
        assert theirs.get("/api/auth/me").status_code == 401
    with SessionLocal() as db:
        assert db.query(UserSession).filter_by(user_id=victim["id"]).count() == 0
    (entry,) = audit("user_deactivated", victim["id"])
    assert entry.detail["sessions_ended"] == 1

    with TestClient(app) as again:
        again.cookies.clear()
        bad = again.post(
            "/api/auth/login", json={"email": victim["email"], "password": victim["password"]}
        )
        assert bad.status_code == 401


def test_reactivating_lets_them_log_in_again(client):
    victim = make_user("recruiter", active=False)
    assert client.post(f"/api/users/{victim['id']}/reactivate").json()["is_active"] is True
    assert audit("user_reactivated", victim["id"])
    with TestClient(app) as again:
        again.cookies.clear()
        ok = again.post(
            "/api/auth/login", json={"email": victim["email"], "password": victim["password"]}
        )
        assert ok.status_code == 200


def test_state_changes_that_do_nothing_are_conflicts(client):
    user = make_user("recruiter")
    assert client.post(f"/api/users/{user['id']}/reactivate").status_code == 409
    client.post(f"/api/users/{user['id']}/deactivate")
    assert client.post(f"/api/users/{user['id']}/deactivate").status_code == 409
    assert (
        client.put(f"/api/users/{user['id']}/role", json={"role": "recruiter"}).status_code == 409
    )
    assert client.post("/api/users/999999/deactivate").status_code == 404


def test_change_role_is_audited_and_takes_effect(client):
    user = make_user("interviewer")
    with TestClient(app) as theirs:
        login_as(theirs, user)
        assert theirs.post("/api/jobs", json={"title": "T", "description": "D"}).status_code == 403
        response = client.put(f"/api/users/{user['id']}/role", json={"role": "recruiter"})
        assert response.status_code == 200 and response.json()["role"] == "recruiter"
        assert theirs.post("/api/jobs", json={"title": "T", "description": "D"}).status_code == 201
    (entry,) = audit("role_changed", user["id"])
    assert (entry.detail["from"], entry.detail["to"]) == ("interviewer", "recruiter")
    assert client.put(f"/api/users/{user['id']}/role", json={"role": "boss"}).status_code == 422


def test_an_admin_cannot_deactivate_themselves_or_remove_the_last_admin(client):
    me = default_admin_id()
    assert client.post(f"/api/users/{me}/deactivate").status_code == 409
    with SessionLocal() as db:
        others = db.query(User).filter(User.role == UserRole.admin, User.id != me).all()
        for other in others:
            other.is_active = False
        db.commit()
    assert client.put(f"/api/users/{me}/role", json={"role": "recruiter"}).status_code == 409
    second = make_user("admin")
    assert client.put(f"/api/users/{me}/role", json={"role": "recruiter"}).status_code == 200
    assert second["role"] == "admin"
    with SessionLocal() as db:  # leave the default admin as the tests expect it
        db.get(User, me).role = UserRole.admin
        db.commit()


def test_reset_password_gives_a_new_one_time_password_and_ends_sessions(client):
    user = make_user("recruiter")
    with TestClient(app) as theirs:
        login_as(theirs, user)
        response = client.post(f"/api/users/{user['id']}/reset-password")
        assert response.status_code == 200
        password = response.json()["one_time_password"]
        assert theirs.get("/api/auth/me").status_code == 401
    with SessionLocal() as db:
        stored = db.get(User, user["id"])
        assert stored.must_change_password is True
        assert auth.verify_password(stored.password_hash, password)
        assert not auth.verify_password(stored.password_hash, user["password"])
    assert audit("password_reset", user["id"])


def test_only_admins_manage_users(client):
    for role in ("recruiter", "interviewer"):
        login_as(client, role=role)
        assert client.get("/api/users").status_code == 403
        assert create(client).status_code == 403
        assert client.post("/api/users/1/deactivate").status_code == 403
