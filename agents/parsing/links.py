"""Deterministic link extraction and classification. No model involved."""

import re
from urllib.parse import urlsplit

from .schema import Link

# kind -> host or host/path-prefix patterns. Extend here.
LINK_KINDS: dict[str, list[str]] = {
    "code_repository": ["github.com", "gitlab.com", "bitbucket.org"],
    "portfolio": ["behance.net", "dribbble.com"],
    "publication": [
        "scholar.google.com",
        "orcid.org",
        "researchgate.net",
        "arxiv.org",
        "doi.org",
        "ieeexplore.ieee.org",
        "dl.acm.org",
    ],
    "certificate": [
        "credly.com",
        "coursera.org/verify",
        "coursera.org/account/accomplishments",
        "udemy.com/certificate",
        "linkedin.com/learning/certificates",
        "credential.net",
        "accredible.com",
    ],
    "linkedin": ["linkedin.com/in"],
}

# Checked in this order so that linkedin.com/learning/certificates wins over linkedin.com/in.
_KIND_ORDER = ["certificate", "code_repository", "portfolio", "publication", "linkedin"]

_URL_RE = re.compile(
    r"""(?<![\w@.])                      # not part of an email or a longer word
        (?:https?://)?                   # optional scheme
        (?:www\.)?
        (?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}   # host
        (?::\d+)?
        (?:/[^\s<>"')\]]*)?              # path
    """,
    re.IGNORECASE | re.VERBOSE,
)
_TECH_NAME_RE = re.compile(r"\.(?:js|ts|io|net|py)(?![a-z0-9])", re.IGNORECASE)
_TRAILING = ".,;:!?)]}>'\""


def _known_hosts() -> set[str]:
    return {pattern.split("/")[0] for patterns in LINK_KINDS.values() for pattern in patterns}


def _accept_bare(raw: str) -> bool:
    """A scheme-less match is a link only on a known host or with a path (myname.dev/portfolio)."""
    candidate = raw.rstrip(_TRAILING)
    host, _, path = candidate.partition("/")
    host = host.lower().removeprefix("www.")
    if any(host == known or host.endswith("." + known) for known in _known_hosts()):
        return True
    first_segment = path.strip("/").split("/")[0]
    if first_segment and _TECH_NAME_RE.search(first_segment):
        return False  # "React.js/Node.js" is a list of technologies, not a site
    return bool(first_segment)


def normalise_url(raw: str) -> str | None:
    url = raw.strip().rstrip(_TRAILING)
    if not url:
        return None
    if not re.match(r"https?://", url, re.IGNORECASE):
        url = "https://" + url
    parts = urlsplit(url)
    if not parts.hostname or "." not in parts.hostname:
        return None
    netloc = parts.hostname.lower() + (f":{parts.port}" if parts.port else "")
    path = parts.path.rstrip("/") if parts.path != "/" else ""
    result = f"{parts.scheme.lower()}://{netloc}{path}"
    if parts.query:
        result += f"?{parts.query}"
    if parts.fragment:
        result += f"#{parts.fragment}"
    return result


def classify(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    path = parts.path.lower()
    target = host + path
    for kind in _KIND_ORDER:
        for pattern in LINK_KINDS[kind]:
            if "/" in pattern:
                if target == pattern or target.startswith(pattern + "/"):
                    return kind
            elif host == pattern or host.endswith("." + pattern):
                return kind
    return "other"


def dedupe_key(url: str) -> str:
    return url.removeprefix("https://").removeprefix("http://").removeprefix("www.")


def find_links(text: str, annotation_uris: list[str] | None = None) -> list[Link]:
    candidates: list[str] = list(annotation_uris or [])
    for match in _URL_RE.finditer(text):
        raw = match.group(0)
        if (
            text[match.end() : match.end() + 1] == "@"
        ):  # local part of an email, e.g. jane.me@example.com
            continue
        if not re.match(r"https?://", raw, re.IGNORECASE) and not _accept_bare(raw):
            continue
        candidates.append(raw)

    links: list[Link] = []
    seen: set[str] = set()
    for raw in candidates:
        if raw.lower().startswith("mailto:"):
            continue
        url = normalise_url(raw)
        if url is None or dedupe_key(url) in seen:
            continue
        seen.add(dedupe_key(url))
        links.append(Link(url=url, kind=classify(url)))
    return links


def merge_links(form_links: list[Link], parsed_links: list[Link]) -> list[Link]:
    """Form links first, then CV links not already present (same normalisation as find_links)."""
    merged: list[Link] = []
    seen: set[str] = set()
    for link in [*form_links, *parsed_links]:
        url = normalise_url(link.url) if link.url else None
        if url is None or dedupe_key(url) in seen:
            continue
        seen.add(dedupe_key(url))
        merged.append(link.model_copy(update={"url": url}))
    return merged
