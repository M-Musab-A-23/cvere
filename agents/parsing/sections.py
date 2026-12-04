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

from . import gazetteer
from .contacts import find_email, find_location, find_name, find_phone, name_by_typography
from .schema import (
    CareerBreak,
    Certification,
    Education,
    Experience,
    Profile,
    Project,
    Publication,
)
from .text import Document

# ---------- headings ----------
SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": (
        "objective statement",
        "career profile",
        "professional profile",
        "overview",
        "introduction",
        "bio",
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
        "education and qualifications",
        "academic profile",
        "academic record",
        "educational qualifications",
        "academic credentials",
        "studies",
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
        "teaching experience",
        "research experience",
        "industry experience",
        "industrial experience",
        "internships",
        "internship",
        "internship experience",
        "work and experience",
        "positions held",
        "employment record",
        "professional history",
        "career",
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
        "final year project",
        "final year projects",
        "fyp",
        "fydp",
        "capstone project",
        "major projects",
        "notable projects",
        "academic and personal projects",
        "projects and research",
        "projects",
        "personal projects",
        "academic projects",
        "selected projects",
        "key projects",
        "side projects",
        "portfolio",
    ),
    "skills": (
        "tools",
        "software",
        "tools and software",
        "technical stack",
        "tech stack",
        "skills and tools",
        "skills and expertise",
        "key skills",
        "technical expertise",
        "professional skills",
        "soft skills",
        "programming skills",
        "computer skills",
        "it skills",
        "skill set",
        "skillset",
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
        "selected publications",
        "journal publications",
        "conference publications",
        "peer reviewed publications",
        "research papers",
        "publications",
        "research",
        "research publications",
        "papers",
        "journals",
        "conferences",
        "research interests",
    ),
    "certifications": (
        "licenses and certifications",
        "licences and certifications",
        "certifications and courses",
        "courses and certifications",
        "online courses",
        "trainings",
        "professional development",
        "certifications and training",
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
        "honors and awards",
        "honours and awards",
        "awards and honors",
        "awards and achievements",
        "achievements and awards",
        "grants",
        "research grants",
        "funding",
        "recognition",
        "scholarships and awards",
        "awards",
        "honours",
        "honors",
        "achievements",
        "accomplishments",
        "scholarships",
        "distinctions",
    ),
    "languages": ("spoken languages", "languages", "language proficiency", "language skills"),
    "interests": (
        "hobbies and interests",
        "interests and hobbies",
        "personal interests",
        "interests",
        "hobbies",
        "activities",
        "extracurricular activities",
    ),
    "references": ("references", "referees"),
    # Read but not part of the structured profile: kept in `extra_sections` so nothing the
    # candidate wrote is silently dropped, and so they never bleed into the section above.
    "contact": (
        "contact",
        "contact details",
        "contact information",
        "contact info",
        "personal details",
        "personal information",
        "personal info",
        "personal data",
    ),
    "extra": (
        "volunteering",
        "volunteer experience",
        "volunteer work",
        "leadership",
        "leadership and activities",
        "leadership experience",
        "extracurricular",
        "co curricular activities",
        "affiliations",
        "professional affiliations",
        "memberships",
        "professional memberships",
        "relevant coursework",
        "coursework",
        "talks",
        "presentations",
        "conferences and talks",
        "patents",
        "workshops",
        "declaration",
        # Breaks are read out of this section into Profile.career_breaks (parse_rules).
        "career break",
        "career breaks",
        "career gap",
        "career gaps",
        "employment gap",
        "employment gaps",
    ),
}
_ALIAS_TO_SECTION = {
    alias: section for section, aliases in SECTION_ALIASES.items() for alias in aliases
}
# Headings of CVs written in Urdu. Matched as written (after decoration and a trailing colon
# are removed), since the Latin normalisation above keeps only a to z.
URDU_HEADINGS: dict[str, str] = {
    **dict.fromkeys(
        ("خلاصہ", "تعارف", "مقصد", "پروفائل", "ذاتی خلاصہ", "پیشہ ورانہ خلاصہ", "میرے بارے میں"),
        "summary",
    ),
    **dict.fromkeys(
        ("تعلیم", "تعلیمی قابلیت", "تعلیمی پس منظر", "تعلیمی ریکارڈ", "قابلیت", "تعلیمی اسناد"),
        "education",
    ),
    **dict.fromkeys(
        (
            "تجربہ",
            "پیشہ ورانہ تجربہ",
            "کام کا تجربہ",
            "ملازمت",
            "ملازمت کا تجربہ",
            "ملازمت کی تاریخ",
            "تدریسی تجربہ",
        ),
        "experience",
    ),
    **dict.fromkeys(("منصوبے", "پراجیکٹس", "پروجیکٹس", "منصوبہ جات"), "projects"),
    **dict.fromkeys(
        ("مہارتیں", "مہارت", "ہنر", "تکنیکی مہارتیں", "کمپیوٹر مہارتیں", "صلاحیتیں"), "skills"
    ),
    **dict.fromkeys(("اشاعتیں", "تحقیقی مقالے", "تحقیق", "مطبوعات"), "publications"),
    **dict.fromkeys(
        ("سرٹیفیکیشنز", "سرٹیفکیٹس", "سرٹیفیکیٹس", "اسناد", "کورسز", "تربیت", "تربیتی کورسز"),
        "certifications",
    ),
    **dict.fromkeys(("اعزازات", "کامیابیاں", "انعامات", "وظائف"), "awards"),
    **dict.fromkeys(("زبانیں", "زبان"), "languages"),
    **dict.fromkeys(("دلچسپیاں", "مشاغل", "شوق"), "interests"),
    **dict.fromkeys(("حوالہ جات", "حوالے"), "references"),
    **dict.fromkeys(("رابطہ", "رابطے کی تفصیلات", "ذاتی معلومات", "ذاتی تفصیلات"), "contact"),
    **dict.fromkeys(("رضاکارانہ کام", "قیادت", "رکنیت"), "extra"),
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


# The last word of a heading names its section: "Teaching Experience", "Research Grants",
# "Final Year Project". Used only for a line that is shaped like a heading (below).
_HEADING_NOUNS: dict[str, str] = {
    **dict.fromkeys(
        (
            "experience",
            "experiences",
            "employment",
            "history",
            "internships",
            "internship",
            "positions",
            "appointments",
        ),
        "experience",
    ),
    **dict.fromkeys(("education", "qualifications", "qualification", "academics"), "education"),
    **dict.fromkeys(("projects", "project", "capstone"), "projects"),
    **dict.fromkeys(
        (
            "skills",
            "competencies",
            "proficiencies",
            "expertise",
            "technologies",
            "toolkit",
            "tools",
            "stack",
        ),
        "skills",
    ),
    **dict.fromkeys(("publications", "papers", "articles"), "publications"),
    **dict.fromkeys(
        (
            "certifications",
            "certificates",
            "licenses",
            "licences",
            "credentials",
            "courses",
            "trainings",
        ),
        "certifications",
    ),
    **dict.fromkeys(
        (
            "awards",
            "honors",
            "honours",
            "achievements",
            "accomplishments",
            "scholarships",
            "grants",
            "distinctions",
        ),
        "awards",
    ),
    "languages": "languages",
    **dict.fromkeys(("interests", "hobbies"), "interests"),
    **dict.fromkeys(("references", "referees"), "references"),
    **dict.fromkeys(("summary", "objective", "profile"), "summary"),
    **dict.fromkeys(
        (
            "volunteering",
            "activities",
            "affiliations",
            "memberships",
            "coursework",
            "talks",
            "presentations",
            "patents",
            "workshops",
            "leadership",
            "extracurriculars",
        ),
        "extra",
    ),
}
_HEADING_SHAPE = re.compile(r"^[^\W\d_][^\d@:/\\|,;()]{1,48}$", re.UNICODE)
# Decorations designers put in front of a heading: bars, icons, numbering.
_HEADING_DECORATION = re.compile(r"^[\W_\d.]+(?=[^\W\d_])", re.UNICODE)
# A list bullet, a space, a short label and content after its colon. Block glyphs such as
# "▌" decorate headings and are left out.
_LIST_ITEM_LABEL = re.compile(
    r"^\s*[\u2022\u25e6\u2023\u25aa·∙*\-\u27a4\u25b8\u25ba\u2713]\s+"
    r"[^\W\d_][^:\n]{0,40}:\s*\S"
)


def _heading_shaped(value: str, strong: bool) -> bool:
    """Short, no digits, no sentence punctuation, and written like a heading: all capitals,
    every word capitalised, or set in bold/larger type (`strong`, from the layout)."""
    if not _HEADING_SHAPE.match(value) or value.endswith((".", ",")):
        return False
    words = value.split()
    if not 1 <= len(words) <= 5:
        return False
    letters = [ch for ch in value if ch.isalpha()]
    caps = bool(letters) and all(ch.isupper() for ch in letters)
    title_case = all(
        word[:1].isupper() or word.lower() in {"and", "of", "&", "in"} for word in words
    )
    return caps or strong or (title_case and len(words) <= 3)


# Nouns that also end ordinary entry titles ("Data Engineering Internship", "Final Year
# Project"): a title-case line ending in one counts as a heading only in capitals or bold type.
_AMBIGUOUS_NOUNS = {
    "internship",
    "internships",
    "project",
    "projects",
    "capstone",
    "positions",
    "history",
    "courses",
    "papers",
    "articles",
    "tools",
    "stack",
    "service",
    "profile",
    "leadership",
    "technologies",
    "talks",
    "presentations",
    "workshops",
    "trainings",
    "activities",
}


def classify_heading(line: str, strong: bool = False) -> tuple[str, str | None, bool] | None:
    """(section, content on the same line, exact) for a heading line, else None.

    `exact` is True when the heading is a listed alias; False when it was recognised only by
    its last word ("Teaching Experience"), which the caller treats more cautiously.
    `strong` says the layout set this line in bold or larger type than the body text.
    """
    value = _HEADING_DECORATION.sub("", line.strip()).strip()
    if not value:
        return None
    # A bulleted "Coursework: OOP, Circuits" under a degree is a detail of that entry: a bullet
    # with content after its label is a list item. A bare bulleted heading ("SKILLS") counts.
    if _LIST_ITEM_LABEL.match(line):
        return None
    # "technologies." at the end of a wrapped sentence is prose, not a heading.
    if value.endswith(".") and value[:1].islower():
        return None
    urdu = re.sub(r"\s+", " ", value).strip(" :：؛،")
    if urdu in URDU_HEADINGS:
        return URDU_HEADINGS[urdu], None, True
    label, colon, rest = urdu.partition(":")
    if colon and label.strip() in URDU_HEADINGS and rest.strip():
        return URDU_HEADINGS[label.strip()], rest.strip(), True
    normalised = _normalise_heading(value)
    if normalised in _ALIAS_TO_SECTION:
        return _ALIAS_TO_SECTION[normalised], None, True
    match = _HEADING_INLINE.match(value)
    if match and len(match.group("label").split()) <= _HEADING_WORDS:
        label = _normalise_heading(match.group("label"))
        rest = match.group("rest").strip()
        # "Portfolio: janedoe.dev" is a labelled link, not a section heading.
        if label in _ALIAS_TO_SECTION and not _LINKLIKE.match(rest):
            return _ALIAS_TO_SECTION[label], rest, True
    if _heading_shaped(value, strong):
        words = normalised.split()
        letters = [ch for ch in value if ch.isalpha()]
        emphatic = strong or (bool(letters) and all(ch.isupper() for ch in letters))
        if (
            words
            and words[-1] in _HEADING_NOUNS
            and (emphatic or words[-1] not in _AMBIGUOUS_NOUNS)
        ):
            return _HEADING_NOUNS[words[-1]], None, False
    return None


def heading_of(line: str, strong: bool = False) -> tuple[str, str | None] | None:
    """The section a line starts, with any content written on the same line."""
    found = classify_heading(line, strong)
    return (found[0], found[1]) if found else None


def split_sections(
    text: str,
    strong_lines: set[str] | None = None,
    name: str | None = None,
) -> tuple[list[str], dict[str, list[str]]]:
    """Header lines before the first heading, and the lines of each section.

    `strong_lines` are the texts of lines the layout set in bold or larger type (headings are);
    `name` is the candidate's name: in a sidebar layout it comes after the sidebar's sections,
    and the lines from it to the next heading belong to the header, not to the sidebar section.
    Lines of the "contact" section are header lines too.
    """
    header: list[str] = []
    sections: dict[str, list[str]] = {}
    current: str | None = None
    strong_lines = strong_lines or set()
    name_key = _normalise_heading(name) if name else None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if name_key and current is not None and _normalise_heading(line) == name_key:
            current = None
            header.append(line)
            continue
        found = classify_heading(line, strong=line in strong_lines)
        if found is not None and not found[2]:
            letters = [ch for ch in line if ch.isalpha()]
            caps = bool(letters) and all(ch.isupper() for ch in letters)
            # A title recognised only by its last word, inside the section it would start, is an
            # entry ("Research Experience" under EXPERIENCE), not a new heading.
            if found[0] == (current or "").split(":")[0] and not caps:
                found = None
        if found is not None and found[0] == "contact":
            current = None
            if found[1]:
                header.append(found[1])
            continue
        heading = (found[0], found[1]) if found else None
        if heading is not None:
            previous = current
            section, inline = heading
            if section == "extra":
                # Each unlisted section keeps its own title so it can be shown and cited.
                section = "extra:" + _HEADING_DECORATION.sub("", line).strip()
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
# Bullet glyphs seen in real CV templates: ASCII dashes and stars, the bullet and middle dots,
# triangles and arrows, squares, circles, diamonds and check marks.
_BULLET_GLYPHS = (
    r"\-–—*·>»\u2022\u2023\u2043\u2219\u25aa\u25ab\u25a0\u25a1\u25b6\u25b8\u25ba\u25c6\u25c7"
    r"\u25cb\u25cf\u25e6\u2192\u21d2\u2713\u2714\u2716\u2794\u27a2\u27a4\u2756\u276f\u258c\uf0b7"
)
# Bullet glyphs and list numbers ("1.", "2)", "(3)"). A number counts only with its "." or ")"
# and a space after it, so a year ("2019 - 2020 Engineer") or a grade ("3.5 CGPA") that opens a
# line is kept.
_BULLET = re.compile(rf"^(?:\s*(?:[{_BULLET_GLYPHS}]+|\(?\d{{1,2}}[.)](?=\s)))+\s*")
_BULLET_START = re.compile(rf"^\s*[{_BULLET_GLYPHS}]")
_URL_ONLY = re.compile(r"(?i)^(?:https?://|www\.)\S+$")
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_SEASON = r"(?:spring|summer|fall|autumn|winter)"
# 2021, Mar 2021, 12 Mar 2021, Mar'21, 03/2021, Summer 2021. "2018-19" is deliberately not read
# as a year and a month: Pakistani CVs write academic sessions that way.
_DATE = (
    rf"(?:(?:\d{{1,2}}\s+)?{_MONTH}\s*,?\s*(?:19|20)\d{{2}}"
    rf"|{_MONTH}\s*['’]\s?\d{{2}}"
    rf"|(?:0?[1-9]|1[0-2])\s*[/.]\s*(?:19|20)\d{{2}}"
    rf"|{_SEASON}\s+(?:19|20)\d{{2}}"
    rf"|(?:19|20)\d{{2}})"
)
_DATE_END = (
    r"present|current(?:ly)?|now|ongoing|till\s+(?:date|now)|to\s+date|date|"
    r"تاحال|حال|اب\s+تک|جاری"
)
_DATE_RANGE = re.compile(
    rf"(?<![\d/])(?P<start>{_DATE})\s*(?:-|–|—|to|until|through|till)\s*"
    rf"(?P<end>{_DATE}|{_DATE_END}|(?<=(?:19|20)\d{{2}}-)\d{{2}}|(?<=(?:19|20)\d{{2}}–)\d{{2}})"
    r"(?![\d/%])",
    re.IGNORECASE,
)
_SINGLE_DATE = re.compile(rf"(?<![\w/])(?:{_DATE})(?![\w/])", re.IGNORECASE)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_GRADE = re.compile(
    r"(?i)\b(?:cgpa|gpa|percentage|marks?)\s*[:=]?\s*"
    r"(\d+(?:\.\d+)?)(?:\s*/\s*(\d+(?:\.\d+)?))?"
)
_LETTER_GRADE = re.compile(r"(?i)\s*[\[(]?\s*[A-F][+-]?\s*(?:grade|gpa)\s*[\])]?\s*")
_SEGMENT = re.compile(r"\s*[|\u2022·;؛]\s*|\s+[—–]\s+|,\s+|\s*،\s*")


def clean_line(line: str) -> str:
    return _BULLET.sub("", line).strip(" \t,;:|-–—")


def segments(line: str) -> list[str]:
    return [part.strip(" \t,;:|-–—") for part in _SEGMENT.split(line) if part.strip(" \t,;:|-–—")]


def date_range(text: str) -> tuple[str, str] | None:
    match = _DATE_RANGE.search(text)
    if match:
        start, end = match.group("start").strip(), match.group("end").strip()
        if re.fullmatch(r"\d{2}", end) and re.fullmatch(r"(?:19|20)\d{2}", start):
            end = start[:2] + end  # an academic session, "2018-19"
        return start, end
    return None


def single_year(text: str) -> str | None:
    years = _YEAR.findall(text)
    return years[-1] if years else None


_EMPTY_BRACKETS = re.compile(r"[(\[]\s*[,;:|\-–—]?\s*[)\]]")


def strip_dates(text: str) -> str:
    """The text without its dates, and without the brackets and separators they leave behind."""
    text = _DATE_RANGE.sub(" ", text)
    text = _SINGLE_DATE.sub(" ", text)
    text = _EMPTY_BRACKETS.sub(" ", text)
    text = re.sub(r"\s*([|,;])(?:\s*[|,;])+", r"\1", text)
    text = re.sub(r"\s*\|\s*", " | ", text)
    return re.sub(r"\s+", " ", text).strip(" ,;:|-–—")


def first_date(text: str) -> str | None:
    """The first single date in the text ("Summer 2018", "03/2021", "2020"), for undated ranges."""
    match = _SINGLE_DATE.search(text)
    return match.group(0).strip() if match else None


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    kept: list[str] = []
    for value in values:
        key = re.sub(r"\s+", " ", value).strip().lower()
        if key and key not in seen:
            seen.add(key)
            kept.append(value.strip())
    return kept


def _blocks(
    lines: list[str],
    starts_new: Callable[[str, list[str]], bool],
    *,
    bullets_start_entries: bool = False,
) -> list[list[str]]:
    """Group lines into entry blocks, letting the section decide where a new entry begins."""
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        text = clean_line(line)
        if not text:
            continue
        # In most sections a bullet is part of the entry above it, even after clean_line
        # removed the marker. A certifications list is the exception: one bullet, one entry.
        is_bullet = bool(_BULLET_START.match(line.strip()))
        # A bulleted line carrying its own date range is an entry ("- Developer, X, 2020 - 2022").
        may_start = (
            bullets_start_entries
            or not is_bullet
            or (bool(date_range(text)) and not _reads_like_description(text))
        )
        if current and may_start and starts_new(text, current):
            blocks.append(current)
            current = []
        current.append(text)
    if current:
        blocks.append(current)
    return blocks


def _reads_like_description(text: str) -> bool:
    """A sentence about the work ("Led the team of engineers, 2021.") rather than an entry
    heading: it opens with an action verb or ends with a full stop."""
    return bool(_DESCRIPTION_START.search(text)) or text.rstrip().endswith(".")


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
    r"(?i:\b(?:b\.?\s?sc|b\.?\s?s\.?|bachelor(?:'s)?|m\.?\s?sc|m\.?\s?s\.?|master(?:'s)?|"
    r"ph\.?\s?d|doctor(?:ate)?|diploma|intermediate|f\.?\s?sc|f\.?\s?a|i\.?\s?com|ics|matric(?:ulation)?|"
    r"associate(?:'s)?\s+degree|b\.?\s?tech|m\.?\s?tech|mba|bba|bcs|mcs|llb|llm|bcom|b\.?\s?com|"
    r"mcom|m\.?\s?com|bfa|mfa|m\.?\s?phil|mbbs|bds|pharm\.?\s?d|dpt|hssc|ssc|"
    r"[ao][\s-]?levels?|b\.?e\.)\b)"
    # Short degrees that are also English words count only in capitals: "BE", "ME", "BA", "MA".
    r"|\b(?:BE|ME|BA|MA|MS|BS)\b"
    # Urdu: BS, BA, MS, MA, MPhil, PhD, FSc, FA, Matric, Intermediate, Bachelor, Master.
    r"|(?:بی\s?ایس|بی\s?اے|ایم\s?ایس|ایم\s?اے|ایم\s?فل|پی\s?ایچ\s?ڈی|ایف\s?ایس\s?سی|"
    r"ایف\s?اے|میٹرک|انٹرمیڈیٹ|بیچلر|ماسٹر|ڈپلومہ)"
)
_INSTITUTION = re.compile(
    r"\b(?:universit(?:y|ies)|colleges?|institutes?|schools?|academy|polytechnic|"
    r"technical university|campus)\b"
    r"|(?:یونیورسٹی|جامعہ|کالج|اسکول|سکول|انسٹی\s?ٹیوٹ|ادارہ|اکیڈمی)",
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
# The header row of an education table ("Degree Institution Year CGPA").
_TABLE_HEADER_WORDS = {
    "degree",
    "degrees",
    "qualification",
    "qualifications",
    "institution",
    "institute",
    "university",
    "board",
    "school",
    "college",
    "year",
    "years",
    "session",
    "passing",
    "cgpa",
    "gpa",
    "grade",
    "percentage",
    "marks",
    "result",
    "division",
    "obtained",
    "total",
    "program",
    "programme",
    "subject",
    "subjects",
    "major",
    "duration",
    "from",
    "to",
    "/",
    "&",
    "and",
}
# A bare grade at the end of a table row: "... 2022 3.71".
_TRAILING_GRADE = re.compile(r"(?<![\d./])([1-4]\.\d{1,2}|\d{2}(?:\.\d{1,2})?\s*%)\s*$")
_LINK_WORDS = re.compile(r"\s+(?:from|at)\s+", re.IGNORECASE)


def _is_table_header(text: str) -> bool:
    if any(character.isdigit() for character in text):
        return False
    words = re.findall(r"[A-Za-z/&]+", text.lower())
    return len(words) >= 2 and all(word in _TABLE_HEADER_WORDS for word in words)


def _institution_position(text: str) -> int | None:
    positions = [match.start() for match in [_INSTITUTION.search(text)] if match]
    for name in _INSTITUTION_NAMES:
        match = re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE)
        if match:
            positions.append(match.start())
    found = gazetteer.find_institution(text)
    if found:
        positions.append(found[0])
    return min(positions) if positions else None


