"""Job Description Receiver facade: multi-modal ingestion, boilerplate stripping, and pre-parse summary."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Union

from .boilerplate import strip_boilerplate
from .ingest import ingest_document
from .jd_patterns import (
    clean_title,
    detect_domain,
    detect_seniority,
    extract_bullet_items,
    extract_certifications,
    extract_competencies,
    extract_degree_for_sections,
    extract_experience_years,
    segment_section_spans,
)


@dataclass
class ReceivedJobDescription:
    """Ingested, boilerplate-stripped JD with quick heuristic metadata."""

    raw_title: str
    cleaned_title: str
    seniority_level: str
    min_years_experience: Optional[int]
    max_years_experience: Optional[int]
    degree_required: Optional[str]
    certifications_detected: List[str] = field(default_factory=list)
    company_overview: str = ""
    role_summary: str = ""
    responsibilities: List[str] = field(default_factory=list)
    minimum_requirements: List[str] = field(default_factory=list)
    preferred_requirements: List[str] = field(default_factory=list)
    extracted_competencies: List[str] = field(default_factory=list)
    detected_domain: str = "general"
    raw_text: str = ""
    clean_text: str = ""
    original_text_length: int = 0
    cleaned_text_length: int = 0
    boilerplate_stripped_chars: int = 0


def receive_job_description(
    source: Union[str, bytes, bytearray, Path],
    title: str = "",
    requirements: str = "",
    filename: Optional[str] = None,
) -> ReceivedJobDescription:
    """Ingest raw text, PDF, or DOCX; strip boilerplate; and extract heuristic signals."""
    raw_text = ingest_document(source, filename=filename)
    if requirements.strip():
        raw_text = f"{raw_text}\n\nRequirements:\n{requirements.strip()}"

    original_length = len(raw_text)
    clean_text, company_overview = strip_boilerplate(raw_text)
    cleaned_length = len(clean_text)

    resolved_title = title.strip()
    if not resolved_title:
        lines = [line.strip() for line in clean_text.splitlines() if line.strip()]
        resolved_title = lines[0] if lines else "Role"

    min_years, max_years, _, _ = extract_experience_years(clean_text)
    section_spans = segment_section_spans(clean_text)
    degree, _, _ = extract_degree_for_sections(clean_text, section_spans)

    def _bullets(name: str) -> List[str]:
        if name not in section_spans:
            return []
        s, e = section_spans[name]
        return extract_bullet_items(clean_text[s:e])

    responsibilities = _bullets("responsibilities")
    min_reqs = _bullets("minimum_qualifications")
    if not min_reqs and requirements.strip():
        min_reqs = extract_bullet_items(requirements)

    return ReceivedJobDescription(
        raw_title=resolved_title,
        cleaned_title=clean_title(resolved_title),
        seniority_level=detect_seniority(resolved_title, clean_text),
        min_years_experience=min_years,
        max_years_experience=max_years,
        degree_required=degree,
        certifications_detected=extract_certifications(clean_text),
        company_overview=company_overview,
        role_summary=clean_text[:500] if not responsibilities else "",
        responsibilities=responsibilities,
        minimum_requirements=min_reqs,
        preferred_requirements=_bullets("preferred_qualifications"),
        extracted_competencies=extract_competencies(clean_text),
        detected_domain=detect_domain(resolved_title, clean_text),
        raw_text=raw_text,
        clean_text=clean_text,
        original_text_length=original_length,
        cleaned_text_length=cleaned_length,
        boilerplate_stripped_chars=original_length - cleaned_length,
    )
