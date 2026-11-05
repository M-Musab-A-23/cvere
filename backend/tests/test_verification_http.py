"""The shared HTTP client: limits, cache, rate limit and the request log. No real network."""

import httpx
import pytest
import respx

from agents.verification.base import VerificationResult, evidence_item
from agents.verification.http import (
    MAX_BYTES,
    USER_AGENT,
    FetchError,
    HttpClient,
    RateLimiter,
    ResponseCache,
    check_host,
    resolve_public,
)


@pytest.fixture
def http(tmp_path):
    return HttpClient(
        cache=ResponseCache(tmp_path / "cache"),
        limiter=RateLimiter(interval=0),
        client=httpx.Client(),
        resolve_hosts=False,
    )


def fetch(http, url, **kwargs):
    log = []
    response = http.get(url, on_request=log.append, **kwargs)
    return response, log


@respx.mock
def test_sends_the_verifier_user_agent_and_nothing_else_about_the_candidate(http):
    route = respx.get("https://example.com/page").respond(200, text="hello")
    response, _ = fetch(http, "https://example.com/page")
    assert response.status == 200 and response.text() == "hello"
    sent = route.calls.last.request
    assert sent.headers["user-agent"] == USER_AGENT == "CVere-Verifier/0.1"
    assert set(sent.headers) <= {"host", "accept", "accept-encoding", "connection", "user-agent"}


@respx.mock
def test_log_has_domain_path_status_and_time_but_no_query_string(http):
    respx.get("https://example.com/a/b").respond(200, text="x")
    _, log = fetch(http, "https://example.com/a/b?token=secret&name=Ada")
    assert len(log) == 1
    entry = log[0]
    assert entry["domain"] == "example.com" and entry["path"] == "/a/b"
    assert entry["status"] == 200 and entry["elapsed_ms"] >= 0 and entry["cached"] is False
    assert "secret" not in str(entry) and "?" not in str(entry)


@respx.mock
def test_follows_two_redirects_and_logs_each_hop(http):
    respx.get("https://a.example.com/1").respond(302, headers={"location": "/2"})
    respx.get("https://a.example.com/2").respond(301, headers={"location": "/3"})
    respx.get("https://a.example.com/3").respond(200, text="done")
    response, log = fetch(http, "https://a.example.com/1")
    assert response.text() == "done"
    assert [e["path"] for e in log] == ["/1", "/2", "/3"]


@respx.mock
def test_a_third_redirect_is_refused(http):
    for n in range(1, 4):
        respx.get(f"https://a.example.com/{n}").respond(302, headers={"location": f"/{n + 1}"})
    with pytest.raises(FetchError, match="redirects"):
        http.get("https://a.example.com/1")


@respx.mock
def test_authorization_is_dropped_when_a_redirect_leaves_the_host(http):
    respx.get("https://api.example.com/x").respond(
        302, headers={"location": "https://other.example.org/y"}
    )
    other = respx.get("https://other.example.org/y").respond(200, text="ok")
    http.get("https://api.example.com/x", headers={"Authorization": "Bearer secret"})
    assert "authorization" not in other.calls.last.request.headers


@respx.mock
def test_a_response_over_one_megabyte_is_refused(http):
    respx.get("https://example.com/big").respond(200, content=b"x" * (MAX_BYTES + 1))
    with pytest.raises(FetchError, match="larger than 1 MB"):
        http.get("https://example.com/big")


@respx.mock
def test_a_declared_length_over_one_megabyte_is_refused_before_reading(http):
    respx.get("https://example.com/big").respond(
        200, content=b"x", headers={"content-length": str(MAX_BYTES + 5)}
    )
    with pytest.raises(FetchError, match="larger than 1 MB"):
        http.get("https://example.com/big")


@respx.mock
def test_a_response_of_exactly_one_megabyte_is_read(http):
    respx.get("https://example.com/edge").respond(200, content=b"x" * MAX_BYTES)
    assert len(http.get("https://example.com/edge").body) == MAX_BYTES