def _has_institution(text: str) -> bool:
    return _institution_position(text) is not None


def _tidy(value: str | None) -> str | None:
    value = (value or "").strip(" ,;:|-–—")
    return value or None


def _degree_and_institution(text: str) -> tuple[str | None, str | None]:
    """Split one education entry into the degree and the institution.

    In order: an explicit "BS CS from GCU Lahore" / "MS at NUST"; separated segments
    ("BS Software Engineering — Mehran UET", "Matric (Science), Islamabad Model School"); a
    listed institution found by name inside an unseparated table row; and finally the position
    of an institution keyword.
    """
    text = strip_dates(_LETTER_GRADE.sub(" ", _GRADE.sub(" ", text)))
    text = _TRAILING_GRADE.sub("", text).strip(" ,;:|-–—")
    degree = _DEGREE.search(text)

    linked = _LINK_WORDS.split(text, maxsplit=1)
    if len(linked) == 2 and _DEGREE.search(linked[0]) and _has_institution(linked[1]):
        return _tidy(linked[0]), _tidy(linked[1])

    pieces = segments(text)
    if len(pieces) >= 2:
        degree_piece = next((piece for piece in pieces if _DEGREE.search(piece)), None)
        institution_piece = next(
            (piece for piece in pieces if piece != degree_piece and _has_institution(piece)), None
        )
        if degree_piece and institution_piece:
            start = _DEGREE.search(degree_piece).start()
            return _tidy(degree_piece[start:]), _tidy(institution_piece)

    found = gazetteer.find_institution(text)
    if degree and found and degree.start() < found[0]:
        # A table row: the degree, then a listed institution, then the year and grade.
        start, end, _canonical = found
        return _tidy(text[degree.start() : start]), _tidy(text[start:end])

    institution = _institution_position(text)
    if degree and institution is not None:
        if degree.start() < institution:
            return _tidy(text[degree.start() : institution]), _tidy(text[institution:])
        return _tidy(text[degree.start() :]), _tidy(text[: degree.start()])
    if degree:
        return _tidy(text[degree.start() :]), None
    if institution is not None:
        # The institution name may start before the keyword: "National University of ...".
        return None, _tidy(text)
    return None, None


