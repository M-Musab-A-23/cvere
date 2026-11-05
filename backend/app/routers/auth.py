"""Login, logout and who am I."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import auth
from ..audit import Actor, record
from ..config import settings
from ..db import get_db
from ..models import AuditLog, User
from ..schemas import UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])

BAD_LOGIN = "Incorrect email or password"
# Fixed message and fixed status: nothing here says whether the email has an account.
TOO_MANY = "Too many failed attempts. Try again in a few minutes."


class LoginBody(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1000)


class PasswordChangeBody(BaseModel):
    current_password: str = Field(max_length=1000)
    new_password: str = Field(max_length=1000)


def recent_failures(db: Session, email: str) -> int:
    """Failed logins for this email in the window, not counting any from before its last success."""
    since = auth.now() - timedelta(minutes=settings.login_window_minutes)
    last_success = db.scalar(
        select(func.max(AuditLog.id)).where(
            AuditLog.action == "login_succeeded", AuditLog.actor_email == email
        )
    )
    query = select(func.count()).where(
        AuditLog.action == "login_failed",
        AuditLog.actor_email == email,
        AuditLog.created_at >= since,
    )
    if last_success is not None:
        query = query.where(AuditLog.id > last_success)
    return db.scalar(query) or 0


def client_ip(request: Request) -> str | None:
    """The address the request came from. Behind a proxy this is the proxy; the server is meant
    to run without one, and a forwarded header is not trusted because anyone can send it."""
    return request.client.host if request.client else None


def recent_failures_from_ip(db: Session, ip: str | None) -> int:
    """Failed logins from this address in the window, for any email. A success does not reset
    it: one account that works must not unlock guessing at the others."""
    if ip is None:
        return 0
    since = auth.now() - timedelta(minutes=settings.login_window_minutes)
    details = db.scalars(
        select(AuditLog.detail).where(
            AuditLog.action == "login_failed", AuditLog.created_at >= since
        )
    ).all()
    return sum(1 for d in details if (d or {}).get("ip") == ip)


def set_session_cookies(request: Request, response: Response, token: str) -> None:
    secure = auth.cookie_secure(request)
    response.set_cookie(
        auth.SESSION_COOKIE, token, httponly=True, samesite="lax", secure=secure, path="/"
    )
    # Readable by the page's script on purpose: it is sent back in a header (double submit).
    response.set_cookie(
        auth.CSRF_COOKIE,
        auth.csrf_token_for(token),
        httponly=False,
        samesite="lax",
        secure=secure,
        path="/",
    )


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    response.delete_cookie(auth.CSRF_COOKIE, path="/")


@router.post("/login", response_model=UserOut)
def login(body: LoginBody, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    ip = client_ip(request)
    if (
        recent_failures(db, email) >= settings.login_max_failures
        or recent_failures_from_ip(db, ip) >= settings.login_max_failures_per_ip
    ):
        raise HTTPException(status_code=429, detail=TOO_MANY)
    user = db.scalar(select(User).where(User.email == email))
    password_ok = auth.verify_password(user.password_hash if user else None, body.password)
    if user is None or not user.is_active or not password_ok:
        # created_at is set here, not by the database, so the rate limit and the tests agree on
        # the clock.
        entry = record(db, Actor(email, None, email), "login_failed", "user", None, {"ip": ip})
        entry.created_at = auth.now()
        db.commit()
        raise HTTPException(status_code=401, detail=BAD_LOGIN)
    if auth.needs_rehash(user.password_hash):
        user.password_hash = auth.hash_password(body.password)
    user.last_login_at = auth.now()
    auth.purge_expired(db)
    token = auth.create_session(db, user, request.headers.get("user-agent"))
    entry = record(db, user, "login_succeeded", "user", user.id)
    entry.created_at = auth.now()
    db.commit()
    set_session_cookies(request, response, token)
    return user


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    user: User = Depends(auth.require_role(allow_password_change=True)),
    db: Session = Depends(get_db),
):
    token_hash = auth.current_session_token_hash(request)
    for session in user.sessions:
        if session.token_hash == token_hash:
            db.delete(session)
    record(db, user, "logout", "user", user.id)
    db.commit()
    response = Response(status_code=204)
    clear_session_cookies(response)
    return response


@router.get("/me", response_model=UserOut)
def me(
    request: Request,
    response: Response,
    user: User = Depends(auth.require_role(allow_password_change=True)),
):
    """The logged-in user. A CSRF cookie that is not this session's token (SECRET_KEY has changed
    since the login) is set again, so the session carries on."""
    token = request.state.session_token
    if request.cookies.get(auth.CSRF_COOKIE) != auth.csrf_token_for(token):
        set_session_cookies(request, response, token)
    return user


@router.post("/change-password", status_code=204)
def change_password(
    body: PasswordChangeBody,
    request: Request,
    user: User = Depends(auth.require_role(allow_password_change=True)),
    db: Session = Depends(get_db),
):
    """Change your own password. Your other sessions end; this one stays."""
    if not auth.verify_password(user.password_hash, body.current_password):
        raise HTTPException(status_code=400, detail="The current password is not correct")
    problem = auth.check_password_rules(body.new_password)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    if body.new_password == body.current_password:
        raise HTTPException(
            status_code=422, detail="Choose a password different from the current one"
        )
    user.password_hash = auth.hash_password(body.new_password)
    user.must_change_password = False
    auth.delete_sessions(db, user.id, keep_token_hash=auth.current_session_token_hash(request))
    record(db, user, "password_changed", "user", user.id)
    db.commit()
    return Response(status_code=204)