@respx.mock
def test_timeouts_and_connection_errors_become_fetch_errors(http):
    respx.get("https://slow.example.com/").mock(side_effect=httpx.ReadTimeout("slow"))
    respx.get("https://down.example.com/").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(FetchError, match="timed out"):
        http.get("https://slow.example.com/")
    with pytest.raises(FetchError, match="failed"):
        http.get("https://down.example.com/")


@respx.mock
def test_a_failed_request_is_still_logged(http):
    respx.get("https://down.example.com/p").mock(side_effect=httpx.ConnectError("refused"))
    log = []
    with pytest.raises(FetchError):
        http.get("https://down.example.com/p?q=1", on_request=log.append)
    assert log[0]["status"] is None and log[0]["path"] == "/p" and "error" in log[0]


# ---------- cache ----------
@respx.mock
def test_second_request_for_a_url_comes_from_the_cache(http):
    route = respx.get("https://example.com/c").respond(200, text="first")
    first, _ = fetch(http, "https://example.com/c")
    second, log = fetch(http, "https://example.com/c")
    assert route.call_count == 1
    assert second.cached and second.text() == "first" and not first.cached
    assert log[0]["cached"] is True


@respx.mock
def test_cache_key_is_the_whole_url_including_the_query(http):
    route = respx.get("https://example.com/c").respond(200, text="x")
    fetch(http, "https://example.com/c?a=1")
    fetch(http, "https://example.com/c?a=2")
    assert route.call_count == 2


@respx.mock
def test_cache_expires_after_24_hours(tmp_path):
    clock = [1000.0]
    cache = ResponseCache(tmp_path / "c", clock=lambda: clock[0])
    http = HttpClient(cache, RateLimiter(0), httpx.Client(), resolve_hosts=False)
    route = respx.get("https://example.com/t").respond(200, text="x")
    http.get("https://example.com/t")
    clock[0] += 24 * 3600 - 1
    http.get("https://example.com/t")
    assert route.call_count == 1
    clock[0] += 2
    http.get("https://example.com/t")
    assert route.call_count == 2


@respx.mock
def test_errors_and_rate_limit_answers_are_not_cached(http):
    route = respx.get("https://example.com/e").respond(503)
    http.get("https://example.com/e")
    http.get("https://example.com/e")
    assert route.call_count == 2
    limited = respx.get("https://example.com/r").respond(403)
    http.get("https://example.com/r")
    http.get("https://example.com/r")
    assert limited.call_count == 2


@respx.mock
def test_not_found_is_cached(http):
    route = respx.get("https://example.com/missing").respond(404)
    http.get("https://example.com/missing")
    http.get("https://example.com/missing")
    assert route.call_count == 1


# ---------- rate limit ----------
def test_rate_limiter_spaces_requests_to_one_domain_by_the_interval():
    now = [0.0]
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(1.0, clock=lambda: now[0], sleep=sleep)
    assert limiter.wait("a.com") == 0
    assert limiter.wait("a.com") == 1.0
    assert limiter.wait("a.com") == 1.0
    assert slept == [1.0, 1.0]


def test_rate_limiter_does_not_delay_other_domains_or_later_requests():
    now = [0.0]
    limiter = RateLimiter(1.0, clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))
    limiter.wait("a.com")
    assert limiter.wait("b.com") == 0
    now[0] += 5
    assert limiter.wait("a.com") == 0


@respx.mock
def test_the_http_client_waits_on_the_limiter_for_each_request(tmp_path):
    waits = []

    class Spy(RateLimiter):
        def wait(self, domain):
            waits.append(domain)
            return 0

    http = HttpClient(None, Spy(), httpx.Client(), resolve_hosts=False)
    respx.get("https://example.com/1").respond(200)
    respx.get("https://example.com/2").respond(200)
    http.get("https://example.com/1")
    http.get("https://example.com/2")
    assert waits == ["example.com", "example.com"]


# ---------- addresses ----------
@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.1",
        "169.254.169.254",
        "::1",
        "printer.local",
        "intranet",
        "db.internal",
    ],
)
def test_private_and_local_hosts_are_never_fetched(host):
    with pytest.raises(FetchError, match="local|private"):
        check_host(host, resolve=False)


