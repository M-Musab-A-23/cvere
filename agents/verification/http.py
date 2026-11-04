"""The one place verifiers reach the network.

Rules enforced here for every request:

* A shared httpx client with a 10 second timeout, a 1 MB response cap and the user agent
  "CVere-Verifier/0.1". Redirects are followed by hand, at most two, and every hop is checked.
* Only http and https, and never a private, loopback or link-local address.
* At most one request per second to the same domain.
* Responses worth keeping are cached on disk for 24 hours, keyed by URL.
* Each request calls `on_request` with the domain, the path (no query string), the status and the
  time taken, so the caller can write it to the audit log.
* A request carries only the URL and the headers the caller passes. Nothing about the candidate
  is added. An Authorization header is dropped when a redirect leaves the original host.
"""

import base64
import hashlib
import ipaddress
import json
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

USER_AGENT = "CVere-Verifier/0.1"
TIMEOUT_SECONDS = 10.0
MAX_REDIRECTS = 2
MAX_BYTES = 1024 * 1024
RATE_INTERVAL_SECONDS = 1.0
CACHE_TTL_SECONDS = 24 * 60 * 60
CACHEABLE_STATUSES = (200, 404, 410)
_REDIRECTS = (301, 302, 303, 307, 308)
_LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home", ".corp")


