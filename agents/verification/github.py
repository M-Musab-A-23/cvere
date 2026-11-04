"""GitHub REST API access shared by the three GitHub verifiers.

Only api.github.com is read, and only for accounts and repositories the candidate's own links
name. `GITHUB_TOKEN` is used when set (higher request limit); without it requests are
unauthenticated. The rate-limit headers are respected: once GitHub says the limit is used up, no
further GitHub request is made in that run, and the claims that needed one are "unverifiable".
"""

from urllib.parse import urlencode

from .base import VerifyContext
from .http import FetchError

API = "https://api.github.com"
RATE_LIMITED = "The GitHub API rate limit was reached"
LANGUAGE_REPOS = 10  # most recently pushed owned repositories whose languages are counted


class Unavailable(Exception):
    """GitHub could not give an answer. Always becomes "unverifiable", never a contradiction."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def api_get(context: VerifyContext, path: str, params: dict | None = None):
    """(status, parsed JSON or None). 404 and 204 return (status, None). Raises Unavailable."""
    if context.state.get("github_limited"):
        raise Unavailable(RATE_LIMITED)
    if context.fetch is None:
        raise Unavailable("No network access in this mode")
    url = API + path + (f"?{urlencode(params)}" if params else "")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if context.github_token:
        headers["Authorization"] = f"Bearer {context.github_token}"
    try:
        reply = context.fetch(url, headers)
    except FetchError as exc:
        raise Unavailable(exc.reason) from exc

    remaining = reply.headers.get("x-ratelimit-remaining")
    if remaining == "0":
        context.state["github_limited"] = True
    body = reply.body[:2000].decode("utf-8", errors="replace").lower()
    if reply.status == 429 or (
        reply.status == 403
        and (remaining == "0" or "rate limit" in body or "retry-after" in reply.headers)
    ):
        context.state["github_limited"] = True
        raise Unavailable(RATE_LIMITED)
    if reply.status in (204, 404):
        return reply.status, None
    if reply.status != 200:
        raise Unavailable(f"GitHub answered with status {reply.status}")
    try:
        return 200, reply.json()
    except ValueError as exc:
        raise Unavailable("GitHub sent an answer that could not be read") from exc


def language_shares(languages: dict[str, int], top: int = 5) -> str:
    total = sum(languages.values())
    if not total:
        return "none"
    ranked = sorted(languages.items(), key=lambda item: -item[1])[:top]
    return ", ".join(f"{name} {round(100 * size / total)}%" for name, size in ranked)
