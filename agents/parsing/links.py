"""Deterministic link and identifier extraction. No model involved.

A CV names its evidence in three ways: a written URL, a real PDF hyperlink, or a bare
identifier such as a DOI, an arXiv id or an ORCID. All three are turned into a normalised
URL here, so later stages only ever deal with one shape. Classification uses the host first
and the short label before the link ("Portfolio:") second.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit

from .schema import Link, ParseFlag
from .text import Annotation, clean_text

# kind -> host or host/path-prefix patterns. Extend here.
LINK_KINDS: dict[str, list[str]] = {
    "code_repository": [
        "github.com",
        "gitlab.com",
        "bitbucket.org",
        "codeberg.org",
        "sourceforge.net",
        # Models, datasets, notebooks and live code are code evidence too.
        "huggingface.co",
        "kaggle.com",
        "replit.com",
        "codepen.io",
        "codesandbox.io",
        "stackblitz.com",
        "observablehq.com",
        "colab.research.google.com",
        "pub.dev",
    ],
    "portfolio": [
        "behance.net",
        "dribbble.com",
        "artstation.com",
        "medium.com",
        "dev.to",
        "hashnode.dev",
        "substack.com",
        "notion.site",
        "carrd.co",
    ],
    "publication": [
        "scholar.google.com",
        "orcid.org",
        "researchgate.net",
        "arxiv.org",
        "doi.org",
        "ieeexplore.ieee.org",
        "dl.acm.org",
        "link.springer.com",
        "sciencedirect.com",
        "pubmed.ncbi.nlm.nih.gov",
        "semanticscholar.org",
        "ssrn.com",
        "openreview.net",
        "jstor.org",
        "nature.com",
        "mdpi.com",
        "frontiersin.org",
        "biorxiv.org",
        "medrxiv.org",
        "dblp.org",
        "aclanthology.org",
        "paperswithcode.com",
        "papers.nips.cc",
        "proceedings.mlr.press",
        "openaccess.thecvf.com",
        "hal.science",
        "zenodo.org",
    ],
    "certificate": [
        "credly.com",
        "coursera.org/verify",
        "coursera.org/account/accomplishments",
        "udemy.com/certificate",
        "linkedin.com/learning/certificates",
        "credential.net",
        "accredible.com",
        "certificates.dev",
        "deeplearning.ai",
        "learn.deeplearning.ai/accomplishments",
        "coursera.org/share",
        "edx.org/certificates",
        "courses.edx.org/certificates",
        "freecodecamp.org/certification",
        "hackerrank.com/certificates",
        "datacamp.com/statement-of-accomplishment",
        "datacamp.com/completed",
        "learn.microsoft.com/api/credentials",
        "cloudskillsboost.google/public_profiles",
        "badgr.com",
        "youracclaim.com",
        "verify.skilljar.com",
        "certmetrics.com",
    ],
    "linkedin": ["linkedin.com/in", "linkedin.com/pub"],
}

# Checked in this order so that linkedin.com/learning/certificates wins over linkedin.com/in.
_KIND_ORDER = ["certificate", "code_repository", "portfolio", "publication", "linkedin"]

# Personal sites hosted as a subdomain: the subdomain belongs to the person, not the platform.
PERSONAL_PLATFORMS = [
    "github.io",
    "gitlab.io",
    "netlify.app",
    "vercel.app",
    "web.app",
    "firebaseapp.com",
    "pages.dev",
    "herokuapp.com",
    "glitch.me",
    "surge.sh",
    "neocities.org",
    "wixsite.com",
    "weebly.com",
    "wordpress.com",
    "blogspot.com",
    "tumblr.com",
]

# Hosts that look like links but are names of technologies, products or documentation sites.
TECH_HOSTS = {
    "node.js",
    "react.js",
    "reactjs.org",
    "vue.js",
    "vuejs.org",
    "angular.js",
    "angular.io",
    "next.js",
    "nuxt.js",
    "nuxt.com",
    "svelte.dev",
    "socket.io",
    "express.js",
    "expressjs.com",
    "ember.js",
    "backbone.js",
    "d3.js",
    "three.js",
    "chart.js",
    "asp.net",
    "dot.net",
    "npmjs.com",
    "pypi.org",
}

# Placeholder hosts that must never become evidence.
RESERVED_HOSTS = {
    "example.com",
    "example.net",
    "example.org",
    "test.com",
    "invalid",
    "localhost",
}

# TLDs a bare personal domain may use. Deliberately small: ".js" is not a TLD at all,
# while ".io" and ".net" are common in technology names and are handled by TECH_HOSTS.
BARE_TLDS = {
    "com",
    "net",
    "org",
    "dev",
    "me",
    "app",
    "ai",
    "io",
    "tech",
    "site",
    "xyz",
    "design",
    "art",
    "studio",
    "works",
    "blog",
    "page",
    "link",
    "online",
    "info",
    "co",
    "pk",
    "uk",
    "us",
    "ca",
    "de",
    "fr",
    "in",
    "edu",
}

_URL_RE = re.compile(
    r"""(?<![\w@.])                      # not part of an email or a longer word
        (?:https?://)?                   # optional scheme
        (?:www\.)?
        (?:[^\W_](?:[^\W_]|-){0,62}\.)+  # host labels, unicode letters and digits allowed
        [^\W\d_]{2,24}                   # top-level domain
        (?::\d{1,5})?
        (?:/[^\s<>"')\]]*)?              # path
    """,
    re.IGNORECASE | re.UNICODE | re.VERBOSE,
)
_TRAILING = ".,;:!?)]}>'\""
# A URL written with its scheme whose host _URL_RE cannot match (localhost, a bare or decimal IP,
# userinfo). These are attacks on the verifier, so they are kept to be blocked and flagged.
_EXPLICIT_URL = re.compile(r"""(?<![\w@.])(?:https?|ftp|file)://[^\s<>"')\]]+""", re.IGNORECASE)
_TRACKING_PARAM = re.compile(
    r"(?i)^(utm_|gclid$|dclid$|fbclid$|msclkid$|mc_cid$|mc_eid$|igshid$|si$|"
    r"ref_src$|ref_url$|trk$|source$|campaign$|medium$)"
)

_DOI_RE = re.compile(r"(?<![\w/])10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)
_ARXIV_RE = re.compile(
    r"(?i)\barxiv\s*[:/]?\s*"
    r"((?:\d{4}\.\d{4,5})(?:v\d+)?|[a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)"
)
_ORCID_RE = re.compile(r"(?<![\w-])(\d{4}-\d{4}-\d{4}-\d{3}[\dX])(?![\w-])")
_CREDENTIAL_RE = re.compile(
    r"(?i)\b(?:credential(?:\s+id)?|certificate\s+id|cert(?:ification)?\s+id|"
    r"license\s+(?:no\.?|number))\s*[:#]?\s*([A-Z0-9][A-Z0-9\-]{4,})\b"
)

_LABEL_KINDS: list[tuple[str, tuple[str, ...]]] = [
    ("certificate", ("certificat", "credential", "badge", "cert ")),
    (
        "code_repository",
        (
            "github",
            "gitlab",
            "bitbucket",
            "repository",
            "repo",
            "source code",
            "kaggle",
            "hugging face",
            "huggingface",
            "notebook",
            "colab",
        ),
    ),
    ("publication", ("publication", "paper", "research", "doi", "arxiv", "scholar", "journal")),
    ("linkedin", ("linkedin",)),
    (
        "portfolio",
        (
            "portfolio",
            "website",
            "web site",
            "homepage",
            "home page",
            "personal site",
            "blog",
            "demo",
        ),
    ),
]
_PORTFOLIO_PATH = {"portfolio", "work", "projects"}


@dataclass(frozen=True)
class Identifier:
    """A bare identifier found in the text, with the URL it stands for when it has one."""

    kind: str  # doi | arxiv | orcid
    value: str
    url: str
    label: str


@dataclass(frozen=True)
class CredentialId:
    value: str
    context: str


def _known_hosts() -> set[str]:
    return {pattern.split("/")[0] for patterns in LINK_KINDS.values() for pattern in patterns}


def _tld(host: str) -> str:
    return host.rsplit(".", 1)[-1]


def _is_reserved(host: str) -> bool:
    host = host.lower().removeprefix("www.")
    return any(host == reserved or host.endswith("." + reserved) for reserved in RESERVED_HOSTS)


def _is_tech_host(host: str) -> bool:
    host = host.lower().removeprefix("www.")
    return host in TECH_HOSTS


def _is_known_host(host: str) -> bool:
    host = host.lower().removeprefix("www.")
    return any(host == known or host.endswith("." + known) for known in _known_hosts())


def _is_personal_platform(host: str) -> bool:
    host = host.lower().removeprefix("www.")
    return any(host.endswith("." + platform) or host == platform for platform in PERSONAL_PLATFORMS)


def _accept_bare(raw: str, label: str | None) -> bool:
    """A scheme-less match is a link only when it cannot be a technology name or a filename."""
    candidate = raw.rstrip(_TRAILING)
    host, _, path = candidate.partition("/")
    host = host.lower().removeprefix("www.")
    if _is_reserved(host) or _is_tech_host(host):
        return False
    if _is_known_host(host) and not path.strip("/"):
        # A platform written bare ("GitHub.com", "DeepLearning.AI on Coursera") is the name of a
        # company or a product, not a page of the candidate's: it proves nothing.
        return False
    if _is_known_host(host) or _is_personal_platform(host):
        return True
    if label and _label_kind(label) == "portfolio":
        return True
    if path.strip("/"):
        return True
    return _tld(host) in BARE_TLDS


def _label_kind(label: str | None) -> str | None:
    if not label:
        return None
    lowered = label.lower()
    for kind, words in _LABEL_KINDS:
        if any(word in lowered for word in words):
            return kind
    return None


def _label_before(text: str, start: int) -> str | None:
    """The short label on the same line before a link, or on the line above it."""
    line_start = text.rfind("\n", 0, start) + 1
    prefix = re.split(r"[|;\u2022·]", text[line_start:start])[-1].strip(" \t-–—:,")
    if not prefix and line_start > 1:
        previous_start = text.rfind("\n", 0, line_start - 1) + 1
        prefix = text[previous_start : line_start - 1].strip(" \t-–—:,")
    if not prefix or len(prefix.split()) > 4:
        return None
    return prefix


def _meaningful_query(query: str) -> list[tuple[str, str]]:
    return [
        (key, value)
        for key, value in parse_qsl(query, keep_blank_values=True)
        if not _TRACKING_PARAM.match(key)
    ]


def normalise_url(raw: str | None) -> str | None:
    """One shape for every link: http(s), lower-case host, no tracking parameters."""
    if not raw:
        return None
    url = raw.strip().strip("<>").rstrip(_TRAILING)
    if not url:
        return None
    if re.match(r"(?i)^(mailto|tel|sms|javascript|data|file|ftp):", url):
        return None
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https"):
        return None
    if parts.username or parts.password:
        return None
    host = (parts.hostname or "").strip(".")
    if not host or "." not in host or " " in host:
        return None
    if host.replace(".", "").isdigit():
        return None
    try:
        host = host.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return None
    netloc = host + (f":{port}" if port and port not in (80, 443) else "")
    path = parts.path.rstrip("/") if parts.path not in ("", "/") else ""
    if " " in path:
        return None
    result = f"{parts.scheme.lower()}://{netloc}{path}"
    query = urlencode(_meaningful_query(parts.query))
    if query:
        result += f"?{query}"
    if parts.fragment:
        result += f"#{parts.fragment}"
    return result


def classify(url: str, label: str | None = None) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    path = parts.path.lower()
    target = host + path
    for kind in _KIND_ORDER:
        for pattern in LINK_KINDS[kind]:
            if "/" in pattern:
                if target == pattern or target.startswith(pattern + "/"):
                    return kind
            elif host == pattern or host.endswith("." + pattern):
                return kind
    labelled = _label_kind(label)
    if labelled:
        return labelled
    if _is_personal_platform(host):
        return "portfolio"
    first = path.strip("/").split("/")[0]
    if first in _PORTFOLIO_PATH:
        return "portfolio"
    if not path and _tld(host) in BARE_TLDS and not _is_tech_host(host):
        return "portfolio"
    return "other"


# Account names on the platforms that identify a person, read from the path of a link.
_IDENTITY_PATHS: dict[str, tuple[str, int]] = {
    # host: (platform name, index of the path part that is the account)
    "github.com": ("github", 0),
    "gitlab.com": ("gitlab", 0),
    "huggingface.co": ("huggingface", 0),
    "kaggle.com": ("kaggle", 0),
    "linkedin.com": ("linkedin", 1),  # /in/<slug>
    "orcid.org": ("orcid", 0),
    "behance.net": ("behance", 0),
    "dribbble.com": ("dribbble", 0),
    "medium.com": ("medium", 0),
}
# First path parts that are pages of the platform, not accounts.
_PLATFORM_PAGES = {
    "orgs",
    "organizations",
    "sponsors",
    "features",
    "topics",
    "collections",
    "marketplace",
    "settings",
    "login",
    "signup",
    "explore",
    "trending",
    "about",
    "pricing",
    "enterprise",
    "datasets",
    "models",
    "spaces",
    "docs",
    "blog",
    "competitions",
    "code",
    "learn",
    "jobs",
    "company",
    "school",
    "groups",
    "feed",
    "search",
    "pulse",
    "posts",
    "events",
    "tag",
}


def identities(links: list[Link]) -> dict[str, str]:
    """The candidate's account name on each platform their links point to.

    A profile link ("github.com/hamza") is the strongest sign; failing that, an account that
    every repository link shares. A link typed into the application form wins over one in the
    CV. When the links name two different accounts on one platform, the platform is left out:
    guessing which one is the candidate's would let the wrong person's work be credited.
    """
    found: dict[str, list[tuple[int, int, str]]] = {}
    for link in links:
        if not link.url or link.status != "ok":
            continue
        parts = urlsplit(link.url)
        host = (parts.hostname or "").lower().removeprefix("www.")
        path = [part for part in parts.path.split("/") if part]
        if host.endswith(".github.io") and host.count(".") == 2:
            found.setdefault("github", []).append(
                (0 if link.source == "form" else 1, 1, host.split(".")[0])
            )
            continue
        platform = _IDENTITY_PATHS.get(host)
        if platform is None:
            continue
        name, index = platform
        if name == "linkedin" and (len(path) < 2 or path[0] not in {"in", "pub"}):
            continue
        if name == "medium" and not (path and path[0].startswith("@")):
            continue
        if len(path) <= index or path[0].lower() in _PLATFORM_PAGES:
            continue
        account = path[index].lstrip("@")
        if not re.fullmatch(r"[A-Za-z0-9][\w.\-]{0,99}", account):
            continue
        is_profile = len(path) == index + 1
        found.setdefault(name, []).append(
            (0 if link.source == "form" else 1, 0 if is_profile else 2, account)
        )
    result: dict[str, str] = {}
    for name, candidates in found.items():
        best_rank = min((source, strength) for source, strength, _ in candidates)
        accounts = {
            account.lower()
            for source, strength, account in candidates
            if (source, strength) == best_rank
        }
        if len(accounts) == 1:
            result[name] = next(
                account
                for source, strength, account in candidates
                if (source, strength) == best_rank
            )
    return result


def dedupe_key(url: str) -> str:
    parts = urlsplit(url if "://" in url else "https://" + url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    key = host + parts.path.rstrip("/")
    query = urlencode(_meaningful_query(parts.query))
    if query:
        key += "?" + query
    if parts.fragment:
        key += "#" + parts.fragment
    return key


def _trim_doi(value: str) -> str:
    value = value.rstrip(_TRAILING)
    while value.endswith(")") and value.count("(") < value.count(")"):
        value = value[:-1].rstrip(_TRAILING)
    return value


def find_identifiers(text: str) -> list[Identifier]:
    """Bare DOI, arXiv and ORCID identifiers, each with the URL it stands for."""
    found: list[Identifier] = []
    seen: set[str] = set()
    for match in _DOI_RE.finditer(text):
        value = _trim_doi(match.group(0))
        url = normalise_url(f"https://doi.org/{value}")
        if url and dedupe_key(url) not in seen:
            seen.add(dedupe_key(url))
            found.append(Identifier("doi", value, url, "DOI"))
    for match in _ARXIV_RE.finditer(text):
        value = match.group(1)
        url = normalise_url(f"https://arxiv.org/abs/{value}")
        if url and dedupe_key(url) not in seen:
            seen.add(dedupe_key(url))
            found.append(Identifier("arxiv", value, url, "arXiv"))
    for match in _ORCID_RE.finditer(text):
        value = match.group(1)
        url = normalise_url(f"https://orcid.org/{value}")
        if url and dedupe_key(url) not in seen:
            seen.add(dedupe_key(url))
            found.append(Identifier("orcid", value, url, "ORCID"))
    return found


def find_credential_ids(text: str) -> list[CredentialId]:
    """Credential and licence identifiers written next to a certificate, for the profile."""
    found: list[CredentialId] = []
    seen: set[str] = set()
    for match in _CREDENTIAL_RE.finditer(text):
        value = match.group(1).strip()
        if value.lower() in seen:
            continue
        seen.add(value.lower())
        line_start = text.rfind("\n", 0, match.start()) + 1
        line_end = text.find("\n", match.end())
        context = clean_text(text[line_start : len(text) if line_end < 0 else line_end])
        found.append(CredentialId(value, context))
    return found


@dataclass(frozen=True)
class _Candidate:
    raw: str
    label: str | None = None
    anchor: str | None = None
    page: int | None = None


def find_links(
    text: str,
    annotation_uris: list[str] | None = None,
    annotations: list[Annotation] | None = None,
) -> list[Link]:
    """Every link in the CV: PDF hyperlinks first, then written URLs, then bare identifiers."""
    candidates: list[_Candidate] = []
    for annotation in annotations or []:
        candidates.append(
            _Candidate(
                annotation.uri,
                label=None,
                anchor=annotation.anchor or None,
                page=annotation.page,
            )
        )
    for uri in annotation_uris or []:
        candidates.append(_Candidate(uri))

    for match in _URL_RE.finditer(text):
        raw = match.group(0)
        if text[match.end() : match.end() + 1] == "@":  # local part of an email
            continue
        explicit = bool(re.match(r"https?://", raw, re.IGNORECASE))
        host = raw.split("://", 1)[-1].split("/", 1)[0].lower().removeprefix("www.")
        if _is_reserved(host):
            continue
        label = _label_before(text, match.start())
        if not explicit and not _accept_bare(raw, label):
            continue
        candidates.append(_Candidate(raw, label=label if _label_kind(label) else None))

    for match in _EXPLICIT_URL.finditer(text):
        if normalise_url(match.group(0)) is None:
            label = _label_before(text, match.start())
            candidates.append(_Candidate(match.group(0), label=label or None))

    for identifier in find_identifiers(text):
        candidates.append(_Candidate(identifier.url, label=identifier.label))

    links: list[Link] = []
    index: dict[str, int] = {}
    for candidate in candidates:
        if candidate.raw.lower().startswith("mailto:"):
            continue
        url = normalise_url(candidate.raw)
        if url is None:
            # Kept only when the scanner will block it, so the recruiter sees the attempt.
            url = _unsafe_url(candidate.raw)
            if url is None:
                continue
        elif _is_reserved((urlsplit(url).hostname or "").lower()):
            continue
        kind = classify(url, candidate.label or candidate.anchor)
        key = dedupe_key(url)
        if key in index:
            existing = links[index[key]]
            update: dict = {}
            if existing.label is None and candidate.label:
                update["label"] = candidate.label
            if existing.anchor is None and candidate.anchor:
                update["anchor"] = candidate.anchor
            if existing.page is None and candidate.page is not None:
                update["page"] = candidate.page
            if existing.kind == "other" and kind != "other":
                update["kind"] = kind
            if update:
                links[index[key]] = existing.model_copy(update=update)
            continue
        index[key] = len(links)
        links.append(
            Link(
                url=url,
                kind=kind,
                label=candidate.label,
                anchor=candidate.anchor,
                page=candidate.page,
            )
        )
    return links


def link_is_blocked(url: str | None) -> bool:
    """Whether scan_links will block this URL; for code that runs before the scan."""
    if not url:
        return False
    probe = [Link(url=url, kind="other")]
    scan_links(probe)
    return probe[0].status == "blocked"


def _unsafe_url(raw: str) -> str | None:
    """The URL as written when it is one the link scanner blocks (a private or local host, a
    scheme other than http(s), userinfo); None for anything else normalise_url refused."""
    url = raw.strip().strip("<>")
    # Strip trailing punctuation, but keep a ")" that closes a "(" inside the URL.
    while (
        url and url[-1] in _TRAILING and not (url[-1] == ")" and url.count("(") >= url.count(")"))
    ):
        url = url[:-1]
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", url):
        return None
    if re.match(r"(?i)^(?:tel|sms|mailto|callto):", url):
        return None  # a phone or email hyperlink, read by contacts.py
    probe = [Link(url=url, kind="other")]
    scan_links(probe)
    return url if probe[0].status == "blocked" else None


def merge_links(form_links: list[Link], parsed_links: list[Link]) -> list[Link]:
    """Form links first, then CV links not already present (same normalisation as find_links)."""
    merged: list[Link] = []
    index: dict[str, int] = {}
    for link in [*form_links, *parsed_links]:
        url = normalise_url(link.url) if link.url else None
        if url is None:
            continue
        key = dedupe_key(url)
        if key in index:
            existing = merged[index[key]]
            update: dict = {}
            if existing.label is None and link.label:
                update["label"] = link.label
            if existing.anchor is None and link.anchor:
                update["anchor"] = link.anchor
            if existing.page is None and link.page is not None:
                update["page"] = link.page
            if update:
                merged[index[key]] = existing.model_copy(update=update)
            continue
        index[key] = len(merged)
        merged.append(link.model_copy(update={"url": url}))
    return merged


# ---------------------------------------------------------------------------
# Link scanning (Part 2): blocked vs. passed-with-flag
# ---------------------------------------------------------------------------

URL_SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "ow.ly",
    "is.gd",
    "buff.ly",
    "rebrand.ly",
    "cutt.ly",
    "short.link",
    "rb.gy",
    "shorturl.at",
}


def _host_is_blocked(host: str) -> tuple[bool, str]:
    host = (host or "").lower().rstrip(".")
    if not host:
        return True, "no_host"
    if host == "localhost" or host.endswith(
        (".localhost", ".local", ".internal", ".lan", ".home", ".corp")
    ):
        return True, "local_hostname"
    try:
        import ipaddress

        ip = ipaddress.ip_address(host.strip("[]"))
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return True, "private_ip"
    except ValueError:
        pass
    try:
        import ipaddress
        import socket

        raw = socket.inet_aton(host)
        ip = ipaddress.ip_address(raw)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return True, "disguised_private_ip"
    except (OSError, ValueError):
        pass
    return False, ""


def _host_from_anchor(anchor: str | None) -> str | None:
    if not anchor:
        return None
    match = re.search(
        r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)", anchor, re.IGNORECASE
    )
    if not match:
        return None
    return match.group(1).lower()


def scan_links(links: list[Link]) -> list[ParseFlag]:
    from urllib.parse import urlsplit

    flags: list[ParseFlag] = []
    for link in links:
        url = link.url
        if not url:
            continue
        try:
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", url):
                parts = urlsplit(url)
            else:
                parts = urlsplit("https://" + url)
        except ValueError:
            parts = None
        blocked = False
        reason = ""
        scheme = (parts.scheme if parts else "").lower()
        if scheme not in ("http", "https"):
            blocked = True
            reason = f"bad_scheme:{scheme or 'none'}"
        if parts is not None and (parts.username or parts.password):
            blocked = True
            reason = reason or "userinfo_in_url"
        host = (parts.hostname if parts else None) or ""
        host_blocked, host_reason = _host_is_blocked(host)
        if host_blocked:
            blocked = True
            reason = reason or host_reason

        if blocked:
            link.status = "blocked"
            flags.append(
                ParseFlag(
                    type="malicious_link",
                    severity="HIGH",
                    snippet=(url or "")[:300],
                    page=link.page,
                    bbox=None,
                    method=reason or "blocked",
                    action_taken="blocked",
                )
            )
            continue

        bare_host = host.lower().removeprefix("www.")
        if "xn--" in host.lower():
            flags.append(
                ParseFlag(
                    type="suspicious_link",
                    severity="LOW",
                    snippet=(url or "")[:300],
                    page=link.page,
                    bbox=None,
                    method="punycode",
                    action_taken="passed",
                )
            )
        if bare_host in URL_SHORTENERS:
            flags.append(
                ParseFlag(
                    type="suspicious_link",
                    severity="MEDIUM",
                    snippet=(url or "")[:300],
                    page=link.page,
                    bbox=None,
                    method="shortener",
                    action_taken="passed",
                )
            )
        anchor_host = _host_from_anchor(link.anchor)
        if (
            anchor_host
            and anchor_host != bare_host
            and anchor_host not in bare_host
            and bare_host not in anchor_host
        ):
            sev = "HIGH" if "." in anchor_host else "MEDIUM"
            flags.append(
                ParseFlag(
                    type="suspicious_link",
                    severity=sev,
                    snippet=f"{link.anchor} -> {url}"[:300],
                    page=link.page,
                    bbox=None,
                    method="anchor_mismatch",
                    action_taken="passed",
                )
            )

    return flags