class FetchError(Exception):
    """A request could not be made or finished. The reason is safe to show to a recruiter."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class HttpResponse:
    url: str
    status: int
    headers: dict[str, str] = field(default_factory=dict)  # lower-case names
    body: bytes = b""
    cached: bool = False

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.body)


def _public_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    return ip.is_global and not ip.is_multicast


def check_host(host: str | None, resolve: bool = True) -> None:
    """Refuse hosts that are not on the public internet. Raises FetchError."""
    if not host:
        raise FetchError("The link has no host name")
    host = host.lower().rstrip(".")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not _public_address(host):
            raise FetchError("The link points to a private address, which is never fetched")
        return
    if host == "localhost" or host.endswith(_LOCAL_SUFFIXES) or "." not in host:
        raise FetchError("The link points to a local address, which is never fetched")
    if not resolve:
        return
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return  # unresolvable: the request itself will fail and say so
    if any(not _public_address(info[4][0]) for info in infos):
        raise FetchError("The link resolves to a private address, which is never fetched")


class RateLimiter:
    """At most one request per `interval` seconds to each domain."""

    def __init__(
        self,
        interval: float = RATE_INTERVAL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.interval = interval
        self._clock, self._sleep = clock, sleep
        self._next: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, domain: str) -> float:
        """Block until a request to `domain` is allowed. Returns the seconds waited."""
        with self._lock:
            now = self._clock()
            start = max(now, self._next.get(domain, 0.0))
            self._next[domain] = start + self.interval
        delay = start - now
        if delay > 0:
            self._sleep(delay)
        return max(delay, 0.0)


class ResponseCache:
    """Responses on disk, one file per URL, valid for `ttl` seconds."""

    def __init__(
        self,
        directory: str | Path,
        ttl: float = CACHE_TTL_SECONDS,
        clock: Callable[[], float] = time.time,
    ):
        self.directory = Path(directory)
        self.ttl = ttl
        self._clock = clock

    def _path(self, url: str) -> Path:
        return self.directory / f"{hashlib.sha256(url.encode()).hexdigest()}.json"

    def get(self, url: str) -> HttpResponse | None:
        path = self._path(url)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if self._clock() - data["stored_at"] > self.ttl:
                return None
            return HttpResponse(
                url=data["url"],
                status=data["status"],
                headers=data["headers"],
                body=base64.b64decode(data["body"]),
                cached=True,
            )
        except (OSError, ValueError, KeyError):
            return None

    def put(self, url: str, response: HttpResponse) -> None:
        if response.status not in CACHEABLE_STATUSES:
            return
        keep = {k: v for k, v in response.headers.items() if k == "content-type"}
        data = {
            "url": response.url,
            "status": response.status,
            "headers": keep,
            "body": base64.b64encode(response.body).decode(),
            "stored_at": self._clock(),
        }
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            self._path(url).write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass  # a cache that cannot be written only costs a repeat request


_shared_client: httpx.Client | None = None
_client_lock = threading.Lock()


def shared_client() -> httpx.Client:
    """The one httpx client every verifier uses."""
    global _shared_client
    with _client_lock:
        if _shared_client is None:
            _shared_client = httpx.Client(
                timeout=TIMEOUT_SECONDS,
                follow_redirects=False,
                headers={"User-Agent": USER_AGENT},
            )
        return _shared_client


# Shared by every run so the one-request-per-second rule holds across applications.
_shared_limiter = RateLimiter()


def shared_limiter(interval: float | None = None) -> RateLimiter:
    if interval is not None:
        _shared_limiter.interval = interval
    return _shared_limiter


class HttpClient:
    def __init__(
        self,
        cache: ResponseCache | None = None,
        limiter: RateLimiter | None = None,
        client: httpx.Client | None = None,
        resolve_hosts: bool = True,
    ):
        self.cache = cache
        self.limiter = limiter or shared_limiter()
        self.client = client or shared_client()
        self.resolve_hosts = resolve_hosts

    def get(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        on_request: Callable[[dict], None] | None = None,
    ) -> HttpResponse:
        """GET `url`. Raises FetchError if the page cannot be read."""
        log = on_request or (lambda entry: None)
        if self.cache and (hit := self.cache.get(url)):
            log(_entry(urlsplit(url), hit.status, 0, cached=True))
            return hit

        origin = urlsplit(url).hostname
        current = url
        for hop in range(MAX_REDIRECTS + 1):
            parts = urlsplit(current)
            started = time.monotonic()
            try:
                if parts.scheme not in ("http", "https"):
                    raise FetchError("Only http and https links are fetched")
                check_host(parts.hostname, self.resolve_hosts)
                self.limiter.wait(parts.hostname)
                sent = dict(headers or {})
                if parts.hostname != origin:
                    sent.pop("Authorization", None)
                response = self._once(current, sent)
            except FetchError as exc:
                log(_entry(parts, None, _ms(started), error=exc.reason))
                raise
            log(_entry(parts, response.status, _ms(started)))
            if response.status in _REDIRECTS and (target := response.headers.get("location")):
                if hop == MAX_REDIRECTS:
                    raise FetchError(f"More than {MAX_REDIRECTS} redirects")
                current = urljoin(current, target)
                continue
            if self.cache:
                self.cache.put(url, response)
            return response
        raise FetchError(f"More than {MAX_REDIRECTS} redirects")  # pragma: no cover

    def _once(self, url: str, headers: dict[str, str]) -> HttpResponse:
        try:
            with self.client.stream(
                "GET", url, headers={"User-Agent": USER_AGENT, **headers}, timeout=TIMEOUT_SECONDS
            ) as reply:
                declared = reply.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > MAX_BYTES:
                    raise FetchError("The response is larger than 1 MB")
                body = bytearray()
                for chunk in reply.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise FetchError("The response is larger than 1 MB")
                return HttpResponse(
                    url=url,
                    status=reply.status_code,
                    headers={k.lower(): v for k, v in reply.headers.items()},
                    body=bytes(body),
                )
        except httpx.TimeoutException as exc:
            raise FetchError("The request timed out") from exc
        except httpx.HTTPError as exc:
            raise FetchError(f"The request failed ({type(exc).__name__})") from exc


def _ms(started: float) -> int:
    return round((time.monotonic() - started) * 1000)


def _entry(parts, status: int | None, ms: int, cached: bool = False, error: str | None = None):
    """What gets logged: the domain and path only, never the query string."""
    entry = {
        "domain": (parts.hostname or "").lower(),
        "path": parts.path or "/",
        "status": status,
        "elapsed_ms": ms,
        "cached": cached,
    }
    if error:
        entry["error"] = error
    return entry
