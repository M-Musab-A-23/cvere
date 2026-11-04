"""Login, sessions, CSRF and the rate limit."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import AuditLog, User, UserSession
from backend.tests.helpers import make_user

pytestmark = pytest.mark.usefixtures("anonymous")


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def clock(monkeypatch):
    """A clock the test can move; auth.now is what sessions and the rate limit read."""
    state = {"now": auth.now()}
    monkeypatch.setattr(auth, "now", lambda: state["now"])

    def advance(**delta):
        state["now"] += timedelta(**delta)

    return advance


def login(client, user, password=None):
    return client.post(
        "/api/auth/login",
        json={"email": user["email"], "password": password or user["password"]},
    )


def csrf_headers(client):
    return {auth.CSRF_HEADER: client.cookies.get(auth.CSRF_COOKIE)}


def audit_actions(email):
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter(AuditLog.actor_email == email).order_by(AuditLog.id).all()
        return [(r.action, r.actor_user_id) for r in rows]


# ---------- login ----------
def test_login_returns_the_user_and_sets_two_cookies(client):
    user = make_user("recruiter")
    response = login(client, user)
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == user["email"] and body["role"] == "recruiter"
    assert "password_hash" not in body and "password" not in body
    headers = response.headers.get_list("set-cookie")
    session_cookie = next(h for h in headers if h.startswith(auth.SESSION_COOKIE))
    csrf_cookie = next(h for h in headers if h.startswith(auth.CSRF_COOKIE))
    assert "httponly" in session_cookie.lower() and "samesite=lax" in session_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()
    assert client.get("/api/auth/me").json()["email"] == user["email"]


def test_the_email_is_case_insensitive(client):
    user = make_user("recruiter", email="Mixed.Case@Example.com")
    assert user["email"] == "mixed.case@example.com"
    assert login(client, {**user, "email": "MIXED.case@EXAMPLE.COM"}).status_code == 200


def test_the_session_token_is_stored_only_as_a_hash(client):
    user = make_user("recruiter")
    login(client, user)
    raw = client.cookies.get(auth.SESSION_COOKIE)
    with SessionLocal() as db:
        stored = [s.token_hash for s in db.query(UserSession).filter_by(user_id=user["id"])]
    assert stored == [auth.hash_token(raw)] and raw not in stored


def test_passwords_are_stored_as_argon2_hashes():
    user = make_user("recruiter")
    with SessionLocal() as db:
        stored = db.get(User, user["id"]).password_hash
    assert stored.startswith("$argon2") and user["password"] not in stored


def test_a_failed_login_does_not_say_whether_the_email_exists(client):
    user = make_user("recruiter")
    wrong_password = login(client, user, "not the password")
    unknown_email = client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "whatever it is"}
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert auth.SESSION_COOKIE not in wrong_password.headers.get("set-cookie", "")


def test_a_deactivated_user_cannot_log_in_and_gets_the_same_answer(client):
    user = make_user("recruiter", active=False)
    response = login(client, user)
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_login_and_logout_are_audited_without_the_password(client):
    user = make_user("recruiter")
    login(client, user, "wrong wrong wrong")
    login(client, user)
    client.post("/api/auth/logout", headers=csrf_headers(client))
    assert audit_actions(user["email"]) == [
        ("login_failed", None),
        ("login_succeeded", user["id"]),
        ("logout", user["id"]),
    ]
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter(AuditLog.actor_email == user["email"]).all()
        assert user["password"] not in str([r.detail for r in rows])
        assert "wrong wrong wrong" not in str([(r.detail, r.actor) for r in rows])


def test_logout_deletes_the_session(client):
    user = make_user("recruiter")
    login(client, user)
    assert client.post("/api/auth/logout", headers=csrf_headers(client)).status_code == 204
    with SessionLocal() as db:
        assert db.query(UserSession).filter_by(user_id=user["id"]).count() == 0
    client.cookies.set(auth.SESSION_COOKIE, "old")  # the browser dropped it; a copy is useless
    assert client.get("/api/auth/me").status_code == 401


# ---------- rate limit ----------
def test_five_failed_logins_in_a_window_lock_the_email_with_429(client, clock):
    user = make_user("recruiter")
    for _ in range(5):
        assert login(client, user, "nope nope nope").status_code == 401
    assert login(client, user, "nope nope nope").status_code == 429
    # even the right password is refused while locked, and the answer is the same for any email
    assert login(client, user).status_code == 429
    ghost = {"email": "ghost@example.com", "password": "x"}
    for _ in range(5):
        assert login(client, ghost).status_code == 401
    assert login(client, ghost).status_code == 429


def test_the_lock_ends_after_the_window(client, clock):
    user = make_user("recruiter")
    for _ in range(5):
        login(client, user, "nope nope nope")
    assert login(client, user).status_code == 429
    clock(minutes=16)
    assert login(client, user).status_code == 200


def test_the_limit_is_per_email_and_a_success_resets_the_count(client, clock):
    first, second = make_user("recruiter"), make_user("recruiter")
    for _ in range(4):
        login(client, first, "nope nope nope")
    assert login(client, second).status_code == 200
    assert login(client, first).status_code == 200  # 4 failures, then a success
    for _ in range(4):
        login(client, first, "nope nope nope")
    assert login(client, first).status_code == 200  # the count started again


# ---------- sessions ----------
def test_a_session_expires_eight_hours_after_the_last_request(client, clock):
    user = make_user("recruiter")
    login(client, user)
    clock(hours=7)
    assert client.get("/api/auth/me").status_code == 200  # slides the expiry
    clock(hours=7)
    assert client.get("/api/auth/me").status_code == 200  # 14 hours after login, still valid
    clock(hours=8, minutes=1)
    assert client.get("/api/auth/me").status_code == 401
    with SessionLocal() as db:
        assert db.query(UserSession).filter_by(user_id=user["id"]).count() == 0


def test_deactivating_a_user_kills_the_session(client):
    user = make_user("recruiter")
    login(client, user)
    with SessionLocal() as db:
        db.get(User, user["id"]).is_active = False
        db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_no_cookie_and_a_made_up_cookie_are_both_401(client):
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.set(auth.SESSION_COOKIE, "made-up")
    assert client.get("/api/auth/me").status_code == 401


# ---------- CSRF ----------


# ---------- changing your own password ----------
def test_a_user_changes_their_own_password(client):
    user = make_user("recruiter")
    login(client, user)
    other = TestClient(app)
    login(other, user)  # a second session, which the change ends

    new = "a brand new password"
    path = "/api/auth/change-password"
    bad = client.post(
        path,
        json={"current_password": "wrong", "new_password": new},
        headers=csrf_headers(client),
    )
    assert bad.status_code == 400
    short = client.post(
        path,
        json={"current_password": user["password"], "new_password": "short"},
        headers=csrf_headers(client),
    )
    assert short.status_code == 422
    ok = client.post(
        path,
        json={"current_password": user["password"], "new_password": new},
        headers=csrf_headers(client),
    )
    assert ok.status_code == 204
    assert client.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401
    assert login(TestClient(app), user).status_code == 401
    assert login(TestClient(app), user, new).status_code == 200
