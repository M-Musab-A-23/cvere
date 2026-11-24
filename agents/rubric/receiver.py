"""Production Multi-Modal Job Description (JD) Receiver and Dynamic Ingestion Engine.

Capabilities:
1. Ingests JD from raw pasted text, PDF documents (via pdfplumber), or DOCX files (via python-docx).
2. Advanced Boilerplate Stripping:
   - Removes Equal Employment Opportunity (EEO) and affirmative action legal statements.
   - Removes compensation, salary disclosures, and perks/benefits packages (401k, health, dental, PTO).
   - Removes application logistics and staffing agency disclaimers ("no third party recruiters").
   - Separates company marketing "About Us" overviews from active job requirements.
3. Dynamic Section Deconstruction:
   - Segments clean text into Responsibilities, Minimum Qualifications, and Preferred Qualifications.
4. Entity & Signal Extraction:
   - Seniority level, experience duration (min/max years), degree prerequisites, certifications,
     domain competencies, and broad occupational domain classification.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple, Union

# Optional multi-modal parsers
try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    import docx
except ImportError:
    docx = None


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------

@dataclass
class ParsedJobDescription:
    """Structured representation of an ingested, stripped, and parsed job description."""
    # Title & Seniority
    raw_title: str
    cleaned_title: str
    seniority_level: str  # e.g., 'senior', 'lead', 'academic', 'entry', 'mid'

    # Experience & Educational Credentials
    min_years_experience: Optional[int]
    max_years_experience: Optional[int]
    degree_required: Optional[str]  # e.g., "PhD", "Master's", "Bachelor's", None
    certifications_detected: List[str] = field(default_factory=list)

    # Deconstructed Structural Sections
    company_overview: str = ""
    role_summary: str = ""
    responsibilities: List[str] = field(default_factory=list)
    minimum_requirements: List[str] = field(default_factory=list)
    preferred_requirements: List[str] = field(default_factory=list)

    # Competency Signals & Domain
    extracted_competencies: List[str] = field(default_factory=list)
    detected_domain: str = "general"

    # Cleaned Text (Boilerplate-free for LLM consumption)
    clean_text: str = ""
    original_text_length: int = 0
    cleaned_text_length: int = 0
    boilerplate_stripped_chars: int = 0


# ---------------------------------------------------------------------------
# Multi-Modal Document Extraction Layer
# ---------------------------------------------------------------------------

class DocumentExtractor:
    """Extracts raw text from bytes, streams, or files (PDF, DOCX, TXT)."""

    @staticmethod
    def extract_from_pdf(source: Union[io.BytesIO, bytes, bytearray, str, Path]) -> str:
        """Extract text across all pages of a PDF document using pdfplumber."""
        if pdfplumber is None:
            raise ImportError("pdfplumber is required to parse PDF files. Install with 'pip install pdfplumber'.")

        stream = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source
        pages_text: List[str] = []
        with pdfplumber.open(stream) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if text.strip():
                    pages_text.append(text.strip())
        return "\n\n".join(pages_text)

    @staticmethod
    def extract_from_docx(source: Union[io.BytesIO, bytes, bytearray, str, Path]) -> str:
        """Extract paragraphs and table text from a DOCX file using python-docx."""
        if docx is None:
            raise ImportError("python-docx is required to parse DOCX files. Install with 'pip install python-docx'.")

        stream = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source
        doc = docx.Document(stream)
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

        # Also extract table cells if any
        table_cells = []
        for table in doc.tables:
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_text:
                    table_cells.append(" | ".join(row_text))

        all_text = paragraphs + table_cells
        return "\n\n".join(all_text)

    @classmethod
    def ingest(cls, source: Union[str, bytes, bytearray, Path], filename: Optional[str] = None) -> str:
        """Auto-detect format (PDF, DOCX, or text) and return extracted raw text."""
        # 1. Byte stream or raw bytes
        if isinstance(source, (bytes, bytearray)):
            # Check magic bytes
            if source.startswith(b"%PDF"):
                return cls.extract_from_pdf(source)
            elif source.startswith(b"PK\x03\x04"):  # ZIP/DOCX signature
                return cls.extract_from_docx(source)
            else:
                return bytes(source).decode("utf-8", errors="replace")

        # 2. File Path or String
        if isinstance(source, Path) or (isinstance(source, str) and Path(source).is_file()):
            path = Path(source)
            ext = path.suffix.lower()
            if ext == ".pdf":
                return cls.extract_from_pdf(path)
            elif ext in (".docx", ".doc"):
                return cls.extract_from_docx(path)
            else:
                return path.read_text(encoding="utf-8", errors="replace")

        # 3. Filename hint if source is bytes stream
        if filename:
            ext = Path(filename).suffix.lower()
            if ext == ".pdf":
                return cls.extract_from_pdf(source)
            elif ext in (".docx", ".doc"):
                return cls.extract_from_docx(source)

        # 4. Standard raw string text
        return str(source)


# ---------------------------------------------------------------------------
# Boilerplate Stripping Engine
# ---------------------------------------------------------------------------

class BoilerplateStripper:
    """Removes EEO statements, benefits/perks lists, salary disclosures, and application boilerplate."""

    # EEO / Diversity & Inclusion Boilerplate
    _EEO_PATTERNS = [
        re.compile(
            r"(?:equal\s+opportunity\s+employer|eeo\b|affirmative\s+action|without\s+regard\s+to\s+race|"
            r"all\s+qualified\s+applicants\s+will\s+receive\s+consideration|we\s+celebrate\s+diversity|"
            r"diversity(?:\s*,\s*equity)?\s*&?\s*inclusion|protected\s+veteran\s+status|"
            r"gender\s+identity\s+or\s+expression|sexual\s+orientation).*?(?=\n\s*\n|\Z)",
            re.I | re.S,
        ),
        re.compile(r"we\s+are\s+committed\s+to\s+providing\s+reasonable\s+accommodations.*?(?=\n\s*\n|\Z)", re.I | re.S),
    ]

    # Benefits / Perks Packages
    _BENEFITS_SECTION = re.compile(
        r"(?:^|\n)\s*(?:###?\s*)?(?:what\s+we\s+offer|perks\s*&?\s*benefits|benefits\s*&?\s*perks|"
        r"compensation\s*&?\s*benefits|our\s+benefits|why\s+join\s+us|employee\s+perks)[:\s]*"
        r".*?(?=(?:\n\s*(?:###?\s*)?(?:requirements|qualifications|responsibilities|about\s+us|how\s+to\s+apply))|\Z)",
        re.I | re.S,
    )

    # Bullet-level benefits lines (e.g. 401(k), health, dental, unlimited PTO)
    _PERK_LINE = re.compile(
        r"^\s*(?:[-*•–—]|\d+[\.)])\s+.*?(?:401\s*\(?k\)?|health(?:care)?\s+insurance|dental|vision|"
        r"unlimited\s+pto|paid\s+time\s+off|parental\s+leave|wellness\s+stipend|gym\s+membership|"
        r"annual\s+bonus|equity\s+package|stock\s+options|commuter\s+benefits).*$",
        re.I | re.M,
    )

    # Salary / Compensation Disclosures
    _SALARY_PATTERNS = [
        re.compile(r"(?:salary\s+range|pay\s+range|compensation|base\s+salary)[:\s]*\$?\d+[\d,]*\s*(?:-|to)\s*\$?\d+[\d,]*.*?(?=\n|\Z)", re.I),
        re.compile(r"\b\$[0-9]{2,3}(?:,[0-9]{3})*\s*(?:-|to)\s*\$[0-9]{2,3}(?:,[0-9]{3})*\s*(?:a\s+year|annually|per\s+year|/\s*yr)\b", re.I),
    ]

    # Application Instructions & Logistics
    _APPLICATION_PATTERNS = [
        re.compile(r"(?:how\s+to\s+apply|to\s+apply|application\s+instructions)[:\s]*.*?(?=\n\s*\n|\Z)", re.I | re.S),
        re.compile(r"(?:no\s+third[-\s]?party\s+recruiters|direct\s+applicants\s+only|recruitment\s+agencies\s+need\s+not\s+apply).*?(?=\n|\Z)", re.I),
        re.compile(r"(?:must\s+pass\s+a\s+background\s+check|drug\s+(?:screen|test)\s+required).*?(?=\n|\Z)", re.I),
    ]

    @classmethod
    def strip(cls, text: str) -> Tuple[str, str]:
        """Strip boilerplate from JD text. Returns (cleaned_text, extracted_company_overview)."""
        overview = ""

        # Separate "About Us / Overview" section
        about_match = re.search(
            r"(?:^|\n)\s*(?:###?\s*)?(?:about\s+us|about\s+the\s+company|who\s+we\s+are|company\s+overview)[:\s]*"
            r"(.*?)(?=(?:\n\s*(?:###?\s*)?(?:the\s+role|responsibilities|qualifications|requirements))|\Z)",
            text,
            re.I | re.S,
        )
        if about_match:
            overview = about_match.group(1).strip()
            # Remove the about us section from main text so it does not pollute requirements
            text = text[:about_match.start()] + "\n\n" + text[about_match.end():]

        # Strip full benefits sections
        text = cls._BENEFITS_SECTION.sub("\n", text)

        # Strip bullet-level perk lines
        text = cls._PERK_LINE.sub("", text)

        # Strip EEO statements
        for pat in cls._EEO_PATTERNS:
            text = pat.sub("\n", text)

        # Strip salary statements
        for pat in cls._SALARY_PATTERNS:
            text = pat.sub("", text)

        # Strip application logistics
        for pat in cls._APPLICATION_PATTERNS:
            text = pat.sub("\n", text)

        # Normalize extra whitespace and consecutive newlines
        cleaned = re.sub(r"\n{3,}", "\n\n", text).strip()
        return cleaned, overview


# ---------------------------------------------------------------------------
# Dynamic Parsing & Entity Extraction Algorithm
# ---------------------------------------------------------------------------

class DynamicJobDescriptionParser:
    """Deconstructs clean, boilerplate-free JD text into structured operational components."""

    _YEARS_PATTERNS = [
        re.compile(r"(?:at\s+least|minimum|min\.?)\s+(\d+)\s*(?:\+)?\s*(?:years?|yrs?)", re.I),
        re.compile(r"(\d+)\s*(?:to|-)\s*(\d+)\s*(?:years?|yrs?)", re.I),
        re.compile(r"(\d+)\s*\+?\s*(?:years?|yrs?)(?:\s+of)?(?:\s+experience)?", re.I),
    ]

    _DEGREE_PATTERNS = [
        (re.compile(r"\b(ph\.?d|doctorate|doctoral)\b", re.I), "PhD"),
        (re.compile(r"\b(master['’]?s|m\.?s\.?|m\.?sc|mba)\b", re.I), "Master's"),
        (re.compile(r"\b(bachelor['’]?s|b\.?s\.?|b\.?sc|b\.?a|undergraduate)\b", re.I), "Bachelor's"),
        (re.compile(r"\b(associate['’]?s\s+degree)\b", re.I), "Associate's"),
        (re.compile(r"\b(high\s+school\s+diploma|ged)\b", re.I), "High School"),
    ]

    _SENIORITY_PATTERNS = [
        (re.compile(r"\b(intern|internship|co-op|apprentice)\b", re.I), "intern"),
        (re.compile(r"\b(junior|jr\.?|associate|entry[-\s]?level)\b", re.I), "entry"),
        (re.compile(r"\b(senior|sr\.?|staff)\b", re.I), "senior"),
        (re.compile(r"\b(principal|distinguished|fellow)\b", re.I), "principal"),
        (re.compile(r"\b(lead|tech\s+lead|team\s+lead)\b", re.I), "lead"),
        (re.compile(r"\b(manager|director|head\s+of|vp|vice\s+president|chief)\b", re.I), "executive"),
        (re.compile(r"\b(professor|lecturer|faculty|postdoc|instructor)\b", re.I), "academic"),
    ]

    _SECTION_HEADERS = [
        ("responsibilities", re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:responsibilities|what\s+you(?:'ll|\s+will)\s+do|the\s+role|duties|key\s+tasks|accountabilities|what\s+you\s+will\s+work\s+on)[:\s]*",
            re.I,
        )),
        ("minimum_qualifications", re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:minimum\s+qualifications|basic\s+qualifications|qualifications|requirements|what\s+you(?:'ll|\s+need)\s+to\s+have|must\s+haves?|who\s+you\s+are|required\s+skills)[:\s]*",
            re.I,
        )),
        ("preferred_qualifications", re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:preferred\s+qualifications|preferred\s+skills|nice\s+to\s+have|bonus\s+points?|plus(?:es)?|additional\s+qualifications)[:\s]*",
            re.I,
        )),
    ]

    _CERTIFICATIONS = [
        re.compile(r"\b(aws\s+certified\s+[a-z\s]+|aws\s+certified)\b", re.I),
        re.compile(r"\b(gcp\s+certified|google\s+cloud\s+certified)\b", re.I),
        re.compile(r"\b(azure\s+solutions?\s+architect|azure\s+certified)\b", re.I),
        re.compile(r"\b(cissp|cism|ceh|comptia\s+security\+?)\b", re.I),
        re.compile(r"\b(pmp|prince2|scrum\s+master|csm)\b", re.I),
        re.compile(r"\b(kubernetes\s+certified\s+[a-z]+|cka|ckad)\b", re.I),
        re.compile(r"\b(pe\s+license|professional\s+engineer)\b", re.I),
        re.compile(r"\b(cpa|chartered\s+accountant)\b", re.I),
    ]

    def clean_title(self, title: str) -> str:
        """Strip location/bracket tags like '[Remote]', '(Full-time)', '[Req-123]'."""
        cleaned = re.sub(r"\[.*?\]|\(.*?\)", "", title)
        cleaned = re.sub(r"\s*-\s*(?:remote|full[-\s]?time|part[-\s]?time|hybrid|contract|internship).*", "", cleaned, flags=re.I)
        return " ".join(cleaned.split())

    def detect_seniority(self, title: str, text: str) -> str:
        """Detect seniority level from title first, then body text."""
        for pattern, level in self._SENIORITY_PATTERNS:
            if pattern.search(title):
                return level
        for pattern, level in self._SENIORITY_PATTERNS:
            if pattern.search(text[:800]):
                return level
        return "mid"

    def extract_experience_years(self, text: str) -> Tuple[Optional[int], Optional[int]]:
        """Extract minimum and maximum requested years of experience."""
        for pattern in self._YEARS_PATTERNS:
            match = pattern.search(text)
            if match:
                groups = match.groups()
                if len(groups) == 2 and groups[1] is not None:
                    return int(groups[0]), int(groups[1])
                elif len(groups) >= 1 and groups[0] is not None:
                    return int(groups[0]), None
        return None, None

    def extract_degree_requirement(self, text: str) -> Optional[str]:
        """Extract the highest mentioned degree requirement."""
        for pattern, degree in self._DEGREE_PATTERNS:
            if pattern.search(text):
                return degree
        return None

    def extract_certifications(self, text: str) -> List[str]:
        """Extract recognized professional certifications and licenses."""
        certs = set()
        for pattern in self._CERTIFICATIONS:
            for match in pattern.finditer(text):
                certs.add(match.group(0).strip())
        return sorted(certs)

    def extract_bullet_items(self, text: str) -> List[str]:
        """Split a text block into individual bullet items or clean sentences."""
        lines = text.strip().splitlines()
        bullets: List[str] = []
        current: List[str] = []

        for line in lines:
            line_str = line.strip()
            if not line_str:
                if current:
                    bullets.append(" ".join(current))
                    current = []
                continue

            bullet_match = re.match(r"^(?:[-*•–—]|\d+[\.)])\s+(.+)$", line_str)
            if bullet_match:
                if current:
                    bullets.append(" ".join(current))
                current = [bullet_match.group(1)]
            else:
                if current:
                    current.append(line_str)
                elif len(line_str) > 20:
                    current = [line_str]

        if current:
            bullets.append(" ".join(current))

        if not bullets and text:
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 15]
            return sentences[:10]

        return [b for b in bullets if len(b) > 10][:15]

    def segment_sections(self, text: str) -> dict[str, str]:
        """Segment raw text into structural sections using header delimiters."""
        sections: dict[str, str] = {
            "responsibilities": "",
            "minimum_qualifications": "",
            "preferred_qualifications": "",
        }

        found_spans: List[Tuple[int, int, str]] = []
        for section_name, header_pattern in self._SECTION_HEADERS:
            for match in header_pattern.finditer(text):
                found_spans.append((match.start(), match.end(), section_name))

        found_spans.sort(key=lambda s: s[0])

        if not found_spans:
            return sections

        for i, (start, end, section_name) in enumerate(found_spans):
            next_start = found_spans[i + 1][0] if i + 1 < len(found_spans) else len(text)
            body = text[end:next_start].strip()
            if sections[section_name]:
                sections[section_name] += "\n" + body
            else:
                sections[section_name] = body

        return sections

    def detect_domain(self, title: str, text: str) -> str:
        """Categorize the job into a broad functional domain for context."""
        comb = f"{title}\n{text}".lower()
        if re.search(r"professor|lecturer|faculty|tenure|pedagogy|teaching", comb):
            return "academic_education"
        if re.search(r"devops|sre|site\s+reliability|infrastructure|kubernetes|terraform", comb):
            return "cloud_infrastructure"
        if re.search(r"machine\s+learning|deep\s+learning|pytorch|nlp|computer\s+vision|data\s+scientist", comb):
            return "data_ai"
        if re.search(r"software|developer|backend|frontend|full[-\s]?stack|web|api", comb):
            return "software_engineering"
        if re.search(r"nurse|physician|clinical|medical|doctor|pharmacist", comb):
            return "clinical_healthcare"
        if re.search(r"accountant|financial|marketing|sales|operations|logistics", comb):
            return "business_operations"
        return "general"

    def extract_competencies(self, text: str) -> List[str]:
        """Extract prominent technical tools, programming languages, and competencies."""
        token_pattern = re.compile(
            r"\b(Python|Java|JavaScript|TypeScript|C\+\+|C#|Rust|Go|Golang|SQL|PostgreSQL|MySQL|MongoDB|Redis|"
            r"FastAPI|Django|Flask|React|Angular|Vue|Node\.js|Express|Docker|Kubernetes|Terraform|Ansible|AWS|GCP|"
            r"Azure|CI/CD|Git|GitHub|Linux|Bash|PyTorch|TensorFlow|scikit-learn|Pandas|Spark|Kafka|REST|GraphQL|gRPC)\b",
            re.I,
        )
        found = set()
        for match in token_pattern.finditer(text):
            found.add(match.group(0))
        return sorted(found)

    def parse(
        self,
        raw_text: str,
        title: str = "",
        requirements: str = "",
    ) -> ParsedJobDescription:
        """Execute full boilerplate stripping and dynamic parsing."""
        original_length = len(raw_text)

        # 1. Boilerplate Stripping
        clean_text, company_overview = BoilerplateStripper.strip(raw_text)
        cleaned_length = len(clean_text)
        stripped_chars = original_length - cleaned_length

        # 2. Extract or infer title
        if not title.strip():
            # Infer from first non-empty line
            lines = [l.strip() for l in clean_text.splitlines() if l.strip()]
            title = lines[0] if lines else "Role"

        cleaned_title = self.clean_title(title)
        seniority = self.detect_seniority(title, clean_text)

        # 3. Extract credentials & experience
        min_years, max_years = self.extract_experience_years(clean_text)
        degree = self.extract_degree_requirement(clean_text)
        certs = self.extract_certifications(clean_text)

        # 4. Deconstruct Sections
        segmented = self.segment_sections(clean_text)
        responsibilities = self.extract_bullet_items(segmented.get("responsibilities", ""))
        min_reqs = self.extract_bullet_items(segmented.get("minimum_qualifications", ""))
        pref_reqs = self.extract_bullet_items(segmented.get("preferred_qualifications", ""))

        if not min_reqs and requirements.strip():
            min_reqs = self.extract_bullet_items(requirements)

        domain = self.detect_domain(title, clean_text)
        competencies = self.extract_competencies(clean_text)

        return ParsedJobDescription(
            raw_title=title.strip(),
            cleaned_title=cleaned_title,
            seniority_level=seniority,
            min_years_experience=min_years,
            max_years_experience=max_years,
            degree_required=degree,
            certifications_detected=certs,
            company_overview=company_overview,
            role_summary=clean_text[:500] if not responsibilities else "",
            responsibilities=responsibilities,
            minimum_requirements=min_reqs,
            preferred_requirements=pref_reqs,
            extracted_competencies=competencies,
            detected_domain=domain,
            clean_text=clean_text,
            original_text_length=original_length,
            cleaned_text_length=cleaned_length,
            boilerplate_stripped_chars=stripped_chars,
        )


# ---------------------------------------------------------------------------
# Public Receiver API
# ---------------------------------------------------------------------------

_PARSER = DynamicJobDescriptionParser()


def receive_job_description(
    source: Union[str, bytes, Path],
    title: str = "",
    requirements: str = "",
    filename: Optional[str] = None,
) -> ParsedJobDescription:
    """Master Ingestion Point: accepts raw text, PDF bytes/file, or DOCX bytes/file.

    Strips EEO, perks, benefits, and salary disclosures, then segments into structured details.
    """
    raw_text = DocumentExtractor.ingest(source, filename=filename)
    if requirements.strip():
        raw_text = f"{raw_text}\n\nRequirements:\n{requirements.strip()}"
    return _PARSER.parse(raw_text, title=title, requirements=requirements)
