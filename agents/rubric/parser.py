"""Job Description Parsing Engine with Character-Level Grounding and Faithfulness Checking.

Strategy:
1. Primary Path: One LLM call with a strict JSON schema that returns structured requirements,
   responsibilities, credentials, and their exact character offsets (`source_span: [start, end]`).
2. Fallback Path: Rule-based regex parser segmenting headings (Responsibilities, Requirements,
   Qualifications) and calculating exact character offsets via regex match spans.
3. Faithfulness Checker: Mathematically verifies that every extracted item's source_span
   aligns with the actual source text, detecting and flagging hallucinations.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from backend.app import llm

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Data Models with Exact Character Spans
# ---------------------------------------------------------------------------

@dataclass
class ExtractedItem:
    """An extracted responsibility or qualification with character-level grounding."""
    id: str
    text: str
    raw_quote: str
    source_span: Tuple[int, int]  # [start_char, end_char]
    category: Optional[str] = "technical_skill"  # 'technical_skill', 'experience', 'degree', 'certification', 'other'


@dataclass
class JobMetadata:
    title: str
    seniority: str  # 'entry', 'mid', 'senior', 'lead', 'academic', 'executive'
    domain: str     # 'cloud_infrastructure', 'software_engineering', 'data_ai', 'academic_education', etc.
    source_span: Optional[Tuple[int, int]] = None


@dataclass
class ExperienceRequirement:
    min_years: Optional[int]
    max_years: Optional[int]
    raw_quote: str
    source_span: Optional[Tuple[int, int]] = None


@dataclass
class DegreeRequirement:
    level: Optional[str]  # "PhD", "Master's", "Bachelor's", "Associate's", None
    field_of_study: Optional[str] = None
    is_mandatory: bool = True
    raw_quote: str = ""
    source_span: Optional[Tuple[int, int]] = None


@dataclass
class CertificationItem:
    name: str
    is_mandatory: bool = False
    raw_quote: str = ""
    source_span: Optional[Tuple[int, int]] = None


@dataclass
class ExtractionMetadata:
    method: str  # 'llm' or 'rule_based_fallback'
    parser_version: str = "2.0"
    is_fallback: bool = False
    confidence_score: float = 1.0
    source_text_length: int = 0


@dataclass
class ParsedJobDescription:
    """Complete structured deconstruction of a job posting."""
    job_metadata: JobMetadata
    experience_requirement: ExperienceRequirement
    degree_requirement: DegreeRequirement
    certifications: List[CertificationItem] = field(default_factory=list)
    responsibilities: List[ExtractedItem] = field(default_factory=list)
    minimum_qualifications: List[ExtractedItem] = field(default_factory=list)
    preferred_qualifications: List[ExtractedItem] = field(default_factory=list)
    extraction_metadata: ExtractionMetadata = field(default_factory=lambda: ExtractionMetadata(method="llm"))
    source_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serialize parsed JD to dictionary."""
        return asdict(self)


@dataclass
class FaithfulnessReport:
    """Audit report verifying whether extracted items match source text spans."""
    total_items_checked: int = 0
    grounded_items: int = 0
    unaligned_spans: List[Dict[str, Any]] = field(default_factory=list)
    faithfulness_score: float = 0.0  # grounded / total
    is_faithful: bool = True


# ---------------------------------------------------------------------------
# Strict JSON Schema & Few-Shot Prompts for LLM
# ---------------------------------------------------------------------------

