"""Passwords, sessions, CSRF and the role checks every protected route uses.

A login creates a row in `sessions`. The browser gets the random token in an httpOnly cookie and
the table keeps only its SHA-256, so a copy of the database cannot be used to log in. The session
lasts SESSION_HOURS from the last request (sliding). A second, readable cookie carries the CSRF
token, which the front end sends back in the X-CSRF-Token header on every request that changes
something; the token is an HMAC of the session token under SECRET_KEY, so one cannot be used with
another session. GET /api/auth/me sets it again, so a new SECRET_KEY does not end the sessions.

Routes declare who may use them with `require_role(...)`, as a router or a route dependency.
tests/test_route_protection.py walks every registered route and fails for one that neither has
such a dependency nor is in the public allowlist.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from functools import cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User, UserRole, UserSession

SESSION_COOKIE = "cvere_session"
CSRF_COOKIE = "cvere_csrf"
CSRF_HEADER = "X-CSRF-Token"
MIN_PASSWORD_LENGTH = 10
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
# Seconds between two writes of last_seen_at; the expiry only slides when it is written.
TOUCH_INTERVAL = 60

ALL_ROLES = tuple(r.value for r in UserRole)
STAFF = ("admin", "recruiter")

_hasher = PasswordHasher()
_dummy_hash: str | None = None


def now() -> datetime:
    """The current time, naive UTC like every timestamp in the database. Tests replace it."""
    return datetime.now(UTC).replace(tzinfo=None)


# ---------- passwords ----------
def check_password_rules(password: str) -> str | None:
    """Why this password is not acceptable, or None."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"The password must be at least {MIN_PASSWORD_LENGTH} characters"
    return None


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """True when the password matches. With no stored hash (an unknown email) it still does the
    work of a check, so the time taken does not tell whether the email exists."""
    global _dummy_hash
    if password_hash is None:
        if _dummy_hash is None:
            _dummy_hash = _hasher.hash("not-a-real-password")
        try:
            _hasher.verify(_dummy_hash, password)
        except VerificationError:
            pass
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def generate_password() -> str:
    """A one-time password for a new user: long enough to be safe, easy to read out."""
    return secrets.token_urlsafe(12)


# ---------- sessions ----------
def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token_for(session_token: str) -> str:
    """HMAC of the session token under SECRET_KEY: only the server can make the token of a
    session, even for someone who learns the session token's hash."""
    key = settings.secret_key.encode()
    return hmac.new(key, b"csrf:" + session_token.encode(), hashlib.sha256).hexdigest()


def session_lifetime() -> timedelta:
    return timedelta(hours=settings.session_hours)


def create_session(db: Session, user: User, user_agent: str | None) -> str:
    """Start a session for the user and return the raw token (shown once, to the cookie)."""
    token = secrets.token_urlsafe(32)
    moment = now()
    db.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user.id,
            created_at=moment,
            expires_at=moment + session_lifetime(),
            last_seen_at=moment,
            user_agent=(user_agent or "")[:300] or None,
        )
    )
    return token


def delete_sessions(db: Session, user_id: int, keep_token_hash: str | None = None) -> int:
    rows = db.scalars(select(UserSession).where(UserSession.user_id == user_id)).all()
    count = 0
    for row in rows:
        if row.token_hash != keep_token_hash:
            db.delete(row)
            count += 1
    return count


def purge_expired(db: Session) -> None:
    for row in db.scalars(select(UserSession).where(UserSession.expires_at <= now())).all():
        db.delete(row)


def cookie_secure(request: Request) -> bool:
    if settings.cookie_secure is not None:
        return settings.cookie_secure
    return request.url.scheme == "https" or request.url.hostname not in (
        "localhost",
        "127.0.0.1",
        "::1",
    )


# ---------- the dependencies ----------
def load_session(request: Request, db: Session) -> UserSession | None:
    """The live session of this request, or None. An expired one (or one of a deactivated user)
    is removed; a live one has its expiry pushed forward."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None:
        return None
    moment = now()
    if session.expires_at <= moment or not session.user.is_active:
        db.delete(session)
        db.commit()
        return None
    if (moment - session.last_seen_at).total_seconds() >= TOUCH_INTERVAL:
        session.last_seen_at = moment
        session.expires_at = moment + session_lifetime()
        db.commit()
    request.state.session_token = token
    return session


def check_csrf(request: Request) -> None:
    """Every request that changes something must send the CSRF token in a header and in its
    cookie, and both must be the token of this session."""
    if request.method in SAFE_METHODS:
        return
    token = request.cookies.get(SESSION_COOKIE, "")
    header = request.headers.get(CSRF_HEADER, "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    expected = csrf_token_for(token)
    if not (
        header and hmac.compare_digest(header, expected) and hmac.compare_digest(cookie, expected)
    ):
        raise HTTPException(status_code=403, detail="Missing or invalid CSRF token")


@cache
def require_role(*roles: str, allow_password_change: bool = False):
    """A dependency that needs a logged-in user whose role is one of `roles` (any role if none
    are given) and returns that user. Equal arguments give the same function, so a router and one
    of its routes can both depend on it and FastAPI runs it once per request."""
    allowed = frozenset(roles or ALL_ROLES)

    def dependency(request: Request, db: Session = Depends(get_db)) -> User:
        session = load_session(request, db)
        if session is None:
            raise HTTPException(status_code=401, detail="Not logged in")
        user = session.user
        check_csrf(request)
        if user.must_change_password and not allow_password_change:
            raise HTTPException(status_code=403, detail="password_change_required")
        if user.role.value not in allowed:
            raise HTTPException(status_code=403, detail="You do not have access to this")
        request.state.user = user
        return user

    dependency.cvere_roles = allowed  # read by the route-protection test
    return dependency


def current_session_token_hash(request: Request) -> str | None:
    token = getattr(request.state, "session_token", None)
    return hash_token(token) if token else None


# The three checks the routers use. Equal arguments give the same function (see require_role).
anyone = require_role()  # any logged-in user
staff = require_role(*STAFF)  # admin or recruiter
admin_only = require_role("admin")