def _field_of(degree: str | None) -> str | None:
    if not degree:
        return None
    for marker in (" in ", " of "):
        match = re.search(rf"\b{marker.strip()}\s+([A-Za-z][A-Za-z &/.-]{{2,60}})", degree)
        if match:
            return match.group(1).strip(" ,;:|-–—")
    return None


def _grade_value(text: str) -> str | None:
    match = _GRADE.search(text)
    if match:
        return f"{match.group(1)}/{match.group(2)}" if match.group(2) else match.group(1)
    letter = re.search(r"(?i)\b([A-F][+-]?)\s*(?:grade|gpa)\b", text)
    if letter:
        return letter.group(1).upper()
    return None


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
    return False


# "CGPA: 3.35/4.0", "Coursework: OOP, Circuits": details under a degree, not part of its name.
_EDUCATION_DETAIL = re.compile(
    r"(?i)^\W*(?:c?gpa|grade|marks|percentage|result|coursework|relevant\s+course(?:work|s)?|"
    r"courses|modules|subjects|thesis|dissertation|fyp|final\s+year\s+project|major|minor|"
    r"honou?rs|achievements?|activities|societies|awards?)\s*[:\-]"
)


def _education_header(block: list[str]) -> list[str]:
    """The lines of an education block before its first labelled detail line."""
    for index, line in enumerate(block):
        if index and _EDUCATION_DETAIL.match(line):
            return block[:index]
    return block


