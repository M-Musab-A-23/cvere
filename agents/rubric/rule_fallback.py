"""Rule-based fallback parser producing Pydantic-validated JD structures with exact offsets."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .boilerplate import strip_boilerplate
from .jd_patterns import (
    detect_domain,
    detect_seniority,
    extract_degree_requirement,
    extract_experience_years,
    is_preferred_item,
    segment_section_spans,
)
from .jd_schema import ExtractedItem, ParsedJobDescription

_BULLET_RE = re.compile(r"(?:^|\n)\s*(?:[-*•–—]|\d+[\.)])\s+(.+)")


class RuleBasedFallbackParser:
    """Regex-based parser that strips boilerplate internally and aligns spans to source_text."""

    def parse(self, source_text: str, title: str = "") -> ParsedJobDescription:
        """Parse JD text deterministically into a Pydantic-validated ParsedJobDescription."""
        clean_text, _ = strip_boilerplate(source_text)
        text_len = len(source_text)
        min_years, max_years, exp_quote, exp_span = extract_experience_years(clean_text)
        sections: Dict[str, Tuple[int, int]] = segment_section_spans(clean_text)

        # Prefer degree mentioned in minimum_qualifications over preferred/desirable sections
        degree_level, deg_quote, deg_span = None, "", None
        if "minimum_qualifications" in sections:
            ms, me = sections["minimum_qualifications"]
            degree_level, deg_quote, deg_span = extract_degree_requirement(clean_text[ms:me])
            if deg_span is not None:
                deg_span = (ms + deg_span[0], ms + deg_span[1])
        if degree_level is None:
            degree_level, deg_quote, deg_span = extract_degree_requirement(clean_text)

        def extract_items_with_spans(section_name: str, prefix: str) -> List[ExtractedItem]:
            if section_name not in sections:
                return []
            s_start, s_end = sections[section_name]
            section_text = clean_text[s_start:s_end]
            items: List[ExtractedItem] = []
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
        filtered_min: List[ExtractedItem] = []
        moved_pref: List[ExtractedItem] = []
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
                    "source_span": (0, len(title_str)) if clean_text.startswith(title_str) else None,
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
                "responsibilities": [i.model_dump() for i in extract_items_with_spans("responsibilities", "resp")],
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