PARSER_SYSTEM_PROMPT = """You are an expert Information Extraction and Occupational Analysis agent.
Your job is to read a cleaned Job Description and extract structured items strictly in JSON format.

CRITICAL INSTRUCTIONS:
1. For every extracted item, you MUST provide:
   - "text": A concise, normalized description of the task or requirement.
   - "raw_quote": An EXACT, VERBATIM substring copied directly from the input text.
   - "source_span": A 2-element integer array [start_char, end_char] denoting the 0-based character indices in the input text where source_text[start_char:end_char] == raw_quote.
2. Group qualifications into "minimum_qualifications" (must-have prerequisites) and "preferred_qualifications" (nice-to-haves / bonus points).
3. Do not invent details not present in the input text.

Return ONLY a valid JSON object matching this schema:
{
  "job_metadata": {
    "title": "string",
    "seniority": "entry|mid|senior|lead|academic|executive",
    "domain": "string",
    "source_span": [start, end]
  },
  "experience_requirement": {
    "min_years": integer_or_null,
    "max_years": integer_or_null,
    "raw_quote": "exact substring",
    "source_span": [start, end]
  },
  "degree_requirement": {
    "level": "PhD|Master's|Bachelor's|Associate's|null",
    "field": "string or null",
    "is_mandatory": boolean,
    "raw_quote": "exact substring",
    "source_span": [start, end]
  },
  "certifications": [
    {
      "name": "string",
      "is_mandatory": boolean,
      "raw_quote": "exact substring",
      "source_span": [start, end]
    }
  ],
  "responsibilities": [
    {
      "id": "resp_01",
      "text": "normalized duty description",
      "raw_quote": "exact verbatim substring from text",
      "source_span": [start, end]
    }
  ],
  "minimum_qualifications": [
    {
      "id": "min_01",
      "category": "technical_skill|experience|degree|certification|other",
      "text": "normalized requirement",
      "raw_quote": "exact verbatim substring from text",
      "source_span": [start, end]
    }
  ],
  "preferred_qualifications": [
    {
      "id": "pref_01",
      "category": "technical_skill|experience|degree|certification|other",
      "text": "normalized preferred skill",
      "raw_quote": "exact verbatim substring from text",
      "source_span": [start, end]
    }
  ]
}
"""


def _align_span(source_text: str, quote: str, span: Optional[Tuple[int, int] | List[int]]) -> Optional[Tuple[int, int]]:
    """Verify or recalculate exact character offsets if the model miscalculated them slightly."""
    if not quote:
        return None

    # Check if existing span is already exact
    if span and len(span) == 2:
        s, e = int(span[0]), int(span[1])
        if 0 <= s < e <= len(source_text) and source_text[s:e] == quote:
            return (s, e)

    # Search for verbatim match in source_text
    idx = source_text.find(quote)
    if idx != -1:
        return (idx, idx + len(quote))

    # Case-insensitive search
    lower_idx = source_text.lower().find(quote.lower())
    if lower_idx != -1:
        return (lower_idx, lower_idx + len(quote))

    # If first 30 characters match
    if len(quote) > 30:
        prefix = quote[:30]
        prefix_idx = source_text.find(prefix)
        if prefix_idx != -1:
            return (prefix_idx, prefix_idx + len(quote))

    return tuple(span) if span and len(span) == 2 else None


# ---------------------------------------------------------------------------
# Faithfulness Checking Engine
# ---------------------------------------------------------------------------

