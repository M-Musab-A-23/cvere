"""Turn a parsed profile into claims: short factual statements with stable ids. No model."""

import re
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

from agents.parsing.links import dedupe_key
from agents.parsing.normalise import canonical_skill

SECTIONS = ("education", "experience", "projects", "skills", "credentials")

MAX_DESCRIPTION_CHARS = 400
_LINK_KIND_LABELS = {
    "code_repository": "code repository",
    "portfolio": "portfolio",
    "publication": "publication",
    "certificate": "certificate",
    "linkedin": "LinkedIn profile",
    "other": "web",
}


@dataclass
class Claim:
    id: str
    kind: str  # education | experience | project | skill | certification | publication | link
    section: str
    text: str
    source: str = "cv"  # "cv", or "form" for links the candidate typed into the application
    refs: list[str] = field(default_factory=list)  # ids of related link claims
    meta: dict = field(default_factory=dict)  # structured fields for corroboration

    def to_dict(self) -> dict:
        return asdict(self)


def _clean(value) -> str:
    return re.sub(r"\s+", " ", value).strip() if isinstance(value, str) else ""


DESCRIPTION_MARKER = " Described work: "


def shorten(value, limit: int = MAX_DESCRIPTION_CHARS) -> str:
    text = _clean(value)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", "-", value.lower()).strip("-") or "x"


def _machine_dates(item: dict) -> dict:
    """Dates for computing with: the parser's ISO form when it has one ("Sept'14" becomes
    "2014-09"), "present" for an ongoing entry, else the date as written. The claim text keeps
    the candidate's own wording; only these meta values are read by date checks and features."""
    start = item.get("start_iso") or _clean(item.get("start"))
    if item.get("is_current"):
        end = "present"
    else:
        end = item.get("end_iso") or _clean(item.get("end"))
    return {"start": start, "end": end}


def span_matches(clean_text: str, span, *anchors: str | None) -> bool:
    """True when `span` is a valid [start, end) into `clean_text` and the passage there opens
    with the entry's source text or contains one of its identifying values. A span that fails
    is never shown: a highlight on the wrong passage would cite evidence the claim is not about.
    """
    if not (
        isinstance(span, list | tuple)
        and len(span) == 2
        and all(isinstance(n, int) for n in span)
        and 0 <= span[0] < span[1] <= len(clean_text)
    ):
        return False
    passage = " ".join(clean_text[span[0] : span[1]].split()).lower()
    for anchor in anchors:
        words = " ".join((anchor or "").split()).lower()
        if words and (passage.startswith(words[:60]) or words in passage):
            return True
    return False


def _provenance(item: dict, clean_text: str | None = None, *keys: str) -> dict:
    """Where in the CV the entry came from, so a claim can be cited and highlighted. With the
    parse's clean text at hand the span is checked against it and dropped when it does not
    point at this entry."""
    span = item.get("span")
    if span is not None and clean_text is not None:
        anchors = [item.get("source_text"), *(item.get(key) for key in keys)]
        if not span_matches(clean_text, span, *anchors):
            span = None
    meta = {
        "source_text": _clean(item.get("source_text")),
        "page": item.get("page"),
        "span": span,
        "origin": item.get("origin"),
    }
    return {key: value for key, value in meta.items() if value not in (None, "", [])}


def _period(start: str, end: str) -> str:
    if start and end:
        return f" from {start} to {end}"
    if start:
        return f" from {start}"
    if end:
        return f" until {end}"
    return ""


def _education(index: int, item: dict, clean_text: str | None = None) -> Claim:
    institution, degree, field_ = (_clean(item.get(k)) for k in ("institution", "degree", "field"))
    start, end, grade = (
        _clean(item.get("start")),
        _clean(item.get("end")),
        _clean(item.get("grade")),
    )
    what = " in ".join(part for part in (degree, field_) if part) or "a programme of study"
    text = f"Studied {what}" + (f" at {institution}" if institution else "")
    text += _period(start, end) + (f", grade {grade}" if grade else "") + "."
    return Claim(
        id=f"edu-{index}",
        kind="education",
        section="education",
        text=text,
        meta={
            **_machine_dates(item),
            "institution": institution,
            "institution_canonical": item.get("institution_canonical"),
            **_provenance(item, clean_text, "degree", "institution"),
        },
    )


def _experience(index: int, item: dict, clean_text: str | None = None) -> Claim:
    title, org = _clean(item.get("title")), _clean(item.get("organization"))
    start, end = _clean(item.get("start")), _clean(item.get("end"))
    description = shorten(item.get("description"))
    text = f"Worked as {title or 'an employee'}" + (f" at {org}" if org else "")
    text += _period(start, end) + "."
    if description:
        text += DESCRIPTION_MARKER + description
    return Claim(
        id=f"exp-{index}",
        kind="experience",
        section="experience",
        text=text,
        meta={
            **_machine_dates(item),
            "title": title,
            "description": _clean(item.get("description")),
            **_provenance(item, clean_text, "title", "organization"),
        },
    )


