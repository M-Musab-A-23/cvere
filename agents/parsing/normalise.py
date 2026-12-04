"""Normalised values the later modules compute with, added beside the values as written.

The CV's own words stay untouched ("Sept'14", "JS", "NUST SEECS"): recruiters see them and the
candidate's data export returns them. Next to them the program stores one comparable form:

* dates as ISO "YYYY-MM" or "YYYY" with an `is_current` flag, so M5's timeline checks and M9's
  experience features do not each re-read "Summer 2018" or "till date" their own way;
* institutions under one canonical name, so M9's institution proxy and the counterfactual
  institution swap see "NUST", "NUST SEECS" and the full name as one place;
* skills under one canonical spelling ("JS", "javascript" and "JavaScript" are one skill), so a
  rubric skill matches whichever spelling the candidate used.

Every mapping is a finite, auditable table. A value the tables do not know is kept as written,
never guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import gazetteer
from .schema import CareerBreak, Profile
from .sections import is_career_break

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_ONGOING = re.compile(
    r"(?i)^\W*(?:present|current(?:ly)?|now|ongoing|to\s+date|till\s+(?:date|now)|date|today|"
    r"continuing|in\s+progress|expected|تاحال|حال|اب\s+تک|جاری)\W*$"
)
_EXPECTED = re.compile(r"(?i)\b(?:expected|exp\.?|anticipated)\b")
_FULL_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_NUMERIC = re.compile(r"(?<!\d)(0?[1-9]|1[0-2])\s*[/.\-]\s*((?:19|20)\d{2})(?!\d)")
_SHORT_YEAR = re.compile(r"(?i)\b([a-z]{3,9})\.?\s*['’]\s?(\d{2})\b")


@dataclass(frozen=True)
class NormalDate:
    iso: str | None  # "2021-03" or "2021"; None for an ongoing end
    current: bool = False


def _century(two_digits: str) -> int:
    """'14 -> 2014, '98 -> 1998. A CV has no dates more than ~75 years old or in the far future."""
    value = int(two_digits)
    return 2000 + value if value <= 50 else 1900 + value


def normalise_date(raw: str | None) -> NormalDate | None:
    """One CV date in ISO form, or None when no date can be read from it."""
    if not raw or not raw.strip():
        return None
    value = raw.strip()
    if _ONGOING.match(value):
        return NormalDate(None, current=True)
    if match := _NUMERIC.search(value):
        return NormalDate(f"{match.group(2)}-{int(match.group(1)):02d}")
    if match := _SHORT_YEAR.search(value):
        month = _MONTHS.get(match.group(1).lower())
        if month:
            return NormalDate(f"{_century(match.group(2))}-{month:02d}")
    year = _FULL_YEAR.search(value)
    if not year:
        return None
    for word in re.findall(r"[A-Za-z]+", value):
        month = _MONTHS.get(word.lower())
        if month:
            return NormalDate(f"{year.group(1)}-{month:02d}")
    # A season or a bare year: the year is all that is certain.
    return NormalDate(year.group(1))


# ---------- skills ----------
# canonical -> aliases (compared lowercased, with spaces, dots and hyphens ignored).
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "JavaScript": ("js", "javascript", "java script", "ecmascript", "es6"),
    "TypeScript": ("ts", "typescript"),
    "Python": ("python", "python3", "py"),
    "Java": ("java",),
    "C++": ("c++", "cpp", "cplusplus"),
    "C#": ("c#", "csharp", "c sharp"),
    "C": ("c", "c language"),
    "Go": ("go", "golang"),
    "Rust": ("rust",),
    "Kotlin": ("kotlin",),
    "Swift": ("swift",),
    "PHP": ("php",),
    "Ruby": ("ruby",),
    "R": ("r", "r language", "rstudio"),
    "MATLAB": ("matlab",),
    "Dart": ("dart",),
    "Scala": ("scala",),
    "SQL": ("sql",),
    "HTML": ("html", "html5"),
    "CSS": ("css", "css3"),
    "React": ("react", "reactjs", "react js", "react.js"),
    "React Native": ("react native", "reactnative"),
    "Next.js": ("next", "nextjs", "next js", "next.js"),
    "Vue.js": ("vue", "vuejs", "vue js", "vue.js"),
    "Angular": ("angular", "angularjs", "angular js"),
    "Node.js": ("node", "nodejs", "node js", "node.js"),
    "Express": ("express", "expressjs", "express js", "express.js"),
    "NestJS": ("nest", "nestjs", "nest js"),
    "Django": ("django",),
    "Flask": ("flask",),
    "FastAPI": ("fastapi", "fast api"),
    "Spring Boot": ("spring boot", "springboot"),
    "Laravel": ("laravel",),
    ".NET": ("net", "dotnet", "dot net", "asp.net", "aspnet", "asp net", "net core"),
    "Flutter": ("flutter",),
    "TensorFlow": ("tensorflow", "tf", "tensor flow"),
    "PyTorch": ("pytorch", "torch"),
    "Keras": ("keras",),
    "scikit-learn": ("scikit learn", "scikitlearn", "sklearn", "scikit"),
    "pandas": ("pandas",),
    "NumPy": ("numpy",),
    "OpenCV": ("opencv", "open cv"),
    "Hugging Face Transformers": ("transformers", "huggingface transformers", "hugging face"),
    "LangChain": ("langchain", "lang chain"),
    "Machine Learning": ("ml", "machine learning"),
    "Deep Learning": ("dl", "deep learning"),
    "Natural Language Processing": ("nlp", "natural language processing"),
    "Computer Vision": ("cv", "computer vision"),
    "Large Language Models": ("llm", "llms", "large language models"),
    "PostgreSQL": ("postgres", "postgresql", "postgre sql", "psql"),
    "MySQL": ("mysql", "my sql"),
    "MongoDB": ("mongo", "mongodb", "mongo db"),
    "SQLite": ("sqlite",),
    "Redis": ("redis",),
    "Firebase": ("firebase",),
    "Elasticsearch": ("elasticsearch", "elastic search", "elk"),
    "Microsoft SQL Server": ("mssql", "ms sql", "sql server", "microsoft sql server"),
    "Oracle Database": ("oracle db", "oracle database", "oracle sql"),
    "Docker": ("docker",),
    "Kubernetes": ("k8s", "kubernetes", "kube"),
    "Terraform": ("terraform",),
    "Ansible": ("ansible",),
    "Jenkins": ("jenkins",),
    "GitHub Actions": ("github actions", "gh actions"),
    "CI/CD": ("ci cd", "cicd", "ci/cd", "continuous integration"),
    "Git": ("git",),
    "Linux": ("linux",),
    "Amazon Web Services": ("aws", "amazon web services"),
    "Google Cloud": ("gcp", "google cloud", "google cloud platform"),
    "Microsoft Azure": ("azure", "microsoft azure", "ms azure"),
    "REST APIs": ("rest", "rest api", "rest apis", "restful", "restful api", "restful apis"),
    "GraphQL": ("graphql", "graph ql"),
    "Power BI": ("powerbi", "power bi", "ms power bi"),
    "Tableau": ("tableau",),
    "Microsoft Excel": ("excel", "ms excel", "microsoft excel", "advanced excel"),
    "Figma": ("figma",),
    "Adobe Photoshop": ("photoshop", "adobe photoshop", "ps"),
    "Adobe Illustrator": ("illustrator", "adobe illustrator", "ai illustrator"),
    "Jira": ("jira",),
    "Agile": ("agile", "agile methodology", "agile methodologies"),
    "Scrum": ("scrum",),
    "Object-Oriented Programming": ("oop", "oops", "object oriented programming"),
    "Data Structures and Algorithms": ("dsa", "data structures", "data structures and algorithms"),
    "WordPress": ("wordpress", "word press", "wp"),
    "Selenium": ("selenium",),
    "Postman": ("postman",),
    "RabbitMQ": ("rabbitmq", "rabbit mq"),
    "Kafka": ("kafka", "apache kafka"),
    "Spark": ("spark", "apache spark", "pyspark"),
    "Hadoop": ("hadoop", "apache hadoop"),
}


def _skill_key(value: str) -> str:
    value = value.strip().lower()
    if value in {"c++", "c#", "ci/cd"}:
        return value
    return re.sub(r"[\s.\-_/]+", " ", value).strip()


_SKILL_KEYS: dict[str, str] = {}
for _canonical, _aliases in SKILL_ALIASES.items():
    _SKILL_KEYS[_skill_key(_canonical)] = _canonical
    for _alias in _aliases:
        _SKILL_KEYS[_skill_key(_alias)] = _canonical
# Short aliases that are ordinary words or initials when written in lower case. They count only
# in the candidate's capitals: "CV" in a skills list is Computer Vision, "cv" is not a skill.
_CAPITALS_ONLY = {"cv", "ml", "dl", "ps", "ts", "tf", "r", "c", "wp", "rest", "net", "elk"}


def canonical_skill(value: str | None) -> str | None:
    """The canonical spelling of a listed skill, or None when the table does not know it."""
    if not value or not value.strip():
        return None
    written = value.strip()
    key = _skill_key(written)
    if key in _CAPITALS_ONLY and not written.lstrip(".").isupper():
        return None
    return _SKILL_KEYS.get(key)


def normalise_skills(skills: list[str]) -> list[str]:
    """Canonical skill names in the order written; unknown skills kept as written, once each."""
    seen: set[str] = set()
    result: list[str] = []
    for skill in skills:
        value = (canonical_skill(skill) or skill or "").strip()
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            result.append(value)
    return result


# ---------- whole profile ----------
def _dates(entry) -> None:
    start = normalise_date(entry.start)
    end = normalise_date(entry.end)
    entry.start_iso = start.iso if start else None
    entry.end_iso = end.iso if end else None
    if end is not None:
        entry.is_current = end.current or bool(entry.end and _EXPECTED.search(entry.end))
    elif start is not None:
        entry.is_current = None  # a start with no end: unknown, not "current"
    else:
        entry.is_current = None
    if entry.start_iso and entry.end_iso and entry.end_iso[:4] < entry.start_iso[:4]:
        # Keep the written dates; drop only the normalised pair, so no later module computes a
        # negative duration from a parse slip. M5 still sees the raw dates and judges them.
        entry.start_iso = entry.end_iso = None


# ---------- career breaks ----------
# A gap shorter than this between two entries is the ordinary time between jobs, not a break.
MIN_BREAK_MONTHS = 6


def _month(iso: str | None, *, end: bool) -> int | None:
    """Months since year 0 of an ISO date. A bare year counts as January for a start and
    December for an end, so an inferred gap is never longer than the dates allow."""
    if not iso:
        return None
    year, _, month = iso.partition("-")
    if not year.isdigit():
        return None
    if month.isdigit():
        return int(year) * 12 + int(month) - 1
    return int(year) * 12 + (11 if end else 0)


def _iso_of(month: int) -> str:
    return f"{month // 12}-{month % 12 + 1:02d}"


def _interval(start_iso, end_iso, is_current) -> tuple[int, int] | None:
    start = _month(start_iso, end=False)
    end = _month(end_iso, end=True)
    if start is None and end is None:
        return None
    if start is None:
        start = end
    if end is None:
        # Ongoing, or a start with no end: it covers at least its start. An ongoing entry
        # covers everything after it, which the caller expresses with a far end.
        end = 10**6 if is_current else start
    return (start, end) if end >= start else None


def _stated_breaks(profile: Profile) -> None:
    """Move a break the model listed as a job ("Career Break", "Maternity leave") out of the
    experience list, so it is never scored as work."""
    kept = []
    for job in profile.experience:
        if is_career_break(job.title):
            profile.career_breaks.append(
                CareerBreak(
                    start=job.start,
                    end=job.end,
                    stated=True,
                    source_text=job.source_text or job.title,
                    page=job.page,
                )
            )
        else:
            kept.append(job)
    profile.experience = kept


def career_breaks(profile: Profile) -> list[CareerBreak]:
    """The stated breaks with their ISO dates, plus the gaps of MIN_BREAK_MONTHS or more
    between the entries the CV dates (jobs, studies and stated breaks), in time order. Only gaps
    between two dated entries are inferred: the time after the last entry is not a break."""
    stated = []
    seen: set[tuple] = set()
    for entry in profile.career_breaks:
        if not entry.stated:
            continue
        start, end = normalise_date(entry.start), normalise_date(entry.end)
        entry.start_iso = start.iso if start else None
        entry.end_iso = end.iso if end and not end.current else None
        span = _interval(entry.start_iso, entry.end_iso, bool(end and end.current))
        entry.months = span[1] - span[0] + 1 if span and span[1] < 10**6 else None
        key = (entry.start_iso, entry.end_iso) if entry.start_iso else (entry.source_text,)
        if key in seen:
            continue  # the rules and the model both listed it
        seen.add(key)
        stated.append(entry)

    covered = []
    for entry in [*profile.education, *profile.experience]:
        span = _interval(entry.start_iso, entry.end_iso, bool(entry.is_current))
        if span:
            covered.append(span)
    for entry in stated:
        span = _interval(entry.start_iso, entry.end_iso, False)
        if span:
            covered.append(span)
    covered.sort()
    inferred = []
    reach = None
    for start, end in covered:
        if reach is not None and start - reach - 1 >= MIN_BREAK_MONTHS:
            inferred.append(
                CareerBreak(
                    start_iso=_iso_of(reach + 1),
                    end_iso=_iso_of(start - 1),
                    months=start - reach - 1,
                    stated=False,
                )
            )
        reach = end if reach is None else max(reach, end)
    return sorted(
        [*stated, *inferred], key=lambda b: (b.start_iso or b.end_iso or "", not b.stated)
    )


def normalise_profile(profile: Profile) -> Profile:
    """Fill the program-owned normalised fields in place. Idempotent."""
    _stated_breaks(profile)
    for entry in profile.education:
        _dates(entry)
        entry.institution_canonical = gazetteer.canonical_institution(entry.institution)
    for entry in profile.experience:
        _dates(entry)
    for certification in profile.certifications:
        when = normalise_date(certification.date)
        certification.date_iso = when.iso if when else None
    profile.skills_normalised = normalise_skills(profile.skills)
    profile.career_breaks = career_breaks(profile)
    return profile