def parse_education(lines: list[str], document: Document | None = None) -> list[Education]:
    entries: list[Education] = []
    table = any(_is_table_header(clean_line(line)) for line in lines[:3])
    lines = [line for line in lines if not _is_table_header(clean_line(line))]
    for block in _blocks(lines, _education_starts, bullets_start_entries=True):
        text = _join(block)
        degree, institution = _degree_and_institution(_join(_education_header(block)))
        if not degree and not institution:
            continue
        dates = date_range(text)
        grade = _grade_value(text)
        if grade is None and table:
            trailing = _TRAILING_GRADE.search(text)
            grade = trailing.group(1).replace(" ", "") if trailing else None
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
    r"president|secretary|volunteer|tutor|generalist|executive|representative|agent|clerk|"
    r"cashier|nurse|doctor|physician|surgeon|pharmacist|dentist|instructor|professor|trainer|"
    r"advis[eo]r|auditor|banker|planner|strategist|producer|artist|photographer|chef|cook|"
    r"driver|operator|mechanic|electrician|inspector|controller|head|chief|partner|owner|"
    r"ceo|cto|cfo|coo|vp|buyer|merchandiser|apprentice|trainee|fellow|ambassador|mentor|"
    r"coach|counsel(?:l?or)?|lawyer|attorney|advocate|paralegal|journalist|reporter|"
    r"translator|interpreter|copywriter|illustrator|animator|receptionist|bookkeeper|"
    r"underwriter|actuary|economist|statistician|librarian|principal|demonstrator|"
    r"technologist|steward|superintendent|foreman|surveyor|draftsman|estimator|"
    r"physiotherapist|therapist|psychologist|veterinarian|pilot|captain|commander|"
    r"contractor|moderator|curator|evangelist)\b"
    # Urdu job titles, matched as substrings (Urdu words have no case and few inflections).
    r"|(?:انجینئر|ڈویلپر|ڈیولپر|منیجر|مینیجر|استاد|معلم|لیکچرر|پروفیسر|تجزیہ\s?کار|انٹرن|افسر|"
    r"اسسٹنٹ|کنسلٹنٹ|ڈیزائنر|اکاؤنٹنٹ|ڈاکٹر|نرس|کلرک|سپروائزر|ڈائریکٹر|کوآرڈینیٹر|ٹرینی)",
    re.IGNORECASE,
)
_ORG_AT = re.compile(r"\s+(?:at|@)\s+", re.IGNORECASE)
_DESCRIPTION_START = re.compile(
    r"(?i)^(?:built|developed|created|implemented|designed|led|managed|wrote|written|"
    r"contributed|applied|organized|organised|coordinated|studied|analy[sz]ed|maintained|"
    r"supported|delivered|improved|reduced|increased|collaborated|worked|responsible|"
    r"assisted|conducted|performed|tested|deployed|monitored|trained|presented|published|"
    r"researched|prepared|handled|provided|using|with)\b"
)
_ORG_HINT = re.compile(
    r"(?i)\b(?:society|lab|laboratory|corp|corporation|company|co\.|ltd|limited|inc|llc|"
    r"university|college|institute|foundation|agency|group|systems|solutions|technologies|"
    r"services|bank|hospital|school)\b"
)


