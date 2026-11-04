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


def test_twenty_failed_logins_from_one_ip_lock_that_ip_for_every_email(clock):
    with TestClient(app, client=("203.0.113.7", 50000)) as client:
        user = make_user("recruiter")
        for i in range(20):  # four per email, so no email reaches its own limit of five
            ghost = {"email": f"ip-guess-{i // 4}@example.com", "password": "x"}
            assert login(client, ghost).status_code == 401
        assert login(client, user).status_code == 429  # a right password from that IP, too
        assert login(client, {"email": "new@example.com", "password": "x"}).status_code == 429
    with TestClient(app, client=("203.0.113.8", 50000)) as other:
        assert login(other, user).status_code == 200  # another address is not affected


def test_the_ip_lock_ends_after_the_window_and_a_success_does_not_reset_it(clock):
    with TestClient(app, client=("203.0.113.9", 50000)) as client:
        user = make_user("recruiter")
        for i in range(19):
            login(client, {"email": f"ip-window-{i // 4}@example.com", "password": "x"})
        assert login(client, user).status_code == 200  # 19 failures: still allowed
        login(client, {"email": "ip-window-last@example.com", "password": "x"})
        assert login(client, user).status_code == 429  # the success did not reset the count
        clock(minutes=16)
        assert login(client, user).status_code == 200


def test_a_failed_login_records_the_ip_address(client):
    login(client, {"email": "ip-recorded@example.com", "password": "x"})
    with SessionLocal() as db:
        entry = db.query(AuditLog).filter(AuditLog.actor_email == "ip-recorded@example.com").one()
        assert entry.detail == {"ip": "testclient"}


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


# ---------- CSRF and the forced password change ----------
def test_a_logged_in_post_needs_the_csrf_header(client):
    user = make_user("admin")
    login(client, user)
    path = "/api/jobs"
    body = {"title": "T", "description": "D"}
    assert client.post(path, json=body).status_code == 403
    assert client.post(path, json=body, headers={auth.CSRF_HEADER: "wrong"}).status_code == 403
    assert client.post(path, json=body, headers=csrf_headers(client)).status_code == 201


def test_the_csrf_cookie_alone_or_the_header_alone_is_not_enough(client):
    user = make_user("admin")
    login(client, user)
    token = client.cookies.get(auth.CSRF_COOKIE)
    client.cookies.delete(auth.CSRF_COOKIE)
    assert (
        client.post(
            "/api/jobs", json={"title": "T", "description": "D"}, headers={auth.CSRF_HEADER: token}
        ).status_code
        == 403
    )


def test_a_csrf_token_of_another_session_is_refused(client):
    first, second = make_user("admin"), make_user("admin")
    with TestClient(app) as other:
        login(other, second)
        stolen = other.cookies.get(auth.CSRF_COOKIE)
    login(client, first)
    client.cookies.set(auth.CSRF_COOKIE, stolen)
    response = client.post(
        "/api/jobs", json={"title": "T", "description": "D"}, headers={auth.CSRF_HEADER: stolen}
    )
    assert response.status_code == 403


def test_get_requests_need_no_csrf_header(client):
    login(client, make_user("recruiter"))
    assert client.get("/api/jobs").status_code == 200


# ---------- changing your own password ----------


def test_a_user_who_must_change_the_password_can_do_nothing_else(client):
    user = make_user("recruiter", must_change_password=True)
    assert login(client, user).json()["must_change_password"] is True
    blocked = client.get("/api/jobs")
    assert blocked.status_code == 403 and blocked.json()["detail"] == "password_change_required"
    assert client.get("/api/auth/me").status_code == 200
    changed = client.post(
        "/api/auth/change-password",
        json={"current_password": user["password"], "new_password": "my own new password"},
        headers=csrf_headers(client),
    )
    assert changed.status_code == 204
    assert client.get("/api/jobs").status_code == 200
