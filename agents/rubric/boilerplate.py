"""Boilerplate stripping engine for job description text."""

from __future__ import annotations

import re


class BoilerplateStripper:
    """Remove EEO statements, perks lists, salary disclosures, and application disclaimers."""

    _SECTION_BOUNDARY = (
        r"(?:\n\s*(?:###?\s*)?(?:the\s+role|responsibilities|what\s+you(?:'ll|\s+will)\s+(?:do|work\s+on)|"
        r"(?:core\s+)?duties|key\s+tasks|accountabilities|minimum\s+qualifications|basic\s+qualifications|"
        r"(?:minimum\s+)?requirements|qualifications|required\s+background|mandatory\s+credentials|"
        r"what\s+(?:you(?:'ll|\s+will)\s+bring|we\s+look\s+for)|must[-\s]?haves?|who\s+you\s+are|preferred(?:\s+\w+)?|"
        r"nice\s+to\s+have|bonus\s+points?|pluses|desirable(?:\s+\w+)?|even\s+better\s+if|"
        r"additional\s+assets|what\s+we\s+offer|perks\s*&?\s*benefits|benefits(?:\s*&?\s*perks)?|"
        r"salary\s+range|equal\s+(?:employment\s+)?opportunity(?:\s+employer)?|"
        r"our\s+commitment\s+to\s+diversity(?:\s+and\s+inclusion)?|compliance|how\s+to\s+apply|about\s+us)\s*:?|\Z)"
    )

    _ABOUT_SECTION = re.compile(
        r"(?:^|\n)\s*(?:###?\s*)?(?:about\s+(?:us|the\s+company|[a-z0-9][a-z0-9&.\-]{1,25})|who\s+we\s+are|company\s+overview)\s*[:\n]+"
        rf"(.*?)(?={_SECTION_BOUNDARY})",
        re.I | re.S,
    )

    _EEO_PATTERNS = [
        re.compile(
            r"(?:^|\n)\s*(?:###?\s*)?(?:our\s+commitment\s+to\s+diversity(?:\s*(?:,|and|&)\s*inclusion|\s+equity)?|"
            r"equal\s+(?:employment\s+)?opportunity(?:\s+(?:employer|statement|policy))?)\s*[:\n]+"
            rf".*?(?={_SECTION_BOUNDARY})",
            re.I | re.S,
        ),
        re.compile(
            r"(?:equal\s+(?:employment\s+)?opportunity(?:\s+(?:employer|standards|policy))?|eeo\b|affirmative\s+action|"
            r"without\s+regard\s+to\s+(?:race|age|color|religion|gender|sex|disability|marital|national)|"
            r"considered\s+without\s+regard\s+to|all\s+qualified\s+applicants\s+will\s+receive\s+consideration|"
            r"we\s+celebrate\s+diversity|diversity(?:\s*,\s*equity)?\s*(?:,|&|and)\s*inclusion|"
            r"protected\s+(?:veteran\s+status|characteristics)|"
            r"gender\s+identity\s+or\s+expression|sexual\s+orientation).*?(?=\n\s*\n|\Z)",
            re.I | re.S,
        ),
        re.compile(
            r"(?:we\s+are\s+committed\s+to\s+providing\s+)?reasonable\s+accommodations?.*?(?=\n\s*\n|\Z)",
            re.I | re.S,
        ),
    ]

    _BENEFITS_SECTION = re.compile(
        r"(?:^|\n)\s*(?:###?\s*)?(?:what\s+we\s+offer|perks\s*&?\s*benefits|benefits(?:\s*&?\s*perks)?|"
        r"compensation\s*&?\s*benefits|our\s+benefits|why\s+join\s+us|employee\s+perks)\s*(?::|\n)"
        rf".*?(?={_SECTION_BOUNDARY})",
        re.I | re.S,
    )

    _PERK_LINE = re.compile(
        r"^\s*(?:[-*\u2022–—]|\d+[\.)])\s+.*?(?:401\s*\(?k\)?|health(?:care)?\s+insurance|"
        r"medical,\s*dental|(?:dental|vision)\s+(?:insurance|coverage|plan|benefits?)|"
        r"unlimited\s+pto|paid\s+time\s+off|parental\s+leave|wellness\s+stipend|gym\s+membership|"
        r"annual\s+bonus|equity\s+package|stock\s+options|commuter\s+benefits).*$",
        re.I | re.M,
    )

    _SALARY_PATTERNS = [
        re.compile(
            r"(?:salary\s+range|pay\s+range|compensation|base\s+salary)[:\s]*\$?\d+[\d,]*\s*(?:-|to)\s*\$?\d+[\d,]*.*?(?=\n|\Z)",
            re.I,
        ),
        re.compile(
            r"\b\$[0-9]{2,3}(?:,[0-9]{3})*\s*(?:-|to)\s*\$[0-9]{2,3}(?:,[0-9]{3})*\s*(?:a\s+year|annually|per\s+year|/\s*yr)\b",
            re.I,
        ),
    ]

    _APPLICATION_PATTERNS = [
        re.compile(
            r"(?:how\s+to\s+apply|to\s+apply|application\s+instructions)[:\s]*.*?(?=\n\s*\n|\Z)",
            re.I | re.S,
        ),
        re.compile(
            r"(?:no\s+third[-\s]?party\s+recruiters|direct\s+applicants\s+only|recruitment\s+agencies\s+need\s+not\s+apply).*?(?=\n|\Z)",
            re.I,
        ),
        re.compile(
            r"(?:must\s+pass\s+a\s+background\s+check|drug\s+(?:screen|test)\s+required).*?(?=\n|\Z)",
            re.I,
        ),
    ]

    @classmethod
    def strip(cls, text: str) -> tuple[str, str]:
        """Strip boilerplate from JD text. Returns (cleaned_text, company_overview)."""
        overview = ""

        about_match = cls._ABOUT_SECTION.search(text)
        if about_match:
            overview = about_match.group(1).strip()
            text = text[: about_match.start()] + "\n\n" + text[about_match.end() :]

        text = cls._BENEFITS_SECTION.sub("\n", text)
        text = cls._PERK_LINE.sub("", text)

        for pat in cls._EEO_PATTERNS:
            text = pat.sub("\n", text)
        for pat in cls._SALARY_PATTERNS:
            text = pat.sub("", text)
        for pat in cls._APPLICATION_PATTERNS:
            text = pat.sub("\n", text)

        cleaned = re.sub(r"\n{3,}", "\n\n", text).strip()
        return cleaned, overview


def strip_boilerplate(text: str) -> tuple[str, str]:
    """Convenience wrapper around BoilerplateStripper.strip."""
    return BoilerplateStripper.strip(text)