def _looks_like_role(text: str) -> bool:
    """A short role line, not an email, phone, link, location or comma-separated skill list."""
    value = text.strip()
    if not value or "@" in value or _LINKLIKE.match(value) or re.search(r"\d{3,}", value):
        return False
    if not value[0].isupper() or value.endswith("."):
        return False
    if len(value.split()) > 6:
        return False
    if value.count(",") >= 1 and len(segments(value)) >= 3:
        return False
    return True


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
        candidate_line = strip_dates(line).strip(" ,;:|-–—") if date_range(line) else line
        if not candidate_line:
            continue
        candidate_title, candidate_org = _title_and_organization(candidate_line)
        if not candidate_title:
            continue
        # A role on the line after the organisation ("Chadar Society" / "Community Service")
        # has no title keyword but is still the title: it is short, complete and not a bullet.
        follows_organisation = (
            index > 0
            and _looks_like_role(candidate_line)
            and (
                bool(date_range(block[index - 1]))
                or bool(_ORG_HINT.search(block[index - 1]))
                or bool(_TITLE.search(block[index - 1]))
            )
        )
        if _TITLE.search(candidate_title) or follows_organisation:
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
        if _DESCRIPTION_START.search(line) or line.endswith("."):
            continue
        if len(segments(line)) >= 3 or re.search(r"@|https?://", line, re.IGNORECASE):
            continue
        if organization is None and len(line.split()) <= 10 and not _BULLET_START.match(line):
            organization = line.strip(" ,;:|-–—")

    if title is None and block and _TITLE.search(block[0]) and _looks_like_role(block[0]):
        title, organization = _title_and_organization(block[0])
    if title is None and block and date_range(block[0]):
        # "HR Generalist, Nestle Pakistan, 2019 - Present": a dated line of exactly a role and an
        # employer is an entry even when the role has no word the title list knows.
        pieces = segments(strip_dates(block[0]))
        if len(pieces) == 2 and all(_looks_like_role(piece) for piece in pieces):
            title, organization = pieces
    return title, organization