def check_faithfulness(parsed: ParsedJobDescription, source_text: str) -> FaithfulnessReport:
    """Verify character offset spans against source text to detect hallucinations."""
    report = FaithfulnessReport()
    items_to_check: List[Tuple[str, str, Optional[Tuple[int, int]]]] = []

    # Collect all items with spans
    for r in parsed.responsibilities:
        items_to_check.append((f"responsibility:{r.id}", r.raw_quote or r.text, r.source_span))
    for m in parsed.minimum_qualifications:
        items_to_check.append((f"minimum_qual:{m.id}", m.raw_quote or m.text, m.source_span))
    for p in parsed.preferred_qualifications:
        items_to_check.append((f"preferred_qual:{p.id}", p.raw_quote or p.text, p.source_span))
    if parsed.experience_requirement.raw_quote:
        items_to_check.append(("experience", parsed.experience_requirement.raw_quote, parsed.experience_requirement.source_span))
    if parsed.degree_requirement.raw_quote:
        items_to_check.append(("degree", parsed.degree_requirement.raw_quote, parsed.degree_requirement.source_span))
    for c in parsed.certifications:
        items_to_check.append((f"certification:{c.name}", c.raw_quote or c.name, c.source_span))

    report.total_items_checked = len(items_to_check)
    if report.total_items_checked == 0:
        report.faithfulness_score = 1.0
        return report

    for item_type, quote, span in items_to_check:
        if not span or len(span) != 2:
            report.unaligned_spans.append({
                "item": item_type,
                "quote": quote,
                "reason": "Missing or malformed span",
            })
            continue

        s, e = span[0], span[1]
        if s < 0 or e > len(source_text) or s >= e:
            report.unaligned_spans.append({
                "item": item_type,
                "quote": quote,
                "span": [s, e],
                "reason": "Span indices out of bounds",
            })
            continue

        actual_slice = source_text[s:e]
        # Check alignment: exact match or normalized overlap
        clean_slice = " ".join(actual_slice.split()).lower()
        clean_quote = " ".join(quote.split()).lower()

        if clean_slice == clean_quote or clean_quote in clean_slice or clean_slice in clean_quote:
            report.grounded_items += 1
        else:
            report.unaligned_spans.append({
                "item": item_type,
                "expected_quote": quote,
                "actual_slice": actual_slice,
                "span": [s, e],
                "reason": "Span text does not match expected quote",
            })

    report.faithfulness_score = round(report.grounded_items / report.total_items_checked, 3)
    report.is_faithful = report.faithfulness_score >= 0.85
    return report


# ---------------------------------------------------------------------------
# Rule-Based Fallback Parser (with exact character offsets)
# ---------------------------------------------------------------------------