def _project(index: int, item: dict, clean_text: str | None = None) -> Claim:
    name = _clean(item.get("name")) or "unnamed"
    tech = [_clean(t) for t in item.get("technologies") or [] if _clean(t)]
    description = shorten(item.get("description"))
    text = f"Built a project called {name}"
    text += f" using {', '.join(tech)}." if tech else "."
    if description:
        text += DESCRIPTION_MARKER + description
    return Claim(
        id=f"proj-{index}",
        kind="project",
        section="projects",
        text=text,
        meta={
            "name": name,
            "link": item.get("link"),
            "description": _clean(item.get("description")),
            "technologies": tech,
            **_provenance(item, clean_text, "name"),
        },
    )


def _publication(index: int, item: dict, clean_text: str | None = None) -> Claim:
    title, venue, year = (_clean(item.get(k)) for k in ("title", "venue", "year"))
    text = f"Published '{title or 'an untitled work'}'"
    text += (f" in {venue}" if venue else "") + (f" ({year})" if year else "") + "."
    return Claim(
        id=f"pub-{index}",
        kind="publication",
        section="credentials",
        text=text,
        meta={
            "link": item.get("link"),
            "title": title,
            "venue": venue,
            "year": year,
            **_provenance(item, clean_text, "title"),
        },
    )


def _certification(index: int, item: dict, clean_text: str | None = None) -> Claim:
    name, issuer, date = (_clean(item.get(k)) for k in ("name", "issuer", "date"))
    text = f"Holds the certification '{name or 'unnamed'}'"
    text += (f" from {issuer}" if issuer else "") + (f" ({date})" if date else "") + "."
    return Claim(
        id=f"cert-{index}",
        kind="certification",
        section="credentials",
        text=text,
        meta={
            "link": item.get("link"),
            "name": name,
            "issuer": issuer,
            "credential_id": _clean(item.get("credential_id")),
            **_provenance(item, clean_text, "name"),
        },
    )


def _link_claims(links: list[dict]) -> list[Claim]:
    claims, used = [], set()
    for link in links:
        url = link.get("url")
        # A link M3 blocked (private host, bad scheme) is shown to the recruiter as a warning
        # and never checked: M5 must not fetch it.
        if not url or link.get("status") == "blocked":
            continue
        parts = urlsplit(url if "://" in url else f"https://{url}")
        host = (parts.hostname or url).removeprefix("www.")
        labels = host.split(".")
        base = f"link-{slug(labels[-2] if len(labels) >= 2 else host)}"
        claim_id, n = base, 1
        while claim_id in used:
            n += 1
            claim_id = f"{base}-{n}"
        used.add(claim_id)
        kind = link.get("kind") or "other"
        shown = host + (parts.path.rstrip("/") if parts.path.strip("/") else "")
        claims.append(
            Claim(
                id=claim_id,
                kind="link",
                section="credentials",
                text=f"The CV lists a {_LINK_KIND_LABELS.get(kind, 'web')} link: {shown}.",
                source=link.get("source") or "cv",
                meta={"url": url, "link_kind": kind},
            )
        )
    return claims


def extract_claims(profile: dict, links: list[dict] | None = None) -> list[Claim]:
    """One claim per education, experience, project, publication, certification, link and skill.

    Career breaks are never claims: they are not achievements to score, and the reason a
    candidate gives for one must not reach the section agents."""
    links = profile.get("links") or [] if links is None else links
    clean_text = profile.get("clean_text") if isinstance(profile.get("clean_text"), str) else None
    link_claims = _link_claims(links)
    by_key = {dedupe_key(c.meta["url"]): c.id for c in link_claims}

    claims: list[Claim] = []
    for index, item in enumerate(profile.get("education") or []):
        claims.append(_education(index, item, clean_text))
    for index, item in enumerate(profile.get("experience") or []):
        claims.append(_experience(index, item, clean_text))
    for index, item in enumerate(profile.get("projects") or []):
        claims.append(_project(index, item, clean_text))

    seen = set()
    for skill in profile.get("skills") or []:
        name = _clean(skill)
        canonical = canonical_skill(name)
        skill_id = f"skill-{slug(name)}"
        if not name or skill_id in seen:
            continue
        seen.add(skill_id)
        claims.append(
            Claim(
                id=skill_id,
                kind="skill",
                section="skills",
                text=f"Lists the skill {name}.",
                meta={"skill": name, **({"canonical": canonical} if canonical else {})},
            )
        )

    for index, item in enumerate(profile.get("certifications") or []):
        claims.append(_certification(index, item, clean_text))
    for index, item in enumerate(profile.get("publications") or []):
        claims.append(_publication(index, item, clean_text))
    claims.extend(link_claims)

    for claim in claims:
        url = claim.meta.get("link")
        if url and (ref := by_key.get(dedupe_key(url))):
            claim.refs.append(ref)
    return claims