def test_public_hosts_pass():
    check_host("github.com", resolve=False)
    check_host("8.8.8.8", resolve=False)


@respx.mock
def test_a_private_address_is_not_requested_and_the_attempt_is_logged(http):
    route = respx.get("http://127.0.0.1/admin").respond(200, text="secret")
    log = []
    with pytest.raises(FetchError):
        http.get("http://127.0.0.1/admin", on_request=log.append)
    assert route.call_count == 0 and log[0]["status"] is None


@respx.mock
def test_a_redirect_to_a_private_address_is_refused(http):
    respx.get("https://example.com/r").respond(302, headers={"location": "http://10.0.0.1/x"})
    with pytest.raises(FetchError, match="private"):
        http.get("https://example.com/r")


def test_other_schemes_are_refused(http):
    with pytest.raises(FetchError, match="http"):
        http.get("file:///etc/passwd")
    with pytest.raises(FetchError, match="http"):
        http.get("ftp://example.com/x")


# ---------- results ----------
def test_evidence_snippets_are_cut_to_200_characters():
    item = evidence_item("https://x.org", "word " * 100)
    assert len(item["snippet"]) <= 200 and item["snippet"].endswith("…")


def test_result_round_trips_and_clamps_confidence():
    result = VerificationResult(
        "supported", 1.7, "ok", [{"url": "https://x.org", "snippet": "s"}], verifier="v"
    )
    assert result.confidence == 1.0
    again = VerificationResult.from_dict(result.to_dict())
    assert (
        again.verdict == "supported" and again.verifier == "v" and again.evidence == result.evidence
    )


def test_unknown_verdicts_are_refused():
    with pytest.raises(ValueError):
        VerificationResult("maybe", 0.5, "?")


# ---------- DNS rebinding ----------
def answers(*per_lookup):
    """A getaddrinfo stand-in: each call returns the next list of addresses (the last one repeats)
    and the calls are recorded."""
    calls = []

    def lookup(host, port=None, **kwargs):
        calls.append(host)
        addresses = per_lookup[min(len(calls), len(per_lookup)) - 1]
        return [(2 if ":" not in a else 10, 1, 6, "", (a, port or 0)) for a in addresses]

    lookup.calls = calls
    return lookup


@pytest.fixture
def pinned(tmp_path):
    return HttpClient(None, RateLimiter(interval=0), httpx.Client(), resolve_hosts=True)


@pytest.mark.parametrize(
    "address",
    [
        "10.1.2.3",
        "172.16.0.9",
        "192.168.0.1",
        "127.0.0.1",
        "169.254.169.254",
        # Not a bind address: a destination the SSRF guard must refuse (bandit B104 misreads it).
        "0.0.0.0",  # nosec B104
        "224.0.0.1",
        "240.0.0.1",
        "100.64.0.1",
        "::1",
        "fe80::1",
        "fc00::1",
        "ff02::1",
        "::",
        "::ffff:127.0.0.1",
        "::ffff:10.0.0.1",
        "64:ff9b::7f00:1",
    ],
)
def test_resolve_public_refuses_every_kind_of_non_public_address(monkeypatch, address):
    monkeypatch.setattr("socket.getaddrinfo", answers([address]))
    with pytest.raises(FetchError, match="private"):
        resolve_public("evil.example.com")


