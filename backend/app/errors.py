"""Error responses that tell the client what went wrong and nothing about the server
(OWASP A04 Insecure Design, A05 Security Misconfiguration).

- A request that fails validation gets 422 with, per problem, only where it is (`loc`), what is
  wrong (`msg`) and its kind (`type`). FastAPI's default also echoes the submitted value
  (`input`), which can be a password, and internal context (`ctx`, `url`).
- An unexpected exception gets a plain 500 {"detail": "Internal server error"}; the traceback
  goes to the server log only.
- Every error text that reaches a client or is stored for one (job errors, parse errors) passes
  through `redact_paths`, which replaces file system paths with "[path]".
- A request body larger than MAX_REQUEST_BYTES is refused with 413 before it is read, or as soon
  as the bytes read pass the limit when the client sent no Content-Length.
"""

import logging
import os
import re
import sys
import tempfile
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

REDACTED = "[path]"
# An absolute POSIX path of two or more parts, not part of a URL ("https://host/a/b") or of an
# API path ("/api/jobs/3"), or a Windows path ("C:\\...", "\\\\server\\share").
_POSIX = re.compile(r"(?<![\w:/.~-])/(?!api/)(?:[\w.~@+-]+/)+[\w.~@+-]*")
# Folder names in a Windows path may hold spaces ("C:\\Users\\Jane Doe\\..."), the last part not.
_WINDOWS = re.compile(r"(?:\b[A-Za-z]:|\\\\[\w.$-]+)\\(?:[^\n\"'<>|*?\\]+\\)*[^\s\"'<>|*?\\]*")


_AFTER_MARK = re.compile(r"\[path\][^\s\"'<>,;]*")


def _known_roots() -> list[str]:
    """Folders the server uses, as configured (often relative) and resolved. Replaced first, so a
    path with a space in it, or a relative one such as data/uploads/<file>, is caught too."""
    from .config import settings

    roots = {
        str(Path(__file__).resolve().parents[2]),
        os.getcwd(),
        tempfile.gettempdir(),
        sys.prefix,
        *sys.path,
    }
    for folder in (settings.upload_dir, settings.offer_dir, settings.llm_cache_dir):
        roots |= {folder, str(Path(folder).resolve())}
    return sorted((r for r in roots if r and len(r) > 3), key=len, reverse=True)


def redact_paths(text: str | None) -> str | None:
    """The text with every file system path in it replaced by "[path]"."""
    if not text:
        return text
    for root in _known_roots():
        text = text.replace(root, REDACTED)
    text = _WINDOWS.sub(REDACTED, text)
    text = _POSIX.sub(REDACTED, text)
    return _AFTER_MARK.sub(REDACTED, text)


def _redact_detail(detail):
    if isinstance(detail, str):
        return redact_paths(detail)
    if isinstance(detail, list):
        return [_redact_detail(item) for item in detail]
    if isinstance(detail, dict):
        return {key: _redact_detail(value) for key, value in detail.items()}
    return detail


def validation_problems(errors) -> list[dict]:
    return [
        {
            "loc": list(error.get("loc", ())),
            "msg": redact_paths(str(error.get("msg", ""))),
            "type": error.get("type", "value_error"),
        }
        for error in errors
    ]


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": validation_problems(exc.errors())})


async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    from fastapi.responses import Response

    if exc.status_code in (204, 304):
        return Response(status_code=exc.status_code, headers=exc.headers)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": _redact_detail(exc.detail)},
        headers=exc.headers,
    )


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(HTTPException, http_error)


INTERNAL_ERROR = b'{"detail":"Internal server error"}'


class InternalErrorMiddleware:
    """Turns an unexpected exception into a plain JSON 500. It sits inside the security headers
    middleware, so the 500 gets the headers too (Starlette's own handler is outside it)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            logger.exception("Unhandled error in %s %s", scope.get("method"), scope.get("path"))
            if started:
                raise
            await send(
                {
                    "type": "http.response.start",
                    "status": 500,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(INTERNAL_ERROR)).encode()),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": INTERNAL_ERROR})


class BodyTooLarge(HTTPException):
    def __init__(self, limit: int) -> None:
        megabytes = limit / (1024 * 1024)
        super().__init__(413, f"The request is too large (the limit is {megabytes:g} MB)")


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None:
            try:
                too_large = int(declared) > self.max_bytes
            except ValueError:
                too_large = True
            if too_large:
                response = JSONResponse(
                    status_code=413, content={"detail": BodyTooLarge(self.max_bytes).detail}
                )
                await response(scope, receive, send)
                return
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise BodyTooLarge(self.max_bytes)
            return message

        await self.app(scope, limited_receive, send)
