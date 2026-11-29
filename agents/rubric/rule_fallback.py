"""Rule-based fallback parser producing Pydantic-validated JD structures with exact offsets."""

from __future__ import annotations

import re

from .boilerplate import strip_boilerplate
from .jd_patterns import (
    detect_domain,
    detect_seniority,
    extract_degree_for_sections,
    extract_experience_years,
    is_preferred_item,
    segment_section_spans,
)
from .jd_schema import ExtractedItem, ParsedJobDescription

_BULLET_RE = re.compile(r"(?:^|\n)\s*(?:[-*\u2022–—]|\d+[\.)])\s+(.+)")


class RuleBasedFallbackParser:
    """Regex-based parser that strips boilerplate internally and aligns spans to source_text."""

    def parse(self, source_text: str, title: str = "") -> ParsedJobDescription:
        """Parse JD text deterministically into a Pydantic-validated ParsedJobDescription."""
        clean_text, _ = strip_boilerplate(source_text)
        text_len = len(source_text)
        min_years, max_years, exp_quote, exp_span = extract_experience_years(clean_text)
        sections: dict[str, tuple[int, int]] = segment_section_spans(clean_text)
        degree_level, deg_quote, deg_span = extract_degree_for_sections(clean_text, sections)

        def extract_items_with_spans(section_name: str, prefix: str) -> list[ExtractedItem]:
            if section_name not in sections:
                return []
            s_start, s_end = sections[section_name]
            section_text = clean_text[s_start:s_end]
            items: list[ExtractedItem] = []
            for count, match in enumerate(_BULLET_RE.finditer(section_text), start=1):
                quote = match.group(1).strip()
                if len(quote) < 10:
                    continue
                items.append(
                    ExtractedItem(
                        id=f"{prefix}_{count:02d}",
                        text=quote,
                        raw_quote=quote,
                        source_span=(s_start + match.start(1), s_start + match.end(1)),
                        category="technical_skill",
                    )
                )
            return items

        lines = [line.strip() for line in clean_text.splitlines() if line.strip()]
        title_str = title.strip() or (lines[0][:60] if lines else "Role")

        raw_min = extract_items_with_spans("minimum_qualifications", "min")
        raw_pref = extract_items_with_spans("preferred_qualifications", "pref")
        filtered_min: list[ExtractedItem] = []
        moved_pref: list[ExtractedItem] = []
        for item in raw_min:
            if is_preferred_item(item.raw_quote):
                moved_pref.append(item)
            else:
                filtered_min.append(item)

        return ParsedJobDescription.model_validate(
            {
                "job_metadata": {
                    "title": title_str,
                    "seniority": detect_seniority(title_str, clean_text),
                    "domain": detect_domain(title_str, clean_text),
                    "source_span": (
                        (0, len(title_str)) if clean_text.startswith(title_str) else None
                    ),
                },
                "experience_requirement": {
                    "min_years": min_years,
                    "max_years": max_years,
                    "raw_quote": exp_quote,
                    "source_span": exp_span,
                },
                "degree_requirement": {
                    "level": degree_level,
                    "is_mandatory": True,
                    "raw_quote": deg_quote,
                    "source_span": deg_span,
                },
                "certifications": [],
                "responsibilities": [
                    i.model_dump() for i in extract_items_with_spans("responsibilities", "resp")
                ],
                "minimum_qualifications": [i.model_dump() for i in filtered_min],
                "preferred_qualifications": [i.model_dump() for i in [*moved_pref, *raw_pref]],
                "extraction_metadata": {
                    "method": "rule_based_fallback",
                    "is_fallback": True,
                    "attempts": 1,
                    "confidence_score": 0.85,
                    "source_text_length": text_len,
                },
                "source_text": source_text,
            },
            context={"source_text": source_text, "enforce_completeness": False},
        )