def test_resolve_public_checks_every_address_and_returns_the_first(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", answers(["93.184.216.34", "2606:2800:220:1::1"]))
    assert resolve_public("example.com") == "93.184.216.34"
    monkeypatch.setattr("socket.getaddrinfo", answers(["93.184.216.34", "10.0.0.1"]))
    with pytest.raises(FetchError, match="private"):
        resolve_public("example.com")


def test_an_unresolvable_name_is_a_fetch_error(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("no such host")

    monkeypatch.setattr("socket.getaddrinfo", fail)
    with pytest.raises(FetchError, match="could not be resolved"):
        resolve_public("nowhere.example.com")


@respx.mock
def test_the_connection_goes_to_the_address_that_was_checked_and_keeps_host_and_sni(
    pinned, monkeypatch
):
    lookup = answers(["93.184.216.34"], ["10.0.0.5"])  # a second lookup would be rebinding
    monkeypatch.setattr("socket.getaddrinfo", lookup)
    route = respx.get("https://93.184.216.34/a?x=1").respond(200, text="ok")
    log = []
    response = pinned.get("https://example.com/a?x=1", on_request=log.append)
    assert response.status == 200 and lookup.calls == ["example.com"]  # resolved exactly once
    request = route.calls.last.request
    assert request.headers["host"] == "example.com"
    assert request.extensions["sni_hostname"] == "example.com"
    assert log[0]["domain"] == "example.com"  # the log names the host, not the address


@respx.mock
def test_a_non_default_port_stays_in_the_host_header_and_ipv6_is_bracketed(pinned, monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", answers(["2606:2800:220:1::1"]))
    route = respx.get("http://[2606:2800:220:1::1]:8080/x").respond(200)
    pinned.get("http://example.com:8080/x")
    request = route.calls.last.request
    assert request.headers["host"] == "example.com:8080"
    assert "sni_hostname" not in request.extensions  # plain http has no TLS name


@respx.mock
def test_a_name_that_resolves_to_a_private_address_is_never_requested(pinned, monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", answers(["93.184.216.34", "127.0.0.1"]))
    route = respx.get(url__regex=r".*").respond(200)
    log = []
    with pytest.raises(FetchError, match="private"):
        pinned.get("https://rebind.example.com/", on_request=log.append)
    assert route.call_count == 0 and log[0]["status"] is None


@respx.mock
def test_public_then_private_resolution_cannot_redirect_the_connection(pinned, monkeypatch):
    # The first lookup is public. If the client looked the name up again to connect, the second
    # answer would be private. It connects to the first answer instead.
    lookup = answers(["93.184.216.34"], ["169.254.169.254"])
    monkeypatch.setattr("socket.getaddrinfo", lookup)
    public = respx.get("https://93.184.216.34/").respond(200, text="public")
    private = respx.get("https://169.254.169.254/").respond(200, text="metadata")
    assert pinned.get("https://rebind.example.com/").text() == "public"
    assert public.call_count == 1 and private.call_count == 0


@respx.mock
def test_a_redirect_to_a_host_that_resolves_to_a_private_address_is_blocked(pinned, monkeypatch):
    lookup = answers(["93.184.216.34"], ["10.0.0.1"])
    monkeypatch.setattr("socket.getaddrinfo", lookup)
    respx.get("https://93.184.216.34/start").respond(
        302, headers={"location": "https://inner.example.org/secret"}
    )
    private = respx.get(url__regex=r"https://10\.0\.0\.1/.*").respond(200, text="secret")
    log = []
    with pytest.raises(FetchError, match="private"):
        pinned.get("https://example.com/start", on_request=log.append)
    assert lookup.calls == ["example.com", "inner.example.org"]  # each hop is resolved and checked
    assert private.call_count == 0
    assert [entry["domain"] for entry in log] == ["example.com", "inner.example.org"]


@respx.mock
def test_each_redirect_hop_is_pinned_to_its_own_checked_address(pinned, monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", answers(["93.184.216.34"], ["151.101.1.69"]))
    respx.get("https://93.184.216.34/a").respond(
        301, headers={"location": "https://cdn.example.net/b"}
    )
    final = respx.get("https://151.101.1.69/b").respond(200, text="done")
    assert pinned.get("https://example.com/a").text() == "done"
    assert final.calls.last.request.headers["host"] == "cdn.example.net"


@respx.mock
def test_a_literal_public_address_is_requested_as_given_without_a_lookup(pinned, monkeypatch):
    lookup = answers(["10.0.0.1"])
    monkeypatch.setattr("socket.getaddrinfo", lookup)
    respx.get("http://8.8.8.8/x").respond(200)
    assert pinned.get("http://8.8.8.8/x").status == 200 and lookup.calls == []
