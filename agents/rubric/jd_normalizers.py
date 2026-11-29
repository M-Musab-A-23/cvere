"""Alias normalization tables and scalar coercion helpers for JD Pydantic schemas."""

from __future__ import annotations

import re
from typing import Any

_SENIORITY_MAP = {
    "intern": "intern",
    "internship": "intern",
    "co-op": "intern",
    "apprentice": "intern",
    "junior": "entry",
    "jr": "entry",
    "jr.": "entry",
    "entry": "entry",
    "entry-level": "entry",
    "entry level": "entry",
    "associate": "entry",
    "mid": "mid",
    "mid-level": "mid",
    "mid level": "mid",
    "intermediate": "mid",
    "senior": "senior",
    "sr": "senior",
    "sr.": "senior",
    "staff": "senior",
    "lead": "lead",
    "tech lead": "lead",
    "team lead": "lead",
    "principal": "principal",
    "distinguished": "principal",
    "fellow": "principal",
    "academic": "academic",
    "professor": "academic",
    "assistant professor": "academic",
    "associate professor": "academic",
    "lecturer": "academic",
    "instructor": "academic",
    "faculty": "academic",
    "postdoc": "academic",
    "executive": "executive",
    "manager": "executive",
    "director": "executive",
    "head": "executive",
    "vp": "executive",
    "vice president": "executive",
    "chief": "executive",
}

_DEGREE_MAP = {
    "phd": "PhD",
    "ph.d": "PhD",
    "ph.d.": "PhD",
    "doctorate": "PhD",
    "doctoral": "PhD",
    "master's": "Master's",
    "masters": "Master's",
    "master": "Master's",
    "ms": "Master's",
    "m.s.": "Master's",
    "msc": "Master's",
    "m.sc": "Master's",
    "m.sc.": "Master's",
    "mba": "Master's",
    "bachelor's": "Bachelor's",
    "bachelors": "Bachelor's",
    "bachelor": "Bachelor's",
    "bs": "Bachelor's",
    "b.s.": "Bachelor's",
    "bsc": "Bachelor's",
    "b.sc": "Bachelor's",
    "b.sc.": "Bachelor's",
    "ba": "Bachelor's",
    "b.a.": "Bachelor's",
    "undergraduate": "Bachelor's",
    "associate's": "Associate's",
    "associates": "Associate's",
    "associate": "Associate's",
    "high school": "High School",
    "high school diploma": "High School",
    "ged": "High School",
}

_CATEGORY_MAP = {
    "technical_skill": "technical_skill",
    "technical": "technical_skill",
    "skill": "technical_skill",
    "skills": "technical_skill",
    "hard_skill": "technical_skill",
    "tool": "technical_skill",
    "tools": "technical_skill",
    "experience": "experience",
    "exp": "experience",
    "work_experience": "experience",
    "years": "experience",
    "degree": "degree",
    "education": "degree",
    "qualification": "degree",
    "certification": "certification",
    "certifications": "certification",
    "cert": "certification",
    "license": "certification",
    "other": "other",
    "soft_skill": "other",
}

_NULL_STRINGS = ("", "null", "none", "n/a", "na", "not required", "unspecified")


def coerce_null_or_int(value: Any) -> int | None:
    """Coerce null-like strings or '5+' strings into Optional[int]."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"Expected integer or null, got bool {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        raise ValueError(f"Expected whole integer, got float {value!r}")
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in _NULL_STRINGS:
            return None
        match = re.fullmatch(r"(\d+)\s*\+?", cleaned)
        if match:
            return int(match.group(1))
    raise ValueError(f"Invalid integer value: {value!r}")


def coerce_bool(value: Any) -> bool:
    """Coerce booleans, 'yes'/'no', and 0/1 ints."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in ("true", "yes", "1", "required", "mandatory"):
            return True
        if cleaned in ("false", "no", "0", "optional", "preferred"):
            return False
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise ValueError(f"Invalid boolean value: {value!r}")


def normalize_seniority(value: Any) -> Any:
    if value is None or value == "":
        return "mid"
    if isinstance(value, str):
        key = value.strip().lower()
        if key in _SENIORITY_MAP:
            return _SENIORITY_MAP[key]
        for token, mapped in _SENIORITY_MAP.items():
            if token in key:
                return mapped
    return value


def normalize_degree(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        low = value.strip().lower()
        if low in _NULL_STRINGS:
            return None
        if low in _DEGREE_MAP:
            return _DEGREE_MAP[low]
        for token, canonical in _DEGREE_MAP.items():
            if re.search(rf"\b{re.escape(token)}\b", low):
                return canonical
    return value


def normalize_category(value: Any) -> Any:
    if value is None or value == "":
        return "technical_skill"
    if isinstance(value, str):
        key = value.strip().lower().replace("-", "_").replace(" ", "_")
        return _CATEGORY_MAP.get(key, value)
    return value


def normalize_optional_text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip().lower() in _NULL_STRINGS:
        return None
    return value
