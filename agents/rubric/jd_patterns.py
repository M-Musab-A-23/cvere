"""Shared deterministic regex patterns and structural extractors for job descriptions."""

from __future__ import annotations

import re

YEARS_PATTERNS = [
    re.compile(r"(?:at\s+least|minimum|min\.?)\s+(\d+)\s*(?:\+)?\s*(?:years?|yrs?)", re.I),
    re.compile(r"(\d+)\s*(?:to|-)\s*(\d+)\s*(?:years?|yrs?)", re.I),
    re.compile(r"(\d+)\s*\+?\s*(?:years?|yrs?)(?:\s+of)?(?:\s+experience)?", re.I),
]

DEGREE_PATTERNS = [
    (re.compile(r"\b(ph\.?d|doctorate|doctoral)\b", re.I), "PhD"),
    (re.compile(r"\b(master['’]?s|m\.?s\.?|m\.?sc|mba)\b", re.I), "Master's"),
    (re.compile(r"\b(bachelor['’]?s|b\.?s\.?|b\.?sc|b\.?a|undergraduate)\b", re.I), "Bachelor's"),
    (re.compile(r"\b(associate['’]?s\s+degree)\b", re.I), "Associate's"),
    (re.compile(r"\b(high\s+school\s+diploma|ged)\b", re.I), "High School"),
]

SENIORITY_PATTERNS = [
    (re.compile(r"\b(intern|internship|co-op|apprentice)\b", re.I), "intern"),
    (re.compile(r"\b(junior|jr\.?|associate|entry[-\s]?level)\b", re.I), "entry"),
    (re.compile(r"\b(senior|sr\.?|staff)\b", re.I), "senior"),
    (re.compile(r"\b(principal|distinguished|fellow)\b", re.I), "principal"),
    (re.compile(r"\b(lead|tech\s+lead|team\s+lead)\b", re.I), "lead"),
    (re.compile(r"\b(manager|director|head\s+of|vp|vice\s+president|chief)\b", re.I), "executive"),
    (re.compile(r"\b(professor|lecturer|faculty|postdoc|instructor)\b", re.I), "academic"),
]

SECTION_HEADERS = [
    (
        "responsibilities",
        re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:responsibilities|what\s+you(?:'ll|\s+will)\s+(?:do|work\s+on)|the\s+role|(?:core\s+)?duties|key\s+tasks|accountabilities)[:\s]*",
            re.I,
        ),
    ),
    (
        "minimum_qualifications",
        re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:minimum\s+qualifications|basic\s+qualifications|minimum\s+requirements|required\s+background|mandatory\s+credentials|qualifications|requirements|what\s+you(?:'ll|\s+need)\s+to\s+have|what\s+you(?:'ll|\s+will)\s+bring|must[-\s]?haves?|who\s+you\s+are|required\s+skills)[:\s]*",
            re.I,
        ),
    ),
    (
        "preferred_qualifications",
        re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:preferred\s+qualifications|preferred\s+experience|preferred\s+skills|desirable(?:\s+qualifications)?|nice\s+to\s+have|bonus\s+points?|plus(?:es)?|even\s+better\s+if|additional\s+assets|additional\s+qualifications)[:\s]*",
            re.I,
        ),
    ),
]

_INLINE_PREFERRED_RE = re.compile(
    r"\b(?:(?:is|are)\s+(?:strongly\s+|highly\s+)?preferred|(?:is|are)\s+a\s+(?:strong\s+|big\s+)?plus|"
    r"nice\s+to\s+have|desirable|optional)\b",
    re.I,
)


def is_preferred_item(text: str) -> bool:
    """Return True if a requirement line explicitly marks itself as preferred/optional."""
    return bool(_INLINE_PREFERRED_RE.search(text))


CERTIFICATION_PATTERNS = [
    re.compile(r"\b(aws\s+certified\s+[a-z\s]+|aws\s+certified)\b", re.I),
    re.compile(r"\b(gcp\s+certified|google\s+cloud\s+certified)\b", re.I),
    re.compile(r"\b(azure\s+solutions?\s+architect|azure\s+certified)\b", re.I),
    re.compile(r"\b(cissp|cism|ceh|comptia\s+security\+?)\b", re.I),
    re.compile(r"\b(pmp|prince2|scrum\s+master|csm)\b", re.I),
    re.compile(r"\b(kubernetes\s+certified\s+[a-z]+|cka|ckad)\b", re.I),
    re.compile(r"\b(pe\s+license|professional\s+engineer)\b", re.I),
    re.compile(r"\b(cpa|chartered\s+accountant)\b", re.I),
]

_COMPETENCY_PATTERN = re.compile(
    r"\b(Python|Java|JavaScript|TypeScript|C\+\+|C#|Rust|Go|Golang|SQL|PostgreSQL|MySQL|MongoDB|Redis|"
    r"FastAPI|Django|Flask|React|Angular|Vue|Node\.js|Express|Docker|Kubernetes|Terraform|Ansible|AWS|GCP|"
    r"Azure|CI/CD|Git|GitHub|Linux|Bash|PyTorch|TensorFlow|scikit-learn|Pandas|Spark|Kafka|REST|GraphQL|gRPC)\b",
    re.I,
)


