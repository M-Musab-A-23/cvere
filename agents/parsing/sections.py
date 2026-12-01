"""Rule-based CV section parser: the fallback when the model is unavailable.

It reads section headings, then the entries inside each section. The aim is not to beat the
model; it is to keep the pipeline useful when the model is down, and to give the model's
answer a second opinion that the structuring step can merge with it. No network, no model.

Every entry keeps the text it was read from (`source_text`) and, when the caller passes the
`Document` from extraction, the page it appeared on. Later stages can therefore cite the CV
instead of repeating a bare field value.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from .contacts import find_email, find_location, find_name, find_phone
from .schema import Certification, Education, Experience, Profile, Project, Publication
from .text import Document

# ---------- headings ----------
SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": (
        "summary",
        "profile",
        "professional summary",
        "career summary",
        "executive summary",
        "objective",
        "career objective",
        "about",
        "about me",
        "personal statement",
    ),
    "education": (
        "education",
        "education and training",
        "academic background",
        "academic qualifications",
        "academic details",
        "academics",
        "qualifications",
        "educational background",
    ),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "employment history",
        "work history",
        "career history",
        "professional background",
        "relevant experience",
    ),
    "projects": (
        "projects",
        "personal projects",
        "academic projects",
        "selected projects",
        "key projects",
        "side projects",
        "portfolio",
    ),
    "skills": (
        "skills",
        "technical skills",
        "core competencies",
        "competencies",
        "technologies",
        "technical proficiencies",
        "areas of expertise",
        "expertise",
        "tools and technologies",
    ),
    "publications": (
        "publications",
        "research",
        "research publications",
        "papers",
        "journals",
        "conferences",
        "research interests",
    ),
    "certifications": (
        "certifications",
        "certificates",
        "licenses",
        "licences",
        "certifications and licenses",
        "certifications and licences",
        "professional certifications",
        "courses",
        "training",
    ),
    "awards": (
        "awards",
        "honours",
        "honors",
        "achievements",
        "accomplishments",
        "scholarships",
        "distinctions",
    ),
    "languages": ("languages", "language proficiency", "language skills"),
    "interests": ("interests", "hobbies", "activities", "extracurricular activities"),
    "references": ("references", "referees"),
}
_ALIAS_TO_SECTION = {
    alias: section for section, aliases in SECTION_ALIASES.items() for alias in aliases
}
_HEADING_INLINE = re.compile(
    r"^(?P<label>[a-z][a-z &/.'-]{1,40}?)\s*[:\-–—]\s*(?P<rest>\S.*)$", re.IGNORECASE
)
_HEADING_WORDS = 6
_LINKLIKE = re.compile(r"(?i)^(?:https?://|www\.|[\w.-]+\.[a-z]{2,}(?:[/:?#]|$))")


def _normalise_heading(value: str) -> str:
    value = value.lower().replace("&", " and ")
    value = re.sub(r"[^a-z0-9 ]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def heading_of(line: str) -> tuple[str, str | None] | None:
    """The section a line starts, with any content written on the same line."""
    value = line.strip()
    if not value:
        return None
    normalised = _normalise_heading(value)
    if normalised in _ALIAS_TO_SECTION:
        return _ALIAS_TO_SECTION[normalised], None
    match = _HEADING_INLINE.match(value)
    if match and len(match.group("label").split()) <= _HEADING_WORDS:
        label = _normalise_heading(match.group("label"))
        rest = match.group("rest").strip()
        # "Portfolio: janedoe.dev" is a labelled link, not a section heading.
        if label in _ALIAS_TO_SECTION and not _LINKLIKE.match(rest):
            return _ALIAS_TO_SECTION[label], rest
    return None


def split_sections(text: str) -> tuple[list[str], dict[str, list[str]]]:
    """Header lines before the first heading, and the lines of each section."""
    header: list[str] = []
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        heading = heading_of(line)
        if heading is not None:
            previous = current
            section, inline = heading
            # Inside a skills block, "Languages: Python, SQL" is a category, not a heading.
            if (
                inline
                and previous == "skills"
                and section
                in {
                    "languages",
                    "interests",
                    "projects",
                    "certifications",
                    "awards",
                }
            ):
                sections[previous].append(line)
                continue
            current = section
            sections.setdefault(current, [])
            if inline:
                sections[current].append(inline)
            continue
        if current is None:
            header.append(line)
        else:
            sections[current].append(line)
    return header, sections


# ---------- small helpers ----------
_BULLET = re.compile(r"^[\s\-–—*·>»\u2022\u25cf\u25aa\d.)]+\s*")
_BULLET_START = re.compile(r"^\s*[\-–—*·>»\u2022\u25cf\u25aa]")
_URL_ONLY = re.compile(r"(?i)^(?:https?://|www\.)\S+$")
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DATE = rf"(?:{_MONTH}\s+)?(?:19|20)\d{{2}}"
_DATE_RANGE = re.compile(
    rf"(?P<start>{_DATE})\s*(?:-|–|—|to|until|through)\s*"
    rf"(?P<end>{_DATE}|present|current|now|ongoing)",
    re.IGNORECASE,
)
_SINGLE_DATE = re.compile(rf"\b(?:{_MONTH}\s+)?(?:19|20)\d{{2}}\b", re.IGNORECASE)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_GRADE = re.compile(
    r"(?i)\b(?:cgpa|gpa|percentage|marks?)\s*[:=]?\s*"
    r"(\d+(?:\.\d+)?)(?:\s*/\s*(\d+(?:\.\d+)?))?"
)
_SEGMENT = re.compile(r"\s*[|\u2022·;]\s*|\s+[—–]\s+|,\s+")


def clean_line(line: str) -> str:
    return _BULLET.sub("", line).strip(" \t,;:|-–—")


def segments(line: str) -> list[str]:
    return [part.strip(" \t,;:|-–—") for part in _SEGMENT.split(line) if part.strip(" \t,;:|-–—")]


def date_range(text: str) -> tuple[str, str] | None:
    match = _DATE_RANGE.search(text)
    if match:
        return match.group("start").strip(), match.group("end").strip()
    return None


def single_year(text: str) -> str | None:
    years = _YEAR.findall(text)
    return years[-1] if years else None


def strip_dates(text: str) -> str:
    text = _DATE_RANGE.sub(" ", text)
    text = _SINGLE_DATE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip(" ,;:|-–—")


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    kept: list[str] = []
    for value in values:
        key = re.sub(r"\s+", " ", value).strip().lower()
        if key and key not in seen:
            seen.add(key)
            kept.append(value.strip())
    return kept


def _blocks(lines: list[str], starts_new: Callable[[str, list[str]], bool]) -> list[list[str]]:
    """Group lines into entry blocks, letting the section decide where a new entry begins."""
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        text = clean_line(line)
        if not text:
            continue
        if current and starts_new(text, current):
            blocks.append(current)
            current = []
        current.append(text)
    if current:
        blocks.append(current)
    return blocks


def _join(block: list[str]) -> str:
    return " ".join(part for part in block if part)


def _page_of(document: Document | None, source_text: str | None) -> int | None:
    if document is None or not source_text:
        return None
    words = source_text.split()
    candidates = [source_text[:80]]
    for size in (60, 40, 30, 20, 12):
        candidates.append(source_text[:size])
    for count in (4, 3, 2, 1):
        if len(words) >= count:
            candidates.append(" ".join(words[:count]))
    for candidate in candidates:
        located = document.locate(candidate.strip())
        if located is not None:
            return located[0]
    return None


# ---------- education ----------
_DEGREE = re.compile(
    r"\b(?:b\.?\s?sc|b\.?\s?s\.?|bachelor(?:'s)?|m\.?\s?sc|m\.?\s?s\.?|master(?:'s)?|"
    r"ph\.?\s?d|doctor(?:ate)?|diploma|intermediate|f\.?\s?sc|matric|associate(?:'s)?|"
    r"b\.?\s?tech|m\.?\s?tech|mba|bcs|mcs|llb|llm|be|b\.?e\.?)\b",
    re.IGNORECASE,
)
_INSTITUTION = re.compile(
    r"\b(?:university|college|institute|school|academy|polytechnic|technical university)\b",
    re.IGNORECASE,
)
_INSTITUTION_NAMES = (
    "nust",
    "lums",
    "fast",
    "comsats",
    "uet",
    "giki",
    "pieas",
    "iba",
    "iiui",
    "bahria",
    "szabist",
    "ned",
    "quaid",
    "punjab university",
    "air university",
)


def _institution_position(text: str) -> int | None:
    positions = [match.start() for match in [_INSTITUTION.search(text)] if match]
    for name in _INSTITUTION_NAMES:
        match = re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE)
        if match:
            positions.append(match.start())
    return min(positions) if positions else None


def _degree_and_institution(text: str) -> tuple[str | None, str | None]:
    text = strip_dates(_GRADE.sub(" ", text)).strip(" ,;:|-–—")
    degree = _DEGREE.search(text)
    institution = _institution_position(text)
    if degree and institution is not None:
        if degree.start() < institution:
            return (
                text[degree.start() : institution].strip(" ,;:|-–—"),
                text[institution:].strip(" ,;:|-–—"),
            )
        return (
            text[degree.start() :].strip(" ,;:|-–—"),
            text[: degree.start()].strip(" ,;:|-–—"),
        )
    if degree:
        return text[degree.start() :].strip(" ,;:|-–—"), None
    if institution is not None:
        return None, text[institution:].strip(" ,;:|-–—")
    return None, None


def _field_of(degree: str | None) -> str | None:
    if not degree:
        return None
    match = re.search(r"\bin\s+([A-Za-z][A-Za-z &/.-]{2,60})", degree)
    return match.group(1).strip(" ,;:|-–—") if match else None


def _grade_value(text: str) -> str | None:
    match = _GRADE.search(text)
    if not match:
        return None
    return f"{match.group(1)}/{match.group(2)}" if match.group(2) else match.group(1)


def _education_starts(text: str, block: list[str]) -> bool:
    text_degree = bool(_DEGREE.search(text))
    text_institution = _institution_position(text) is not None
    block_degree = any(_DEGREE.search(line) for line in block)
    block_institution = any(_institution_position(line) is not None for line in block)
    if date_range(text) and any(date_range(line) for line in block):
        return True
    if text_degree and block_degree:
        return True
    if text_institution and block_institution:
        return True
    if text_degree and block_institution and not block_degree:
        return True
    return False


def parse_education(lines: list[str], document: Document | None = None) -> list[Education]:
    entries: list[Education] = []
    for block in _blocks(lines, _education_starts):
        text = _join(block)
        degree, institution = _degree_and_institution(text)
        if not degree and not institution:
            continue
        dates = date_range(text)
        grade = _grade_value(text)
        entry = Education(
            institution=institution,
            degree=degree,
            field=_field_of(degree),
            grade=grade,
            source_text=text[:500],
        )
        if dates:
            entry.start, entry.end = dates
        else:
            entry.end = single_year(text)
        entry.page = _page_of(document, entry.source_text)
        entries.append(entry)
    return _dedupe_education(entries)


def _dedupe_education(entries: list[Education]) -> list[Education]:
    seen: set[tuple] = set()
    kept: list[Education] = []
    for entry in entries:
        key = (
            (entry.institution or "").lower(),
            (entry.degree or "").lower(),
            entry.start or "",
            entry.end or "",
        )
        if key in seen or not any(key[:2]):
            continue
        seen.add(key)
        kept.append(entry)
    return kept


# ---------- experience ----------
_TITLE = re.compile(
    r"\b(engineer|developer|intern|manager|analyst|designer|consultant|researcher|"
    r"lecturer|teacher|assistant|associate|lead|architect|scientist|officer|coordinator|"
    r"administrator|specialist|technician|supervisor|director|founder|freelancer|"
    r"programmer|tester|devops|sre|accountant|recruiter|marketer|editor|writer|"
    r"president|secretary|volunteer|tutor)\b",
    re.IGNORECASE,
)
_ORG_AT = re.compile(r"\s+(?:at|@)\s+", re.IGNORECASE)


def _title_and_organization(text: str) -> tuple[str | None, str | None]:
    text = strip_dates(_GRADE.sub(" ", text)).strip(" ,;:|-–—")
    parts = [part for part in _ORG_AT.split(text) if part.strip()]
    if len(parts) >= 2 and _TITLE.search(parts[0]):
        return parts[0].strip(" ,;:|-–—"), parts[1].strip(" ,;:|-–—")
    pieces = segments(text)
    title = next((piece for piece in pieces if _TITLE.search(piece)), None)
    organization = next(
        (piece for piece in pieces if piece != title and not _YEAR.search(piece)), None
    )
    if title:
        return title, organization
    if pieces:
        return pieces[0], (pieces[1] if len(pieces) > 1 else None)
    return None, None


def _title_and_organization_block(block: list[str]) -> tuple[str | None, str | None]:
    title: str | None = None
    organization: str | None = None
    title_index: int | None = None
    for index, line in enumerate(block):
        if date_range(line):
            continue
        candidate_title, candidate_org = _title_and_organization(line)
        if candidate_title and _TITLE.search(candidate_title):
            title, title_index = candidate_title, index
            organization = organization or candidate_org
            break

    for index, line in enumerate(block):
        if index == title_index or _TITLE.search(line):
            continue
        if date_range(line):
            before = strip_dates(line).strip(" ,;:|-–—")
            if before and len(before.split()) <= 10:
                organization = organization or before
            continue
        if (
            organization is None
            and len(line.split()) <= 10
            and not line.endswith(".")
            and not _BULLET_START.match(line)
        ):
            organization = line.strip(" ,;:|-–—")

    if title is None and block:
        title, organization = _title_and_organization(block[0])
    return title, organization


def _experience_starts(text: str, block: list[str]) -> bool:
    block_has_date = any(date_range(line) for line in block)
    block_has_title = any(_TITLE.search(line) for line in block)
    if date_range(text) and block_has_date:
        return True
    if _TITLE.search(text) and block_has_date:
        return True
    if _TITLE.search(text) and block_has_title and len(block) >= 2:
        return True
    return False


def parse_experience(lines: list[str], document: Document | None = None) -> list[Experience]:
    entries: list[Experience] = []
    for block in _blocks(lines, _experience_starts):
        text = _join(block)
        dates = date_range(text)
        title, organization = _title_and_organization_block(block)
        if not title or not _TITLE.search(title):
            continue
        description_lines = [
            line
            for line in block
            if line not in {title, organization}
            and not date_range(line)
            and not _TITLE.search(line)
        ]
        description = " ".join(description_lines).strip()
        entry = Experience(
            title=title,
            organization=organization,
            description=description[:1000] or None,
            source_text=text[:500],
        )
        if dates:
            entry.start, entry.end = dates
        else:
            entry.end = single_year(text)
        entry.page = _page_of(document, entry.source_text)
        entries.append(entry)
    return _dedupe_experience(entries)


def _dedupe_experience(entries: list[Experience]) -> list[Experience]:
    seen: set[tuple] = set()
    kept: list[Experience] = []
    for entry in entries:
        key = (
            (entry.title or "").lower(),
            (entry.organization or "").lower(),
            entry.start or "",
            entry.end or "",
        )
        if key in seen or not any(key[:2]):
            continue
        seen.add(key)
        kept.append(entry)
    return kept


# ---------- projects ----------
_TECH_LABEL = re.compile(
    r"(?i)\b(?:tech(?:nologies)?|stack|built with|tools|frameworks?)\s*[:\-]\s*(.+)$"
)
_TECH_SPLIT = re.compile(r"\s*[,;/|]\s*")


def _project_starts(text: str, block: list[str]) -> bool:
    if _TECH_LABEL.search(text) or _BULLET_START.match(text) or _URL_ONLY.match(text):
        return False
    if len(text.split()) > 10:
        return False
    if len(block) >= 2 and not _TECH_LABEL.search(block[-1]):
        return True
    return bool(_TECH_LABEL.search(block[-1])) if block else False


def parse_projects(lines: list[str], document: Document | None = None) -> list[Project]:
    entries: list[Project] = []
    for block in _blocks(lines, _project_starts):
        technologies: list[str] = []
        prose: list[str] = []
        for line in block:
            tech = _TECH_LABEL.search(line)
            if tech:
                technologies.extend(
                    part.strip(" .;")
                    for part in _TECH_SPLIT.split(tech.group(1))
                    if part.strip(" .;")
                )
            elif not _URL_ONLY.match(line):
                prose.append(line)
        if not prose:
            continue
        head = prose[0]
        parts = re.split(r"\s*[—–:]\s+|\s+-\s+", head, maxsplit=1)
        name = parts[0].strip(" ,;:|-–—")
        inline = parts[1].strip() if len(parts) > 1 else ""
        description = " ".join([inline, *prose[1:]]).strip()
        if not name:
            continue
        entry = Project(
            name=name[:200],
            description=description[:1000] or None,
            technologies=_dedupe(technologies),
            source_text=_join(block)[:500],
        )
        entry.page = _page_of(document, entry.source_text)
        entries.append(entry)
    return _dedupe_projects(entries)


def _dedupe_projects(entries: list[Project]) -> list[Project]:
    seen: set[str] = set()
    kept: list[Project] = []
    for entry in entries:
        key = (entry.name or "").lower()
        if not key or key in seen:
            continue
        seen.add(key)
        kept.append(entry)
    return kept


# ---------- skills, languages, lists ----------
_SKILL_SPLIT = re.compile(r"\s*[,;|\u2022·]\s*")
_SKILL_LABEL = re.compile(
    r"(?i)^(?:technical\s+)?skills?\s*[:\-]\s*|"
    r"^(?:programming(?:\s+languages?)?|languages?|frameworks?|libraries|tools|databases|platforms|cloud|"
    r"methodologies|soft\s+skills|development|technologies|tech\s+stack|core\s+competencies)\s*[:\-]\s*"
)


def parse_skills(lines: list[str]) -> list[str]:
    values: list[str] = []
    for line in lines:
        text = clean_line(line)
        if ":" in text:
            prefix, _, rest = text.partition(":")
            if len(prefix.split()) <= 3 and not any(c.isdigit() for c in prefix) and rest.strip():
                text = rest
        text = _SKILL_LABEL.sub("", text)
        values.extend(part for part in _SKILL_SPLIT.split(text) if part)
    cleaned: list[str] = []
    for value in values:
        value = value.strip(" .;:-–—")
        if not value or len(value) > 60 or _YEAR.search(value):
            continue
        if len(value.split()) > 6:
            continue
        cleaned.append(value)
    return _dedupe(cleaned)[:100]


def parse_list(lines: list[str], limit: int = 20) -> list[str]:
    values: list[str] = []
    for line in lines:
        text = clean_line(line)
        values.extend(part for part in _SKILL_SPLIT.split(text) if part)
    return _dedupe([value.strip(" .;:-–—") for value in values if value.strip(" .;:-–—")])[:limit]


def parse_lines_list(lines: list[str], limit: int = 20) -> list[str]:
    """One item per line, for awards where a comma is part of the sentence."""
    values = [clean_line(line) for line in lines if clean_line(line)]
    return _dedupe(values)[:limit]


# ---------- publications ----------
_VENUE = re.compile(
    r"(?i)\b(journal|conference|proceedings|symposium|workshop|ieee|acm|springer|"
    r"elsevier|arxiv|doi|transactions|letters)\b"
)
_IDENTIFIER_ONLY = re.compile(r"(?i)^(?:doi|arxiv|orcid|https?://|www\.)\s*[:\-]?\s*\S+$")


def _publication_starts(text: str, block: list[str]) -> bool:
    block_has_metadata = any(single_year(line) or _VENUE.search(line) for line in block)
    line_has_metadata = bool(single_year(text) or _VENUE.search(text))
    if line_has_metadata and not block_has_metadata:
        return False  # this line is the venue or year of the title above it
    return bool(block_has_metadata)


def parse_publications(lines: list[str], document: Document | None = None) -> list[Publication]:
    entries: list[Publication] = []
    for block in _blocks(lines, _publication_starts):
        text = clean_line(_join(block))
        if not text or len(text.split()) < 2 or _IDENTIFIER_ONLY.match(text):
            continue
        year = single_year(text)
        venue_match = _VENUE.search(text)
        if venue_match and venue_match.start() > 0:
            title = text[: venue_match.start()]
            venue = text[venue_match.start() :]
            if year:
                venue = re.split(rf"\b{year}\b", venue, maxsplit=1)[0]
            venue = venue.strip(" ,;:|-–—.\"'")
        else:
            venue = next((piece for piece in segments(text) if _VENUE.search(piece)), None)
            title = text
            if venue and venue in title:
                title = title.split(venue, 1)[0]
        if year:
            title = re.split(rf"\b{year}\b", title, maxsplit=1)[0]
        title = title.strip(" ,;:|-–—.\"'")
        if not title or len(title.split()) < 2:
            continue
        entry = Publication(title=title[:400], venue=venue, year=year, source_text=text[:500])
        entry.page = _page_of(document, entry.source_text)
        entries.append(entry)
    return _dedupe_publications(entries)


def _dedupe_publications(entries: list[Publication]) -> list[Publication]:
    seen: set[str] = set()
    kept: list[Publication] = []
    for entry in entries:
        key = (entry.title or "").lower()
        if not key or key in seen:
            continue
        seen.add(key)
        kept.append(entry)
    return kept


# ---------- certifications ----------
_ISSUER = re.compile(
    r"(?i)\b(coursera|udemy|edx|google|microsoft|aws|amazon|cisco|meta|ibm|oracle|"
    r"credly|linux foundation|comptia|pmi|scrum\.org|nvidia|deeplearning\.ai|"
    r"university|institute)\b"
)
_CREDENTIAL_ID = re.compile(
    r"(?i)(?:credential(?:\s+id)?|certificate\s+id|cert(?:ification)?\s+id|licen[cs]e\s+"
    r"(?:no\.?|number))\s*[:#]?\s*([A-Z0-9][A-Z0-9\-]{3,})"
)
_CERT_WORD = re.compile(
    r"(?i)certif|course|licen[cs]e|credential|speciali[sz]ation|training|nanodegree"
)


def _credential_value(text: str) -> str | None:
    """A credential identifier must contain a digit; otherwise "https" looks like one."""
    for match in _CREDENTIAL_ID.finditer(text):
        value = match.group(1).strip("-")
        if len(value) >= 5 and any(character.isdigit() for character in value):
            return value
    return None


def _certification_starts(text: str, block: list[str]) -> bool:
    if _CREDENTIAL_ID.search(text) or _IDENTIFIER_ONLY.match(text) or _URL_ONLY.match(text):
        return False
    if re.match(r"(?i)^(?:credential|link|verify|verification)\b", text):
        return False
    if not block:
        return True
    # A year or issuer line with no certificate word continues the certificate above it.
    if single_year(text) and not _CERT_WORD.search(text):
        return False
    if _ISSUER.search(text) and not _CERT_WORD.search(text):
        return False
    return True


def _certification_name_line(block: list[str]) -> str | None:
    for line in block:
        if _CREDENTIAL_ID.search(line) or _URL_ONLY.match(line):
            continue
        if re.match(r"(?i)^(?:credential|link|verify|verification)\b", line):
            continue
        if single_year(line) and not _CERT_WORD.search(line):
            continue
        return line
    return None


def parse_certifications(lines: list[str], document: Document | None = None) -> list[Certification]:
    entries: list[Certification] = []
    for block in _blocks(lines, _certification_starts):
        name_line = _certification_name_line(block)
        if not name_line:
            continue
        parts = re.split(r"\s+(?:by|from)\s+|\s*[—–]\s+|\s+-\s+|,\s*", name_line, maxsplit=1)
        name = parts[0].strip(" ,;:|-–—")
        issuer = parts[1].strip(" ,;:|-–—") if len(parts) > 1 else None
        if issuer:
            issuer = strip_dates(issuer).strip(" ,;:|-–—") or None
        for line in block:
            if line == name_line or issuer:
                continue
            if (
                _CREDENTIAL_ID.search(line)
                or _URL_ONLY.match(line)
                or re.match(r"(?i)^(?:credential|link|verify|verification)\b", line)
            ):
                continue
            issuer = strip_dates(line).strip(" ,;:|-–—") or None
        if not issuer:
            match = _ISSUER.search(name_line)
            issuer = match.group(0) if match else None
        joined = _join(block)
        credential_id = next((value for line in block if (value := _credential_value(line))), None)
        entry = Certification(
            name=name[:300] or None,
            issuer=issuer,
            date=single_year(joined),
            credential_id=credential_id,
            source_text=joined[:500],
        )
        entry.page = _page_of(document, entry.source_text)
        entries.append(entry)
    return _dedupe_certifications(entries)


def _dedupe_certifications(entries: list[Certification]) -> list[Certification]:
    seen: set[str] = set()
    kept: list[Certification] = []
    for entry in entries:
        key = (entry.name or "").lower()
        if not key or key in seen:
            continue
        seen.add(key)
        kept.append(entry)
    return kept


# ---------- whole profile ----------
def parse_rules(text: str, document: Document | None = None) -> Profile:
    """Build a profile from headings and entries alone. Links are added by the caller."""
    header, sections = split_sections(text)
    profile = Profile(
        name=find_name("\n".join(header) if header else text),
        email=find_email(text),
        phone=find_phone(text),
        location=find_location(text),
    )
    if "summary" in sections:
        profile.summary = " ".join(clean_line(line) for line in sections["summary"])[:1000]
    if "education" in sections:
        profile.education = parse_education(sections["education"], document)
    if "experience" in sections:
        profile.experience = parse_experience(sections["experience"], document)
    if "projects" in sections:
        profile.projects = parse_projects(sections["projects"], document)
    if "skills" in sections:
        profile.skills = parse_skills(sections["skills"])
    if "publications" in sections:
        profile.publications = parse_publications(sections["publications"], document)
    if "certifications" in sections:
        profile.certifications = parse_certifications(sections["certifications"], document)
    if "awards" in sections:
        profile.awards = parse_lines_list(sections["awards"])
    if "languages" in sections:
        profile.languages = parse_list(sections["languages"])
    if "interests" in sections:
        profile.interests = parse_list(sections["interests"])

    if not sections:
        # A CV without headings: read the whole text, but only the checks that still work.
        body = [clean_line(line) for line in text.splitlines() if line.strip()]
        profile.education = parse_education(body, document)
        profile.experience = parse_experience(body, document)
        if _has_project_signal(body):
            profile.projects = parse_projects(body, document)
        skill_lines = _skill_lines(body, profile.location)
        if skill_lines:
            profile.skills = parse_skills(skill_lines)
        profile.warnings.append(
            "No section headings were found; entries were read from the whole text."
        )
    if not profile.education and not profile.experience and not profile.projects:
        profile.warnings.append("No education, experience or project entries were found in the CV.")
    if header:
        profile.headline = _headline(header, profile.name, profile.location)
    return profile


def _headline(header: list[str], name: str | None, location: str | None = None) -> str | None:
    for line in header:
        text = clean_line(line)
        if not text or text == name or text == location:
            continue
        if "@" in text or _YEAR.search(text) or re.search(r"\d{4,}", text):
            continue
        # A degree, a job line or a comma-separated skill list is not a headline.
        if _DEGREE.search(text) or _institution_position(text) is not None:
            continue
        if text.count(",") >= 2:
            continue
        if len(text) <= 80 and 1 <= len(text.split()) <= 10:
            return text
    return None


def _has_project_signal(lines: list[str]) -> bool:
    return any(
        re.search(r"(?i)\b(?:project|built|developed|created|implemented)\b|https?://", line)
        for line in lines
    )


def _skill_lines(lines: list[str], location: str | None = None) -> list[str]:
    """Lines that look like a list of skills, for a CV that has no headings.

    A whole-text scan would turn the name, email, degree and job lines into "skills" because
    they contain commas. Only a labelled line or a line with three or more list items is used.
    """
    candidates: list[str] = []
    for line in lines:
        text = clean_line(line)
        if not text or (location and text == location):
            continue
        if _SKILL_LABEL.match(text):
            candidates.append(text)
            continue
        if "@" in text or _YEAR.search(text):
            continue
        if _DEGREE.search(text) or _institution_position(text) is not None or _TITLE.search(text):
            continue
        items = [part for part in _SKILL_SPLIT.split(text) if part.strip()]
        if len(items) >= 3 and len(text.split()) <= 15:
            candidates.append(text)
    return candidates
