"""Deterministic link extraction and classification. No model involved."""
import re
from urllib.parse import urlsplit

from .schema import Link

# kind -> host or host/path-prefix patterns. Extend here.
LINK_KINDS: dict[str, list[str]] = {
    "code_repository": ["github.com", "gitlab.com", "bitbucket.org"],
    "portfolio": ["behance.net", "dribbble.com"],
    "publication": [
        "scholar.google.com", "orcid.org", "researchgate.net", "arxiv.org",
        "doi.org", "ieeexplore.ieee.org", "dl.acm.org",
    ],
    "certificate": [
        "credly.com", "coursera.org/verify", "coursera.org/account/accomplishments",
        "udemy.com/certificate", "linkedin.com/learning/certificates",
        "credential.net", "accredible.com",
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
_TRAILING = ".,;:!?)]}>'\""
# Bare "domains" that are really file names or abbreviations are filtered by requiring a known-looking TLD
# only when no scheme or path is given.
_BARE_TLDS = {
    "com", "org", "net", "io", "edu", "pk", "dev", "ai", "co", "me", "app", "info", "xyz", "uk", "us", "ly", "gov",
}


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


def _dedupe_key(url: str) -> str:
    return url.removeprefix("https://").removeprefix("http://").removeprefix("www.")


def find_links(text: str, annotation_uris: list[str] | None = None) -> list[Link]:
    candidates: list[str] = list(annotation_uris or [])
    for match in _URL_RE.finditer(text):
        raw = match.group(0)
        if text[match.end():match.end() + 1] == "@":  # local part of an email, e.g. jane.me@example.com
            continue
        if not re.match(r"https?://", raw, re.IGNORECASE):
            host = raw.split("/")[0].lower()
            has_path = "/" in raw.rstrip(_TRAILING)
            if not has_path and host.rsplit(".", 1)[-1] not in _BARE_TLDS:
                continue
        candidates.append(raw)

    links: list[Link] = []
    seen: set[str] = set()
    for raw in candidates:
        if raw.lower().startswith("mailto:"):
            continue
        url = normalise_url(raw)
        if url is None or _dedupe_key(url) in seen:
            continue
        seen.add(_dedupe_key(url))
        links.append(Link(url=url, kind=classify(url)))
    return links
