"""Reading the links a claim carries. Pure functions; nothing here touches the network."""

import re
from urllib.parse import urlsplit

from agents.assessment.claims import Claim

_GITHUB_HOSTS = ("github.com", "www.github.com")
_RESERVED_OWNERS = {
    "orgs",
    "topics",
    "features",
    "about",
    "settings",
    "marketplace",
    "sponsors",
    "pricing",
    "login",
    "explore",
    "collections",
    "enterprise",
}
LINKEDIN_REASON = "LinkedIn cannot be checked automatically"


def claim_url(claim: Claim) -> str | None:
    """The link a claim points to: a link claim's own URL, or the link of a project or entry."""
    url = claim.meta.get("url") or claim.meta.get("link")
    return url if isinstance(url, str) and url.strip() else None


def full_url(url: str) -> str:
    url = url.strip()
    return url if "://" in url else f"https://{url}"


def host_of(url: str) -> str:
    return (urlsplit(full_url(url)).hostname or "").lower().removeprefix("www.")


def is_linkedin(url: str | None) -> bool:
    host = host_of(url) if url else ""
    return host == "linkedin.com" or host.endswith(".linkedin.com") or host == "lnkd.in"


def is_github(url: str | None) -> bool:
    return bool(url) and urlsplit(full_url(url)).hostname in _GITHUB_HOSTS


_PUBLICATION_HOSTS = ("doi.org", "dx.doi.org", "arxiv.org")


def is_publication_link(url: str | None) -> bool:
    """A DOI or arXiv link. The publication check looks these up in Crossref and arXiv, so the
    page itself is not fetched."""
    return bool(url) and host_of(url) in _PUBLICATION_HOSTS


def github_target(url: str | None) -> tuple[str, str | None] | None:
    """("owner", None) for a profile link, ("owner", "repo") for a repository link, else None."""
    if not url or not is_github(url):
        return None
    parts = [p for p in urlsplit(full_url(url)).path.split("/") if p]
    if not parts or parts[0].lower() in _RESERVED_OWNERS:
        return None
    owner = parts[0]
    if len(parts) == 1:
        return owner, None
    return owner, re.sub(r"\.git$", "", parts[1])


def github_username(claims: list[Claim]) -> str | None:
    """The candidate's own GitHub username, from their profile link. A link typed into the
    application form wins over one found in the CV. A repository link is not a profile link."""
    found: list[tuple[int, str]] = []
    for claim in claims:
        if claim.kind != "link":
            continue
        target = github_target(claim.meta.get("url"))
        if target and target[1] is None:
            found.append((0 if claim.source == "form" else 1, target[0]))
    return min(found)[1] if found else None


_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "of", "and", "in", "on", "for", "to", "with", "at", "by", "from"}


def tokens(text: str) -> set[str]:
    """Lower-case words without punctuation or filler, for fuzzy matching."""
    return {t for t in _WORD.findall(text.lower()) if t not in _STOP}


def overlap(needle: str, haystack: str) -> float:
    """The share of the needle's words that appear in the haystack, 0 to 1."""
    wanted = tokens(needle)
    return len(wanted & tokens(haystack)) / len(wanted) if wanted else 0.0
