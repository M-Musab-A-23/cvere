"""HTTP security headers on every response (OWASP A05 Security Misconfiguration).

One pure ASGI middleware, so streamed responses such as the CV file pass through untouched. The
Content-Security-Policy depends on what the response is:

- the built front end (text/html from frontend/dist): scripts, styles, fonts and requests only
  from this origin, no inline scripts, never framed by another page;
- a PDF (the CV and the offer letters): framed by this origin only, so the recruiter's candidate
  page and the offer preview can show it in an iframe while no other site can;
- FastAPI's documentation pages (development only): Swagger UI and ReDoc load from a CDN and run
  an inline script;
- anything else (the JSON API, calendar files, CSV): nothing may load or frame it.

A header a route has already set is kept, so an endpoint can choose its own.
"""

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")

FRONTEND_CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "connect-src 'self'",
        # The CV is framed from /api; the offer preview is a blob: URL made by the page. Chrome's
        # PDF viewer in a blob: frame runs under this policy, so object-src allows the same two.
        "frame-src 'self' blob:",
        "object-src 'self' blob:",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
PDF_CSP = "default-src 'none'; object-src 'self'; frame-ancestors 'self'"
API_CSP = "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
DOCS_CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net",
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly",
        "worker-src 'self' blob:",
        "frame-ancestors 'none'",
    ]
)
DOCS_PATHS = ("/docs", "/redoc")

COMMON = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
HSTS = "max-age=31536000; includeSubDomains"


def request_host(scope: Scope) -> str:
    """The host name the client asked for, without the port."""
    for name, value in scope.get("headers") or []:
        if name == b"host":
            host = value.decode("latin-1").strip().lower()
            if host.startswith("["):  # [::1]:8000
                return host[1 : host.find("]")] if "]" in host else host
            return host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    server = scope.get("server")
    return str(server[0]).lower() if server else ""


def is_local(scope: Scope) -> bool:
    return request_host(scope) in LOCAL_HOSTS


def policy_for(path: str, content_type: str) -> tuple[str, str]:
    """(Content-Security-Policy, X-Frame-Options) for a response."""
    content_type = content_type.split(";", 1)[0].strip().lower()
    if content_type == "application/pdf":
        return PDF_CSP, "SAMEORIGIN"
    if content_type == "text/html":
        if path.startswith(DOCS_PATHS):
            return DOCS_CSP, "DENY"
        return FRONTEND_CSP, "DENY"
    return API_CSP, "DENY"


def security_headers(scope: Scope, headers: MutableHeaders) -> None:
    """Add the headers this response does not already carry."""
    for name, value in COMMON.items():
        headers.setdefault(name, value)
    csp, frame_options = policy_for(scope.get("path", ""), headers.get("content-type", ""))
    headers.setdefault("Content-Security-Policy", csp)
    headers.setdefault("X-Frame-Options", frame_options)
    if not is_local(scope):
        headers.setdefault("Strict-Transport-Security", HSTS)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                security_headers(scope, MutableHeaders(scope=message))
            await send(message)

        await self.app(scope, receive, send_with_headers)


class StrictCORSMiddleware(CORSMiddleware):
    """Starlette's CORS middleware, except that a response to an origin that is not allowed gets
    no Access-Control-* header at all. Starlette adds Allow-Credentials to every response that
    has an Origin header; without Allow-Origin a browser ignores it, but credentials are only for
    the configured origins, so it is not sent either."""

    async def send(self, message: Message, send: Send, request_headers: Headers) -> None:
        async def strip(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if "access-control-allow-origin" not in headers:
                    for name in [k for k in headers.keys() if k.startswith("access-control-")]:
                        del headers[name]
            await send(message)

        await super().send(message, strip, request_headers)
