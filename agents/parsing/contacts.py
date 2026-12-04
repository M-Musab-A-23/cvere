"""Deterministic contact fields from CV text: email, phone and name. No model involved.

The rules are deliberately conservative. A wrong phone number is worse than a missing one:
a national identity number or a student roll number stored as a phone number would be shown
to recruiters and included in the candidate's data export.
"""

from __future__ import annotations

import re

from . import gazetteer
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


def display_name(value: str) -> str:
    """A name written in capitals ("MUHAMMAD HAMZA TARIQ") in the usual case."""
    value = clean_text(value).strip(" ,;|")
    letters = [ch for ch in value if ch.isalpha()]
    if letters and all(ch.isupper() for ch in letters if ch.isascii()) and len(letters) > 3:
        return " ".join(
            word if len(word) <= 3 and word.endswith(".") else word.capitalize()
            for word in value.split()
        )
    return value


def name_by_typography(lines) -> str | None:
    """The largest text near the top of page 1 that looks like a name.

    A name is the biggest thing on most CVs, wherever the layout puts it: in a right-hand column
    after a sidebar, under a photo, beside a logo. `lines` are extraction `Line`s.
    """
    first_page = [line for line in lines or [] if getattr(line, "page", 1) == 1]
    if not first_page:
        return None
    height = max((line.page_height for line in first_page), default=0) or 842.0
    sizes = sorted(getattr(line, "max_size", 0) or line.size for line in first_page)
    body = sizes[len(sizes) // 2] if sizes else 0
    candidates = [
        line
        for line in first_page
        if line.top <= height * 0.45
        and (getattr(line, "max_size", 0) or line.size) >= body + 2
        and _looks_like_name(line.text)
    ]
    if not candidates:
        return None
    best = max(candidates, key=lambda line: (getattr(line, "max_size", 0) or line.size, -line.top))
    return display_name(best.text)


def find_name(text: str, lines: list[str] | None = None, layout=None) -> str | None:
    """The candidate's name: a labelled name, then the largest name-like text on page 1 (when the
    layout is known), then the first line that looks like a name."""
    labelled = _NAME_LABEL.search(text)
    if labelled and _looks_like_name(labelled.group(1)):
        return display_name(labelled.group(1))
    if layout:
        typographic = name_by_typography(layout)
        if typographic:
            return typographic

    candidates = lines if lines is not None else text.splitlines()
    for line in candidates[:15]:
        value = clean_text(line)
        if _looks_like_name(value):
            return display_name(value)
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


# Contact items are separated by bars, dots, wide gaps, dashes, or an icon glyph standing
# alone between two items ("\u2709 a@b.com \u260e +92 300 1234567 \u2302 Hyderabad, Pakistan").
_CONTACT_SPLIT = re.compile(
    r"\s*(?:[|\u2022·\u25aa\u25e6\u25cf⋅;]|\s{2,}|\s[–—-]\s|(?:^|\s)[^\w\s.,'’()+\-/@&:#%]+(?=\s))\s*"
)
_ICON = re.compile(r"^[^\w+(]+")


def _place_from_segment(segment: str) -> str | None:
    """A listed city/country inside one contact segment, as "City, Country" or "City"."""
    parts = [part.strip(" .") for part in segment.split(",") if part.strip(" .")]
    for index, part in enumerate(parts):
        name = gazetteer.city(part)
        if name is None:
            continue
        following = parts[index + 1] if index + 1 < len(parts) else ""
        country = gazetteer.country(following) or gazetteer.region(following)
        if country:
            # Keep the candidate's own spelling of both parts.
            return f"{part}, {following}"
        return part
    if len(parts) == 1 and gazetteer.country(parts[0]):
        return parts[0]
    return None


def find_location(text: str, header: list[str] | None = None) -> str | None:
    """A labelled location first, then a listed city or country in the CV header.

    Only the header is searched (the lines before the first section heading, or the first 12
    lines), so "COMSATS University Islamabad" in the education section is never the location.
    Within a line the contact segments are split ("email | phone | Lahore"), so an address
    written bare ("House 12, Street 4, G-11/2, Islamabad") still gives "Islamabad".
    """
    for match in _LOCATION_LABEL.finditer(text):
        value = clean_text(match.group(1)).strip(" ,;|")
        if value and len(value) <= 80 and not _LOCATION_STOP.search(value):
            return value
    lines = header if header is not None else text.splitlines()[:12]
    for line in lines[:15]:
        value = clean_text(line)
        if not value:
            continue
        for segment in _CONTACT_SPLIT.split(value):
            segment = _ICON.sub("", segment).strip(" ,;|")
            if segment and ("@" in segment or re.search(r"https?://|www\.|\d{4,}", segment)):
                # "a@b.com, +92-300-1112223, Multan": keep the comma parts that are not
                # contact details and read them as one place.
                kept = [
                    part.strip()
                    for part in segment.split(",")
                    if part.strip()
                    and "@" not in part
                    and not re.search(r"https?://|www\.|\d", part)
                ]
                segment = ", ".join(kept)
            if not segment:
                continue
            if re.search(r"(?i)\b(?:university|college|institute|school)\b", segment):
                continue
            place = _place_from_segment(segment)
            if place:
                return place
    # Older behaviour, for a place the gazetteer does not list: a bare "City, Country" line
    # whose second part is a listed country.
    for line in lines[:12]:
        value = clean_text(line).strip(" ,;|")
        match = _LOCATION_PAIR.match(value)
        if not match or len(value) > 60 or re.search(r"\d", value):
            continue
        if gazetteer.country(match.group(2)) or gazetteer.region(match.group(2)):
            return value
    return None
