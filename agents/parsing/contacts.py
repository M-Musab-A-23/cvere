"""Deterministic contact fields from CV text: email, phone and name. No model involved.

The rules are deliberately conservative. A wrong phone number is worse than a missing one:
a national identity number or a student roll number stored as a phone number would be shown
to recruiters and included in the candidate's data export.
"""

from __future__ import annotations

import re

from .text import clean_text

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_EMAIL_REJECT_SUFFIX = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".webp",
    ".pdf",
    ".doc",
    ".docx",
)

# A labelled number, a number with a country code, a bracketed area code, or a leading zero.
_PHONE_LABEL = re.compile(
    r"(?i)\b(?:phone|mobile|cell(?:ular)?|tel(?:ephone)?|contact|whatsapp)\b\s*[:.\-]?\s*"
)
_PHONE_CANDIDATE = re.compile(
    r"(?<![\w@])(?:"
    r"\+\d[\d\s().\-]{6,}\d"
    r"|\(\d{2,5}\)[\s.\-]?\d[\d\s().\-]{4,}\d"
    r"|0\d[\d\s().\-]{6,}\d"
    r"|\d[\d\s().\-]{8,}\d"
    r")(?![\w])"
)
_CNIC = re.compile(r"^\d{5}-\d{7}-\d$")
_YEAR_RANGE = re.compile(r"^(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}$")
_ID_CONTEXT = re.compile(
    r"(?i)\b(?:cnic|nic|roll|reg(?:istration)?|student|passport|account|invoice|"
    r"ref(?:erence)?|id|seat|enrol(?:lment)?)\b[^\n]{0,16}$"
)

_NAME_LABEL = re.compile(r"(?im)^\s*(?:full\s+name|name)\s*[:\-]\s*(.+?)\s*$")
_SECTION_WORDS = {
    "curriculum vitae",
    "curriculum",
    "vitae",
    "resume",
    "résumé",
    "cv",
    "profile",
    "summary",
    "objective",
    "contact",
    "contact details",
    "personal details",
    "personal information",
    "education",
    "experience",
    "work experience",
    "employment",
    "projects",
    "skills",
    "publications",
    "certifications",
    "certificates",
    "awards",
    "references",
    "languages",
    "interests",
    "achievements",
}
_NAME_TOKEN = re.compile(r"^[^\W\d_][^\W\d_'’.\-]*(?:['’.\-][^\W\d_]+)*\.?$", re.UNICODE)


def find_emails(text: str) -> list[str]:
    """Every distinct email address, in the order it appears."""
    seen: set[str] = set()
    emails: list[str] = []
    for match in EMAIL_RE.finditer(text):
        value = match.group(0).rstrip(".")
        if value.lower().endswith(_EMAIL_REJECT_SUFFIX) or ".." in value:
            continue
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        emails.append(value)
    return emails


def find_email(text: str) -> str | None:
    emails = find_emails(text)
    return emails[0] if emails else None


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _context_before(text: str, start: int, width: int = 24) -> str:
    line_start = text.rfind("\n", 0, start) + 1
    return text[max(line_start, start - width) : start]


def _normalise_phone(value: str) -> str:
    value = clean_text(value)
    return re.sub(r"\s+", " ", value).strip(" .,;:")


def _valid_phone(value: str, labelled: bool, context: str) -> bool:
    value = value.strip()
    digits = _digits(value)
    if not 9 <= len(digits) <= 15:
        return False
    if _CNIC.match(value) or _YEAR_RANGE.match(value):
        return False
    if _ID_CONTEXT.search(context):
        return False
    if not value.startswith("+") and not re.search(r"[()\s.\-]", value):
        # A bare run of digits is an identifier, not a phone, unless it is a national
        # mobile number written with its leading zero.
        if not (labelled and value.startswith("0")):
            return False
    return True


def find_phones(text: str) -> list[str]:
    """Every phone number that passes the checks, labelled ones first, in text order."""
    phones: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        value = _normalise_phone(value)
        key = _digits(value)
        if key and key not in seen:
            seen.add(key)
            phones.append(value)

    for label in _PHONE_LABEL.finditer(text):
        segment = text[label.end() : label.end() + 40].split("\n", 1)[0]
        match = _PHONE_CANDIDATE.search(segment)
        if match and _valid_phone(match.group(0), True, segment[: match.start()]):
            add(match.group(0))

    for match in _PHONE_CANDIDATE.finditer(text):
        context = _context_before(text, match.start())
        if _valid_phone(match.group(0), False, context):
            add(match.group(0))
    return phones


def find_phone(text: str) -> str | None:
    phones = find_phones(text)
    return phones[0] if phones else None


def _looks_like_name(value: str) -> bool:
    value = clean_text(value).strip(" ,;|")
    if not value or len(value) > 60:
        return False
    if any(character in value for character in "@:/\\<>()[]{}"):
        return False
    if re.search(r"\d", value):
        return False
    words = value.split()
    if not 2 <= len(words) <= 5:
        return False
    if value.lower().strip(" .:") in _SECTION_WORDS:
        return False
    if all(word.lower() in {"curriculum", "vitae", "resume", "résumé", "cv"} for word in words):
        return False
    return all(_NAME_TOKEN.match(word) for word in words)


def find_name(text: str, lines: list[str] | None = None) -> str | None:
    """The candidate's name: a labelled name first, then the first line that looks like one."""
    labelled = _NAME_LABEL.search(text)
    if labelled and _looks_like_name(labelled.group(1)):
        return clean_text(labelled.group(1)).strip(" ,;|")

    candidates = lines if lines is not None else text.splitlines()
    for line in candidates[:15]:
        value = clean_text(line)
        if _looks_like_name(value):
            return value.strip(" ,;|")
    first = next((clean_text(line) for line in candidates if clean_text(line)), None)
    if first and not re.search(r"[@\d]", first) and len(first) <= 60:
        return first
    return None


_LOCATION_LABEL = re.compile(
    r"(?im)^\s*(?:location|address|city|based\s+in|residence|residing\s+in)\s*[:\-]\s*(.+?)\s*$"
)
_LOCATION_STOP = re.compile(
    r"(?i)\b(?:email|phone|mobile|tel|linkedin|github|portfolio|website)\b|@|\d{4,}"
)
# An unlabelled "Lahore, Pakistan" in the header. Two capitalised, alphabetic parts only, so a
# degree line ("BSc Computer Science, NUST, 2019") or a job line with a year cannot match.
_LOCATION_PAIR = re.compile(r"^([A-Z][A-Za-z .'-]{1,40}),\s*([A-Z][A-Za-z .'-]{1,40})$")


def find_location(text: str) -> str | None:
    """A labelled location first, then a conservative "City, Country" header line."""
    for match in _LOCATION_LABEL.finditer(text):
        value = clean_text(match.group(1)).strip(" ,;|")
        if value and len(value) <= 80 and not _LOCATION_STOP.search(value):
            return value
    for line in text.splitlines()[:12]:
        value = clean_text(line).strip(" ,;|")
        if not _LOCATION_PAIR.match(value) or len(value) > 60:
            continue
        if re.search(r"\d", value) or _LOCATION_STOP.search(value):
            continue
        if value.lower().strip(" .:") in _SECTION_WORDS:
            continue
        return value
    return None