# A line that names a break rather than a job: "Career Break (caring for family), 2020 - 2021",
# "Sabbatical", "Maternity leave". Matched at the start of the line, so a description that
# mentions leave ("Covered maternity leave for the team lead") is not a break.
CAREER_BREAK = re.compile(
    r"(?i)^\W*(?:career\s+(?:break|gap|pause)|sabbatical|gap\s+year|time\s+off|"
    r"(?:parental|maternity|paternity|medical|sick|family|carer'?s?|caregiv\w*|compassionate|"
    r"personal|study)\s+(?:leave|break)|caregiving|caring\s+for\b|"
    r"full[- ]time\s+(?:parent|carer|caregiver|mother|father|mom|dad)|"
    r"stay[- ]at[- ]home\s+(?:parent|mother|father|mom|dad)|break\s+from\s+work|"
    r"planned\s+break|relocation\s+break)"
)


def is_career_break(text: str | None) -> bool:
    return bool(text) and bool(CAREER_BREAK.search(strip_dates(clean_line(text))))


def career_break_from(block: list[str], document: Document | None = None) -> CareerBreak:
    text = _join(block)
    entry = CareerBreak(stated=True, source_text=text[:300])
    dates = date_range(text)
    if dates:
        entry.start, entry.end = dates
    else:
        entry.start = first_date(text) or single_year(text)
    entry.page = _page_of(document, entry.source_text)
    return entry


def _experience_starts(text: str, block: list[str]) -> bool:
    if is_career_break(text) and not _reads_like_description(text):
        return True
    if block and is_career_break(block[0]) and date_range(text) and len(block) >= 2:
        return True
    block_has_date = any(date_range(line) for line in block)
    block_has_title = any(_TITLE.search(line) for line in block)
    if date_range(text):
        before = strip_dates(text).strip(" ,;:|-–—")
        if block_has_date or (block_has_title and before and len(block) >= 2):
            return True
    if (
        _TITLE.search(text)
        and block_has_date
        and block_has_title
        and not _reads_like_description(text)
    ):
        return True
    if _TITLE.search(text) and block_has_title and len(block) >= 2:
        return True
    # A compact one-line entry with a single date: "Mobile Intern | Folio3 | Summer 2018".
    if (
        _TITLE.search(text)
        and first_date(text)
        and len(segments(text)) >= 2
        and block_has_title
        and not _reads_like_description(text)
    ):
        return True
    return False


def _is_heading_line(line: str, title: str | None, organization: str | None) -> bool:
    """The entry's own heading ("Mobile Intern | Folio3 | Summer 2018", or a dates line), not a
    description line that happens to mention a date ("Deployed Mar 2021 - Jun 2021 release")."""
    if _reads_like_description(line):
        return False
    if date_range(line):
        return True
    return bool(title and title in line and (organization is None or organization in line))


def parse_experience(lines: list[str], document: Document | None = None) -> list[Experience]:
    return parse_experience_and_breaks(lines, document)[0]