class RuleBasedFallbackParser:
    """Regex-based parser calculating exact character spans when LLM is unavailable."""

    _SECTION_HEADERS = [
        ("responsibilities", re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:responsibilities|what\s+you(?:'ll|\s+will)\s+do|the\s+role|duties|key\s+tasks)[:\s]*",
            re.I,
        )),
        ("minimum_qualifications", re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:minimum\s+qualifications|basic\s+qualifications|qualifications|requirements|must\s+haves?)[:\s]*",
            re.I,
        )),
        ("preferred_qualifications", re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:preferred\s+qualifications|preferred\s+skills|nice\s+to\s+have|bonus\s+points?)[:\s]*",
            re.I,
        )),
    ]

    _YEARS_PATTERNS = [
        re.compile(r"(\d+)\s*(?:to|-)\s*(\d+)\s*(?:years?|yrs?)", re.I),
        re.compile(r"(\d+)\s*\+?\s*(?:years?|yrs?)", re.I),
    ]

    _DEGREE_PATTERNS = [
        (re.compile(r"\b(ph\.?d|doctorate)\b", re.I), "PhD"),
        (re.compile(r"\b(master['’]?s|m\.?s\.?|m\.?sc)\b", re.I), "Master's"),
        (re.compile(r"\b(bachelor['’]?s|b\.?s\.?|b\.?sc)\b", re.I), "Bachelor's"),
    ]

    def parse(self, clean_text: str, title: str = "") -> ParsedJobDescription:
        """Parse clean text deterministically into structured items with character offsets."""
        text_len = len(clean_text)

        # 1. Experience
        min_years, max_years, exp_quote, exp_span = None, None, "", None
        for pat in self._YEARS_PATTERNS:
            match = pat.search(clean_text)
            if match:
                exp_quote = match.group(0)
                exp_span = match.span()
                groups = match.groups()
                if len(groups) == 2 and groups[1] is not None:
                    min_years, max_years = int(groups[0]), int(groups[1])
                elif len(groups) >= 1 and groups[0] is not None:
                    min_years = int(groups[0])
                break

        # 2. Degree
        degree_level, deg_quote, deg_span = None, "", None
        for pat, level in self._DEGREE_PATTERNS:
            match = pat.search(clean_text)
            if match:
                degree_level = level
                deg_quote = match.group(0)
                deg_span = match.span()
                break

        # 3. Find section boundaries
        spans: List[Tuple[int, int, str]] = []
        for name, header_pat in self._SECTION_HEADERS:
            for match in header_pat.finditer(clean_text):
                spans.append((match.start(), match.end(), name))

        spans.sort(key=lambda s: s[0])
        sections: Dict[str, Tuple[int, int]] = {}
        for i, (start, end, name) in enumerate(spans):
            next_start = spans[i + 1][0] if i + 1 < len(spans) else text_len
            sections[name] = (end, next_start)

        # 4. Extract bullet items with spans
        def extract_items_with_spans(section_name: str, prefix: str) -> List[ExtractedItem]:
            if section_name not in sections:
                return []
            s_start, s_end = sections[section_name]
            section_text = clean_text[s_start:s_end]
            items = []
            bullet_re = re.compile(r"(?:^|\n)\s*(?:[-*•–—]|\d+[\.)])\s+(.+)")
            for count, match in enumerate(bullet_re.finditer(section_text), start=1):
                quote = match.group(1).strip()
                if len(quote) < 10:
                    continue
                # Calculate absolute character offset in clean_text
                item_start = s_start + match.start(1)
                item_end = s_start + match.end(1)
                items.append(ExtractedItem(
                    id=f"{prefix}_{count:02d}",
                    text=quote,
                    raw_quote=quote,
                    source_span=(item_start, item_end),
                    category="technical_skill",
                ))
            return items

        responsibilities = extract_items_with_spans("responsibilities", "resp")
        min_qual = extract_items_with_spans("minimum_qualifications", "min")
        pref_qual = extract_items_with_spans("preferred_qualifications", "pref")

        # Inferred Title & Seniority
        title_str = title.strip() or clean_text.splitlines()[0][:60] if clean_text else "Role"
        seniority = "senior" if "senior" in title_str.lower() else ("academic" if "professor" in title_str.lower() or "lecturer" in title_str.lower() else "mid")
        domain = "academic_education" if "professor" in title_str.lower() or "lecturer" in title_str.lower() else "general"

        return ParsedJobDescription(
            job_metadata=JobMetadata(
                title=title_str,
                seniority=seniority,
                domain=domain,
                source_span=(0, len(title_str)) if clean_text.startswith(title_str) else None,
            ),
            experience_requirement=ExperienceRequirement(
                min_years=min_years,
                max_years=max_years,
                raw_quote=exp_quote,
                source_span=exp_span,
            ),
            degree_requirement=DegreeRequirement(
                level=degree_level,
                is_mandatory=True,
                raw_quote=deg_quote,
                source_span=deg_span,
            ),
            certifications=[],
            responsibilities=responsibilities,
            minimum_qualifications=min_qual,
            preferred_qualifications=pref_qual,
            extraction_metadata=ExtractionMetadata(
                method="rule_based_fallback",
                is_fallback=True,
                confidence_score=0.85,
                source_text_length=text_len,
            ),
            source_text=clean_text,
        )


# ---------------------------------------------------------------------------
# Master Dynamic Parser (LLM First, Rule-Based Fallback Second)
# ---------------------------------------------------------------------------

