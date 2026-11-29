"""Turn a parsed profile into claims: short factual statements with stable ids. No model."""

import re
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

from agents.parsing.links import dedupe_key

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


def _period(start: str, end: str) -> str:
    if start and end:
        return f" from {start} to {end}"
    if start:
        return f" from {start}"
    if end:
        return f" until {end}"
    return ""


def _education(index: int, item: dict) -> Claim:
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
        meta={"start": start, "end": end, "institution": institution},
    )


def _experience(index: int, item: dict) -> Claim:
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
            "start": start,
            "end": end,
            "title": title,
            "description": _clean(item.get("description")),
        },
    )


def _project(index: int, item: dict) -> Claim:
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
        },
    )


def _publication(index: int, item: dict) -> Claim:
    title, venue, year = (_clean(item.get(k)) for k in ("title", "venue", "year"))
    text = f"Published '{title or 'an untitled work'}'"
    text += (f" in {venue}" if venue else "") + (f" ({year})" if year else "") + "."
    return Claim(
        id=f"pub-{index}",
        kind="publication",
        section="credentials",
        text=text,
        meta={"link": item.get("link"), "title": title, "venue": venue, "year": year},
    )


def _certification(index: int, item: dict) -> Claim:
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
        },
    )


def _link_claims(links: list[dict]) -> list[Claim]:
    claims, used = [], set()
    for link in links:
        url = link.get("url")
        if not url:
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
    """One claim per education, experience, project, publication, certification, link and skill."""
    links = profile.get("links") or [] if links is None else links
    link_claims = _link_claims(links)
    by_key = {dedupe_key(c.meta["url"]): c.id for c in link_claims}

    claims: list[Claim] = []
    for index, item in enumerate(profile.get("education") or []):
        claims.append(_education(index, item))
    for index, item in enumerate(profile.get("experience") or []):
        claims.append(_experience(index, item))
    for index, item in enumerate(profile.get("projects") or []):
        claims.append(_project(index, item))

    seen = set()
    for skill in profile.get("skills") or []:
        name = _clean(skill)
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
                meta={"skill": name},
            )
        )

    for index, item in enumerate(profile.get("certifications") or []):
        claims.append(_certification(index, item))
    for index, item in enumerate(profile.get("publications") or []):
        claims.append(_publication(index, item))
    claims.extend(link_claims)

    for claim in claims:
        url = claim.meta.get("link")
        if url and (ref := by_key.get(dedupe_key(url))):
            claim.refs.append(ref)
    return claims