def parse_experience_and_breaks(
    lines: list[str], document: Document | None = None
) -> tuple[list[Experience], list[CareerBreak]]:
    """The jobs of an experience section, and the breaks listed among them. A break is never a
    job: it is kept apart so that M4 cannot score it and M9 can check it is not held against
    the candidate."""
    entries: list[Experience] = []
    breaks: list[CareerBreak] = []
    for block in _blocks(lines, _experience_starts):
        if is_career_break(block[0]) and not _reads_like_description(block[0]):
            text = _join(block)
            if date_range(text) or first_date(text) or single_year(text):
                breaks.append(career_break_from(block, document))
            continue  # an undated "Career break" label says nothing a check could use
        text = _join(block)
        dates = date_range(text)
        title, organization = _title_and_organization_block(block)
        if not title:
            # "IOT Citadel June 2025 - Aug 2025" with bullets below: an employer and its dates
            # with no role written. The job is real; drop only the missing title, not the job.
            if not (dates and organization and date_range(block[0])):
                continue
        elif not _TITLE.search(title) and not dates:
            continue
        description_lines = [
            line
            for line in block
            if line not in {title, organization} and not _is_heading_line(line, title, organization)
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
            entry.end = first_date(text) or single_year(text)
        entry.page = _page_of(document, entry.source_text)
        entries.append(entry)
    return _dedupe_experience(entries), breaks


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


# "InvoiceBot: Telegram bot that reads invoices" - a short name, then its description inline.
_PROJECT_INLINE = re.compile(r"^[A-Z0-9][\w.+#'’-]*(?:\s[\w.+#'’-]+){0,4}\s*(?::|\s[–—-])\s+\S")


def _project_starts(text: str, block: list[str]) -> bool:
    if _TECH_LABEL.search(text) or _BULLET_START.match(text) or _URL_ONLY.match(text):
        return False
    if not text or text[0].islower():
        return False
    if block and _TECH_LABEL.search(block[-1]):
        return True
    # A dated line or "Ongoing" is a new project even when the title is long.
    if date_range(text) or re.search(r"(?i)\b(?:ongoing|present|current)\b", text):
        return True
    if block and _PROJECT_INLINE.match(text) and _PROJECT_INLINE.match(block[0]):
        return True
    if len(text.split()) > 12:
        return False
    # A short, complete line after at least one description line is a new title.
    if len(block) >= 2 and len(text.split()) <= 10:
        return True
    return False


_PROJECT_LABEL = re.compile(
    r"(?i)^(?:fyp|fydp|final\s+year\s+(?:project|design\s+project)|project|capstone)\s*[:\-]\s*"
)
_PROJECT_STATUS = re.compile(r"(?i)\s*\b(?:ongoing|present|current)\b\s*$")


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
        head = strip_dates(_PROJECT_STATUS.sub("", prose[0])).strip(" ,;:|-–—")
        head = _PROJECT_LABEL.sub("", head)
        parts = re.split(r"\s*[—–]\s+|\s+-\s+|\s*:\s+", head, maxsplit=1)
        name = parts[0].strip(" ,;:|-–—")
        inline = parts[1].strip() if len(parts) > 1 else ""
        description = " ".join([inline, *prose[1:]]).strip()
        description = strip_dates(description).strip(" ,;:|-–—")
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
_SKILL_SPLIT = re.compile(
    r"\s*[,;|\u2022·\u25aa\u25ab\u25a0\u25b8\u25ba\u25c6\u25cb\u25cf\u25e6\u2713\u2714"
    r"\u27a2\u27a4\u2756\u276f\u060c\u061b]\s*"
)
_SKILL_LABEL = re.compile(
    r"(?i)^(?:technical\s+)?skills?\s*[:\-]\s*|"
    r"^(?:programming(?:\s+languages?)?|languages?|frameworks?|libraries|tools|databases|platforms|cloud|"
    r"methodologies|soft\s+skills|development|technologies|tech\s+stack|core\s+competencies)\s*[:\-]\s*"
)
_SKILL_CATEGORY = re.compile(
    r"(?i)^(?:technical\s+skills?|skills?|programming(?:\s+languages?)?|languages?|"
    r"frameworks?|libraries|tools|databases?(?:\s*&\s*backend)?|platforms|cloud|"
    r"methodologies|soft\s+skills|development|technologies|tech\s+stack|"
    r"core\s+competencies|ai\s*&\s*machine\s+learning|data\s+analytics\s*&\s*visualization|"
    r"developer\s+tools|areas?\s+of\s+expertise|systems?|os|operating\s+systems?)\s*:?\s*$"
)
# "Framework & Development" and "AI & Machine Learning" are section headings, not skills.
_SKILL_GROUP_LABEL = re.compile(
    r"(?i)^[A-Za-z][A-Za-z0-9 /&+.'-]{0,40}\s*&\s*"
    r"(?:development|learning|visualization|analytics|engineering|backend|frontend|"
    r"tools|technologies|platforms|databases?|science|design)\s*$"
)
# A URL, a domain with a path, or a link label is never a skill. File-like names such as
# Node.js are excluded by keeping the common web TLDs only.
_SKILL_LINK_VALUE = re.compile(
    r"(?i)(?:https?://|www\.|^//)|"
    r"(?:^|[\s(])(?:[^\s/]+\.)+(?:com|org|io|edu|gov|pk|ai|co|dev|app|xyz|ly|me|info|biz)"
    r"(?:/|$|\s)|"
    r"^\d{2,5}/\S+$"
)
_SKILL_LINK_LABEL = re.compile(r"(?i)^(?:links?|click\s+here(?:\s+for.*)?|here)$")


def _strip_skill_label(text: str) -> str:
    """Remove a category label before the colon, whatever its length or ampersands."""
    if ":" in text:
        prefix, _, rest = text.partition(":")
        if rest.strip() and len(prefix.split()) <= 6 and not any(c.isdigit() for c in prefix):
            text = rest
    return _SKILL_LABEL.sub("", text)


def clean_skill_values(values: list[str]) -> list[str]:
    """Flatten category labels and split multi-value strings, keeping real skills only."""
    cleaned: list[str] = []
    for value in values:
        text = _strip_skill_label(value.strip())
        for part in _SKILL_SPLIT.split(text):
            part = part.strip(" .;:-–—")
            if not part or len(part) > 60 or _YEAR.search(part):
                continue
            if _SKILL_CATEGORY.match(part) or _SKILL_GROUP_LABEL.match(part):
                continue
            if _SKILL_LINK_VALUE.search(part) or _SKILL_LINK_LABEL.match(part):
                continue
            if len(part.split()) > 6:
                continue
            cleaned.append(part)
    return _dedupe(cleaned)[:100]


# A known category label in the middle of a line: "System: Linux, Windows Languages: Python".
# Only listed labels split a line, so an unknown capitalised word stays a skill.
_INLINE_SKILL_LABEL = re.compile(
    r"(?i)(?<=\S)\s+(?=(?:programming\s+languages?|operating\s+systems?|soft\s+skills|"
    r"tech\s+stack|developer\s+tools|languages?|frameworks?|libraries|tools|databases?|"
    r"platforms|cloud|devops|systems?|os|technologies|methodologies)\s*:)"
)


def _split_inline_labels(text: str) -> list[str]:
    """Split before each listed label that follows an earlier label on the same line, so a
    line that only starts with "Operating Systems:" is left whole."""
    pieces, start = [], 0
    for match in _INLINE_SKILL_LABEL.finditer(text):
        if ":" in text[start : match.start()]:
            pieces.append(text[start : match.start()])
            start = match.end()
    pieces.append(text[start:])
    return pieces


def parse_skills(lines: list[str]) -> list[str]:
    values: list[str] = []
    for line in lines:
        for piece in _split_inline_labels(clean_line(line)):
            text = _strip_skill_label(piece)
            values.extend(part for part in _SKILL_SPLIT.split(text) if part)
    return clean_skill_values(values)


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


_PUB_NUMBER = re.compile(r"^\s*(?:\[\s*\d+\s*\]|\(\s*\d+\s*\)|\d+\.)\s*")
_PUB_NUMBER_START = re.compile(r"^\s*(?:\[\s*\d+\s*\]|\(\s*\d+\s*\))")
# "S. Iqbal, A. Khan." / "Iqbal S, Khan A." / "S. Iqbal and A. Khan." before the title.
_AUTHOR = r"(?:[A-Z]\.\s?(?:[A-Z]\.\s?)*[A-Z][\w'’-]+|[A-Z][\w'’-]+,?\s(?:[A-Z]\.?\s?){1,3})"
_AUTHORS = re.compile(
    rf"^(?:{_AUTHOR})(?:\s*(?:,|and|&)\s*(?:{_AUTHOR}))*\s*(?:,?\s*et\s+al\.?)?\s*[.:]\s+"
    r"(?=[A-Z0-9\"“])"
)


def _publication_title(text: str) -> str:
    text = _PUB_NUMBER.sub("", text)
    return _AUTHORS.sub("", text, count=1)


def parse_publications(lines: list[str], document: Document | None = None) -> list[Publication]:
    entries: list[Publication] = []
    # "[1] ..." numbering marks each entry, whatever the line after it holds.
    numbered = sum(bool(_PUB_NUMBER_START.match(line)) for line in lines) >= 2
    if numbered:
        blocks: list[list[str]] = []
        for line in lines:
            text = line.strip()
            if not text:
                continue
            if _PUB_NUMBER_START.match(text) or not blocks:
                blocks.append([text])
            else:
                blocks[-1].append(text)
    else:
        blocks = _blocks(lines, _publication_starts, bullets_start_entries=True)
    for block in blocks:
        block = [line for line in block if not _IDENTIFIER_ONLY.match(clean_line(line))] or block
        text = _publication_title(clean_line(_join(block)))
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
        # "Title. Venue, 2021." with a venue the keyword list does not know: the title is the
        # first sentence when what follows it is short.
        if not venue and ". " in title:
            head, _, tail = title.partition(". ")
            if len(head.split()) >= 3 and len(tail.split()) <= 8:
                title, venue = head, tail.strip(" ,;:.") or None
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
_CERT_TAG = re.compile(
    r"(?i)\s*[\[(]\s*(?:certificate|certification|cert|credential|verify|verified|link|view|"
    r"credly|accredible|badge|coursera|udemy|edx|linkedin\s+learning)\s*[\])]\s*"
)
# The level is part of the certificate's name: "AWS Certified Developer - Associate".
_CERT_LEVEL = re.compile(
    r"(?i)\s+[-–—]\s+(associate|professional|specialty|foundational|practitioner|expert|"
    r"fundamentals|advanced|intermediate|beginner|level\s+\w+|part\s+\w+)\b"
)
_ISSUED = re.compile(r"(?i)^(.*?)(?:,\s*)?\b(?:issued|earned|awarded|completed|valid)\b.*$")


def _clean_cert_text(value: str | None) -> str | None:
    if not value:
        return None
    value = _CERT_TAG.sub(" ", value)
    value = re.sub(r"\s+", " ", value).strip(" ,;:|-–—")
    return value or None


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
    # After an "issuer, date" line, an undated line is the next certificate's name, even when
    # it names a vendor ("Google Cloud Professional Cloud Architect").
    if (
        len(block) >= 2
        and (single_year(block[-1]) or _ISSUED.match(block[-1]))
        and not single_year(text)
    ):
        return True
    # A year or issuer line with no certificate word continues the certificate above it.
    if single_year(text) and not _CERT_WORD.search(text):
        return False
    if _ISSUED.match(text) or re.search(
        r"(?i)\s(?:on|via)\s+(?:coursera|udemy|edx|linkedin)", text
    ):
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
    # "Associate Android Developer, Google, 2020": a one-line entry is its own name line.
    for line in block:
        if not (_CREDENTIAL_ID.search(line) or _URL_ONLY.match(line)):
            return line
    return None


def parse_certifications(lines: list[str], document: Document | None = None) -> list[Certification]:
    entries: list[Certification] = []
    for block in _blocks(lines, _certification_starts, bullets_start_entries=True):
        name_line = _certification_name_line(block)
        if not name_line:
            continue
        name_text = _CERT_TAG.sub(" ", name_line).strip()
        level = _CERT_LEVEL.search(name_text)
        protected = name_text
        if level:
            protected = (
                name_text[: level.start()] + " \x00" + level.group(1) + name_text[level.end() :]
            )
        parts = re.split(r"\s+(?:by|from)\s+|\s*[—–]\s+|\s+-\s+|,\s*", protected, maxsplit=1)
        name = parts[0].replace("\x00", "- ").strip(" ,;:|-–—")
        issuer = parts[1].replace("\x00", "- ").strip(" ,;:|-–—") if len(parts) > 1 else None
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
            issued = _ISSUED.match(line)
            value = issued.group(1) if issued else line
            # "DeepLearning.AI on Coursera": the issuer, and the platform it was taken on.
            value = re.split(r"(?i)\s+(?:on|via|through)\s+", value, maxsplit=1)[0]
            issuer = strip_dates(value).strip(" ,;:|-–—") or None
        if not issuer:
            match = _ISSUER.search(name_line)
            issuer = match.group(0) if match else None
        joined = _join(block)
        credential_id = next((value for line in block if (value := _credential_value(line))), None)
        entry = Certification(
            name=_clean_cert_text(name)[:300] if _clean_cert_text(name) else None,
            issuer=_clean_cert_text(issuer),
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


def strong_lines(document: Document | None) -> set[str]:
    """Texts of the lines set in bold or clearly larger type than the body: heading candidates.

    The body size is the most common size weighted by text length, so a CV whose every line is
    bold (some templates) marks nothing as strong through boldness alone.
    """
    if document is None or not document.lines:
        return set()
    weight: dict[float, int] = {}
    bold_chars = 0
    total = 0
    for line in document.lines:
        size = round(getattr(line, "max_size", 0) or line.size, 1)
        weight[size] = weight.get(size, 0) + len(line.text)
        total += len(line.text)
        bold_chars += len(line.text) if getattr(line, "bold", False) else 0
    body = max(weight, key=weight.get) if weight else 0.0
    mostly_bold = bool(total) and bold_chars / total > 0.6
    strong: set[str] = set()
    for line in document.lines:
        size = getattr(line, "max_size", 0) or line.size
        if size >= body + 1.0 or (getattr(line, "bold", False) and not mostly_bold):
            strong.add(line.text.strip())
    return strong


# ---------- whole profile ----------
def parse_rules(text: str, document: Document | None = None) -> Profile:
    """Build a profile from headings and entries alone. Links are added by the caller."""
    layout = document.lines if document is not None else None
    typographic_name = name_by_typography(layout) if layout else None
    header, sections = split_sections(text, strong_lines(document), typographic_name)
    profile = Profile(
        name=find_name("\n".join(header) if header else text, layout=layout),
        email=find_email(text),
        phone=find_phone(text),
        location=find_location(text, header if header else None),
    )
    if "summary" in sections:
        profile.summary = " ".join(clean_line(line) for line in sections["summary"])[:1000]
    if "education" in sections:
        profile.education = parse_education(sections["education"], document)
    if "experience" in sections:
        profile.experience, profile.career_breaks = parse_experience_and_breaks(
            sections["experience"], document
        )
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
    for key, lines in sections.items():
        if key.startswith("extra:"):
            kept = [clean_line(line) for line in lines if clean_line(line)]
            title = key.split(":", 1)[1].strip() or "Other"
            if is_career_break(title):
                # A section of its own ("CAREER BREAK"): its dated lines are breaks.
                for block in _blocks(lines, lambda text, _block: bool(date_range(text))):
                    if date_range(_join(block)) or first_date(_join(block)):
                        profile.career_breaks.append(career_break_from(block, document))
                continue
            if kept:
                profile.extra_sections[title.title() if title.isupper() else title] = kept[:60]
    for field_name in ("education", "experience", "projects", "publications", "certifications"):
        for entry in getattr(profile, field_name):
            entry.origin = "rules"

    if not sections:
        # A CV without headings: read the whole text, but only the checks that still work.
        body = [clean_line(line) for line in text.splitlines() if line.strip()]
        profile.education = parse_education(body, document)
        profile.experience, profile.career_breaks = parse_experience_and_breaks(body, document)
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
        if _LINKLIKE.match(text) or re.search(r"(?i)(?:https?://|www\.|linkedin|github)", text):
            continue
        if re.fullmatch(r"(?i)(?:curriculum\s+vitae|resume|résumé|cv|contact|profile)", text):
            continue
        # A degree, a job line or a comma-separated skill list is not a headline.
        if _DEGREE.search(text) or _institution_position(text) is not None:
            continue
        if text.count(",") >= 2:
            continue
        if len(text) <= 120 and 1 <= len(text.split()) <= 15:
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