class JobDescriptionParsingEngine:
    """Orchestrates LLM parsing with character-span alignment and rule-based fallback."""

    def __init__(self):
        self.fallback_parser = RuleBasedFallbackParser()

    def parse(self, clean_text: str, title: str = "") -> ParsedJobDescription:
        """Parse cleaned JD text using LLM, with automatic fallback and span alignment."""
        if not clean_text.strip():
            return self.fallback_parser.parse(clean_text, title=title)

        prompt = (
            f"Extract structured details and character offsets from this job description:\n\n"
            f"```\n{clean_text}\n```\n\n"
            f"Ensure all 'raw_quote' values are exact substrings from the text above, "
            f"and 'source_span' contains [start_char, end_char] character indices."
        )

        try:
            raw_json = llm.generate_json(
                prompt=prompt,
                system=PARSER_SYSTEM_PROMPT,
                temperature=0.1,
                timeout=180.0,
            )
            data = json.loads(raw_json)
            return self._build_from_json(data, clean_text, title=title)
        except Exception as exc:
            logger.warning("LLM JD parsing failed (%s); switching to rule-based fallback", exc)
            return self.fallback_parser.parse(clean_text, title=title)

    def _build_from_json(self, data: Dict[str, Any], source_text: str, title: str = "") -> ParsedJobDescription:
        """Construct ParsedJobDescription from model JSON with span verification."""
        meta_dict = data.get("job_metadata", {})
        title_val = title.strip() or meta_dict.get("title", "Role")
        meta = JobMetadata(
            title=title_val,
            seniority=meta_dict.get("seniority", "mid"),
            domain=meta_dict.get("domain", "general"),
            source_span=_align_span(source_text, meta_dict.get("title", ""), meta_dict.get("source_span")),
        )

        # Experience
        exp_dict = data.get("experience_requirement", {})
        exp = ExperienceRequirement(
            min_years=exp_dict.get("min_years"),
            max_years=exp_dict.get("max_years"),
            raw_quote=exp_dict.get("raw_quote", ""),
            source_span=_align_span(source_text, exp_dict.get("raw_quote", ""), exp_dict.get("source_span")),
        )

        # Degree
        deg_dict = data.get("degree_requirement", {})
        deg = DegreeRequirement(
            level=deg_dict.get("level"),
            field_of_study=deg_dict.get("field"),
            is_mandatory=deg_dict.get("is_mandatory", True),
            raw_quote=deg_dict.get("raw_quote", ""),
            source_span=_align_span(source_text, deg_dict.get("raw_quote", ""), deg_dict.get("source_span")),
        )

        # Certifications
        certs = [
            CertificationItem(
                name=c.get("name", ""),
                is_mandatory=c.get("is_mandatory", False),
                raw_quote=c.get("raw_quote", ""),
                source_span=_align_span(source_text, c.get("raw_quote", c.get("name", "")), c.get("source_span")),
            )
            for c in data.get("certifications", [])
            if c.get("name")
        ]

        # Helper for items
        def build_items(raw_list: List[Dict[str, Any]], prefix: str) -> List[ExtractedItem]:
            items = []
            for i, item in enumerate(raw_list, start=1):
                quote = item.get("raw_quote") or item.get("text", "")
                span = _align_span(source_text, quote, item.get("source_span"))
                items.append(ExtractedItem(
                    id=item.get("id") or f"{prefix}_{i:02d}",
                    text=item.get("text", quote),
                    raw_quote=quote,
                    source_span=span or (0, 0),
                    category=item.get("category", "technical_skill"),
                ))
            return items

        responsibilities = build_items(data.get("responsibilities", []), "resp")
        min_quals = build_items(data.get("minimum_qualifications", []), "min")
        pref_quals = build_items(data.get("preferred_qualifications", []), "pref")

        return ParsedJobDescription(
            job_metadata=meta,
            experience_requirement=exp,
            degree_requirement=deg,
            certifications=certs,
            responsibilities=responsibilities,
            minimum_qualifications=min_quals,
            preferred_qualifications=pref_quals,
            extraction_metadata=ExtractionMetadata(
                method="llm",
                is_fallback=False,
                confidence_score=0.95,
                source_text_length=len(source_text),
            ),
            source_text=source_text,
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_PARSING_ENGINE = JobDescriptionParsingEngine()


def parse_job_description(clean_text: str, title: str = "") -> ParsedJobDescription:
    """Parse cleaned job description text with character offsets."""
    return _PARSING_ENGINE.parse(clean_text, title=title)