def clean_title(title: str) -> str:
    """Strip location/bracket tags like '[Remote]', '(Full-time)', '[Req-123]'."""
    cleaned = re.sub(r"\[.*?\]|\(.*?\)", "", title)
    cleaned = re.sub(
        r"\s*-\s*(?:remote|full[-\s]?time|part[-\s]?time|hybrid|contract|internship).*",
        "",
        cleaned,
        flags=re.I,
    )
    return " ".join(cleaned.split())


def detect_seniority(title: str, text: str = "") -> str:
    """Detect seniority level from title first, then body text."""
    for pattern, level in SENIORITY_PATTERNS:
        if pattern.search(title):
            return level
    for pattern, level in SENIORITY_PATTERNS:
        if pattern.search(text[:800]):
            return level
    return "mid"


def detect_domain(title: str, text: str = "") -> str:
    """Categorize the job into a broad functional domain."""
    comb = f"{title}\n{text}".lower()
    if re.search(r"professor|lecturer|faculty|tenure|pedagogy|teaching", comb):
        return "academic_education"
    if re.search(r"devops|sre|site\s+reliability|infrastructure|kubernetes|terraform", comb):
        return "cloud_infrastructure"
    if re.search(
        r"machine\s+learning|deep\s+learning|pytorch|nlp|computer\s+vision|data\s+scientist",
        comb,
    ):
        return "data_ai"
    if re.search(r"software|developer|backend|frontend|full[-\s]?stack|web|api", comb):
        return "software_engineering"
    if re.search(r"nurse|physician|clinical|medical|doctor|pharmacist", comb):
        return "clinical_healthcare"
    if re.search(r"accountant|financial|marketing|sales|operations|logistics", comb):
        return "business_operations"
    return "general"


def extract_experience_years(
    text: str,
) -> tuple[int | None, int | None, str, tuple[int, int] | None]:
    """Return (min_years, max_years, raw_quote, span) from JD text."""
    for pattern in YEARS_PATTERNS:
        match = pattern.search(text)
        if match:
            groups = match.groups()
            min_y = int(groups[0]) if len(groups) >= 1 and groups[0] is not None else None
            max_y = int(groups[1]) if len(groups) == 2 and groups[1] is not None else None
            return min_y, max_y, match.group(0), match.span()
    return None, None, "", None


def extract_degree_requirement(text: str) -> tuple[str | None, str, tuple[int, int] | None]:
    """Return (degree_level, raw_quote, span) for the highest mentioned degree."""
    for pattern, degree in DEGREE_PATTERNS:
        match = pattern.search(text)
        if match:
            return degree, match.group(0), match.span()
    return None, "", None


def extract_degree_for_sections(
    text: str, sections: dict[str, tuple[int, int]] | None = None
) -> tuple[str | None, str, tuple[int, int] | None]:
    """Prefer degrees stated in minimum_qualifications before falling back to full text."""
    if sections and "minimum_qualifications" in sections:
        ms, me = sections["minimum_qualifications"]
        level, quote, span = extract_degree_requirement(text[ms:me])
        if level is not None:
            adjusted = (ms + span[0], ms + span[1]) if span is not None else None
            return level, quote, adjusted
    return extract_degree_requirement(text)


def extract_certifications(text: str) -> list[str]:
    """Extract recognized professional certifications and licenses."""
    certs = set()
    for pattern in CERTIFICATION_PATTERNS:
        for match in pattern.finditer(text):
            certs.add(match.group(0).strip())
    return sorted(certs)


def extract_competencies(text: str) -> list[str]:
    """Extract prominent technical tools, programming languages, and competencies."""
    return sorted({match.group(0) for match in _COMPETENCY_PATTERN.finditer(text)})


def segment_section_spans(text: str) -> dict[str, tuple[int, int]]:
    """Find character (start, end) spans for recognized section bodies."""
    spans: list[tuple[int, int, str]] = []
    for section_name, header_pattern in SECTION_HEADERS:
        for match in header_pattern.finditer(text):
            spans.append((match.start(), match.end(), section_name))

    spans.sort(key=lambda s: s[0])
    result: dict[str, tuple[int, int]] = {}
    for i, (_, end, name) in enumerate(spans):
        next_start = spans[i + 1][0] if i + 1 < len(spans) else len(text)
        if name not in result:
            result[name] = (end, next_start)
    return result


def extract_bullet_items(text: str) -> list[str]:
    """Split a section block into individual bullet items or clean sentences."""
    lines = text.strip().splitlines()
    bullets: list[str] = []
    current: list[str] = []

    for line in lines:
        line_str = line.strip()
        if not line_str:
            if current:
                bullets.append(" ".join(current))
                current = []
            continue

        bullet_match = re.match(r"^(?:[-*\u2022–—]|\d+[\.)])\s+(.+)$", line_str)
        if bullet_match:
            if current:
                bullets.append(" ".join(current))
            current = [bullet_match.group(1)]
        elif current:
            current.append(line_str)
        elif len(line_str) > 20:
            current = [line_str]

    if current:
        bullets.append(" ".join(current))

    if not bullets and text:
        return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 15][:10]

    return [b for b in bullets if len(b) > 10][:15]
