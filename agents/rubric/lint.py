"""Non-blocking fairness and structure lint for scoring rubrics and job postings."""

from __future__ import annotations

import re
from collections.abc import Iterable

from .schema import RubricDraft

PROTECTED_TERMS: tuple[str, ...] = (
    "age",
    "young",
    "gender",
    "male",
    "female",
    "married",
    "marital",
    "religion",
    "nationality",
    "native speaker",
    "ethnicity",
    "photo",
    "appearance",
    "disability",
    "pregnancy",
)
_PROTECTED_SET = frozenset(PROTECTED_TERMS)

MAX_WEIGHT = 0.4
MAX_MUST_HAVE = 3
FAIRNESS_PREFIX = "fairness: "
POSTING_PREFIX = "posting: "

_GAPPED: dict[str, str] = {
    "native speaker": r"native(?:[\s-]+\w+){0,2}[\s-]+speaker",
}


def _compile_pattern(term: str) -> re.Pattern[str]:
    body = _GAPPED.get(term) or re.escape(term)
    return re.compile(rf"\b{body}\b", re.IGNORECASE)


_PROTECTED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (term, _compile_pattern(term)) for term in PROTECTED_TERMS
)

_ROLE_EXPLICIT_ALLOWED: frozenset[str] = frozenset(
    {"gender", "male", "female", "native speaker"}
)
_LANGUAGE_EXPLICIT_ALLOWED: frozenset[str] = frozenset({"native speaker"})

_CLAUSE_SPLIT_RE = re.compile(r"[.,;\n]+")
_NEGATION_RE = re.compile(
    r"\b(?:"
    r"no|not|never|neither|nor|none|without|cannot|"
    r"(?:don|doesn|didn|isn|aren|wasn|weren|won|wouldn|can|couldn|shouldn|mustn|haven|hasn|hadn)['\u2019]t|"
    r"avoid(?:ing)?|prohibit(?:ed|ing)?|forbid(?:den|ding)?|ban(?:ned|ning)?|"
    r"exclud(?:e|ed|ing)|disallow(?:ed|ing)?"
    r")\b",
    re.IGNORECASE,
)
_NON_PREFIX_RE = re.compile(r"\bnon-\s*$", re.IGNORECASE)
_POST_TRIGGER_NEGATION_RE = re.compile(
    r"\s*(?:[:\-–]\s*)?(?:"
    r"(?:is|are|was|were)\s+"
    r"(?:not|never|no|none|prohibited|forbidden|banned|excluded|disallowed)\b|"
    r"(?:will|would|can|could|should|must|do|does|did)\s+(?:not|never|no|none)\b|"
    r"(?:isn|aren|wasn|weren|won|wouldn|can|couldn|shouldn|mustn|don|doesn|didn)['\u2019]t\b|"
    r"(?:not|never|no|none|neither|nor|without|cannot|avoid(?:ing)?|"
    r"prohibited|forbidden|banned|excluded|disallowed|n\s*/\s*a)\b"
    r")",
    re.IGNORECASE,
)
_POST_TERM_NEGATION_RE = re.compile(
    r"\s*(?:"
    r"(?:is|are|was|were)\s+"
    r"(?:not|never|no|prohibited|forbidden|banned|excluded|disallowed)\b|"
    r"(?:isn|aren|wasn|weren)['\u2019]t\b|"
    r"not\s+(?:allowed|required|permitted|preferred|requested)\b|"
    r"(?:prohibited|forbidden|banned|excluded|disallowed)\b"
    r")",
    re.IGNORECASE,
)

# Clause-scoped trigger patterns (clauses split on [.,;\n]+) paired with permitted protected
# terms and scan scope: "forward" (from trigger start), "clause" (entire clause),
# or "prefix" (up to ')').
_EXPLICIT_PATTERNS_BY_CATEGORY: tuple[tuple[re.Pattern[str], frozenset[str], str], ...] = (
    (
        re.compile(
            r"(?<!\()\b(?:recruiter|hiring\s+manager)\s+(?:explicitly\s+)?"
            r"(?:prefers?|preferred|requests?|requested|requires?|required|preference|requirement)s?\b"
            r"(?!\s*\))",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"(?<!\()\bclient\s+explicitly\s+"
            r"(?:prefers?|preferred|requests?|requested|requires?|required|preference|requirement)s?\b"
            r"(?!\s*\))",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"\bexplicitly\s+(?:requested|preferred|required)\s+by\s+"
            r"(?:the\s+)?(?:recruiter|hiring\s+manager|client)\b",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"\b(?:preferred|requested|required)\s+by\s+"
            r"(?:the\s+)?(?:recruiter|hiring\s+manager|client)\b",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "clause",
    ),
    (
        re.compile(
            r"\b(?:role|explicit|gender)\s+(?:preference|requirement)s?\s*[:\-–](?=\s*\S)",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"\(\s*(?:recruiter|hiring\s+manager|role|client|explicit)\s+"
            r"(?:preference|requirement)s?\s*\)",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "prefix",
    ),
    (
        re.compile(
            r"\b(?:(?:spoken|written)\s+)?language\s+"
            r"(?:requirement|preference|proficiency)s?\s*[:\-–](?=\s*\S)",
            re.IGNORECASE,
        ),
        _LANGUAGE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"\(\s*(?:(?:spoken|written)\s+)?language\s+"
            r"(?:requirement|preference|proficiency)s?\s*\)",
            re.IGNORECASE,
        ),
        _LANGUAGE_EXPLICIT_ALLOWED,
        "prefix",
    ),
)


def _raw_find_terms(text: str) -> list[tuple[str, str]]:
    if not text:
        return []
    return [
        (term, "protected attribute")
        for term, pattern in _PROTECTED_PATTERNS
        if pattern.search(text)
    ]


_NON_PREFIX_WINDOW = 16


def _has_non_prefix_before(clause: str, pos: int) -> bool:
    return bool(_NON_PREFIX_RE.search(clause, max(0, pos - _NON_PREFIX_WINDOW), pos))


def normalize_explicit_preferences(
    explicit_preferences: Iterable[str] | None = None,
) -> set[str]:
    """Map caller-supplied explicit preference strings to canonical protected terms."""
    if explicit_preferences is None:
        return set()
    items = (
        [explicit_preferences] if isinstance(explicit_preferences, str) else explicit_preferences
    )
    allowed: set[str] = set()
    for item in items:
        if not item:
            continue
        cleaned = item.strip().casefold()
        if cleaned in _PROTECTED_SET:
            allowed.add(cleaned)
        for term, _kind in _raw_find_terms(item):
            allowed.add(term)
    return allowed


def _parenthetical_enclosing_bounds(clause: str) -> list[tuple[int, int] | None] | None:
    """Return innermost enclosing matched (open_idx, close_idx) per index in O(N), or None."""
    if "(" not in clause or ")" not in clause:
        return None
    n = len(clause)
    match_close = [-1] * n
    open_stack: list[int] = []
    has_pairs = False
    for idx, ch in enumerate(clause):
        if ch == "(":
            open_stack.append(idx)
        elif ch == ")" and open_stack:
            match_close[open_stack.pop()] = idx
            has_pairs = True
    if not has_pairs:
        return None
    enclosing: list[tuple[int, int] | None] = [None] * n
    active: list[tuple[int, int]] = []
    for idx, ch in enumerate(clause):
        if active and active[-1][1] == idx:
            active.pop()
        enclosing[idx] = active[-1] if active else None
        if ch == "(" and match_close[idx] != -1:
            active.append((idx, match_close[idx]))
    return enclosing


def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if len(spans) <= 1:
        return spans
    spans.sort()
    merged: list[tuple[int, int]] = [spans[0]]
    for start, end in spans[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            if end > prev_end:
                merged[-1] = (prev_start, end)
        else:
            merged.append((start, end))
    return merged


def extract_explicit_preferences(
    title: str = "",
    description: str = "",
    requirements: str = "",
    *,
    notes: Iterable[str] = (),
) -> set[str]:
    """Extract canonical protected terms from explicit preference/requirement clauses."""
    allowed: set[str] = set()
    note_items = [notes] if isinstance(notes, str) else notes
    sources = (title or "", description or "", requirements or "", *(n or "" for n in note_items))
    for source in sources:
        if not source:
            continue
        for clause in _CLAUSE_SPLIT_RE.split(source):
            if not clause.strip():
                continue
            clause_len = len(clause)
            neg_checked = False
            first_neg_end: int | None = None
            enclosing_checked = False
            enclosing: list[tuple[int, int] | None] | None = None
            full_clause_categories: set[frozenset[str]] = set()
            spans_by_category: dict[frozenset[str], list[tuple[int, int]]] = {}
            for pattern, allowed_category, scope in _EXPLICIT_PATTERNS_BY_CATEGORY:
                if allowed_category.issubset(allowed) or allowed_category in full_clause_categories:
                    continue
                for tmatch in pattern.finditer(clause):
                    if not neg_checked:
                        neg_match = _NEGATION_RE.search(clause)
                        first_neg_end = neg_match.end() if neg_match else None
                        neg_checked = True
                    tstart = tmatch.start()
                    if first_neg_end is not None and first_neg_end <= tstart:
                        break
                    if _has_non_prefix_before(clause, tstart):
                        continue
                    if not enclosing_checked:
                        enclosing = _parenthetical_enclosing_bounds(clause)
                        enclosing_checked = True
                    enclosing_pair = enclosing[tstart] if enclosing is not None else None
                    if enclosing_pair is not None:
                        open_idx, close_idx = enclosing_pair
                        if _POST_TRIGGER_NEGATION_RE.match(clause, tmatch.end(), close_idx):
                            continue
                        if _POST_TRIGGER_NEGATION_RE.match(clause, close_idx + 1):
                            continue
                    else:
                        if _POST_TRIGGER_NEGATION_RE.match(clause, tmatch.end()):
                            continue
                    if scope == "clause":
                        if enclosing_pair is None:
                            spans_by_category[allowed_category] = [(0, clause_len)]
                            full_clause_categories.add(allowed_category)
                            break
                        span = (enclosing_pair[0] + 1, enclosing_pair[1])
                    elif scope == "forward":
                        if enclosing_pair is None:
                            spans_by_category.setdefault(allowed_category, []).append(
                                (tstart, clause_len)
                            )
                            break
                        span = (tstart, enclosing_pair[1])
                    else:
                        if enclosing_pair is None:
                            span = (0, tmatch.end())
                        else:
                            span = (enclosing_pair[0] + 1, min(tmatch.end(), enclosing_pair[1]))
                    if span[0] < span[1]:
                        spans_by_category.setdefault(allowed_category, []).append(span)

            for allowed_category, raw_spans in spans_by_category.items():
                if not raw_spans:
                    continue
                merged = _merge_spans(raw_spans)
                span_min = merged[0][0]
                span_max = merged[-1][1]
                num_spans = len(merged)
                for term, term_pattern in _PROTECTED_PATTERNS:
                    if term not in allowed_category or term in allowed:
                        continue
                    span_idx = 0
                    for term_match in term_pattern.finditer(clause, span_min, span_max):
                        abs_start = term_match.start()
                        if first_neg_end is not None and first_neg_end <= abs_start:
                            break
                        abs_end = term_match.end()
                        while span_idx < num_spans and merged[span_idx][1] <= abs_start:
                            span_idx += 1
                        if span_idx == num_spans:
                            break
                        cur_start, cur_end = merged[span_idx]
                        if abs_start < cur_start or abs_end > cur_end:
                            continue
                        if _has_non_prefix_before(clause, abs_start):
                            continue
                        if _POST_TERM_NEGATION_RE.match(clause, abs_end, cur_end):
                            continue
                        allowed.add(term)
                        break
    return allowed


def find_terms(
    text: str,
    *,
    allowed_terms: Iterable[str] | None = None,
) -> list[tuple[str, str]]:
    """Return canonical protected-attribute matches as (term, kind) pairs."""
    matches = _raw_find_terms(text)
    if not matches or allowed_terms is None:
        return matches
    allowed = normalize_explicit_preferences(allowed_terms)
    if not allowed:
        return matches
    return [(term, kind) for term, kind in matches if term not in allowed]


def lint_rubric(
    draft: RubricDraft,
    *,
    title: str = "",
    description: str = "",
    requirements: str = "",
    job_text: str = "",
    explicit_preferences: Iterable[str] | None = None,
) -> list[str]:
    """Inspect a validated rubric for protected terms, weight dominance, and must-have caps."""
    combined_description = "\n".join(part for part in (description, job_text) if part)
    allowed = normalize_explicit_preferences(explicit_preferences) | extract_explicit_preferences(
        title=title,
        description=combined_description,
        requirements=requirements,
        notes=getattr(draft, "notes", ()) or (),
    )

    warnings: list[str] = []
    for dim in draft.dimensions:
        fields: dict[str, str] = {
            "name": dim.name,
            "description": dim.description,
            **{f"anchor {a.level}": a.description for a in dim.anchors},
        }
        for where, text in fields.items():
            for term, kind in find_terms(text, allowed_terms=allowed):
                warnings.append(
                    f"{FAIRNESS_PREFIX}dimension '{dim.key}' {where} contains {kind} '{term}'"
                )
        if dim.weight > MAX_WEIGHT:
            warnings.append(
                f"{FAIRNESS_PREFIX}dimension '{dim.key}' weight {dim.weight} exceeds {MAX_WEIGHT}"
            )

    must_have = [d.key for d in draft.dimensions if d.must_have]
    if len(must_have) > MAX_MUST_HAVE:
        joined = ", ".join(f"'{k}'" for k in must_have)
        warnings.append(
            f"{FAIRNESS_PREFIX}{len(must_have)} must-have dimensions "
            f"(more than {MAX_MUST_HAVE}): {joined}"
        )

    return warnings


def lint_posting(
    title: str,
    description: str,
    requirements: str = "",
    *,
    explicit_preferences: Iterable[str] | None = None,
) -> list[str]:
    """Inspect raw job posting fields for unrequested protected-attribute language."""
    allowed = normalize_explicit_preferences(explicit_preferences) | extract_explicit_preferences(
        title=title,
        description=description,
        requirements=requirements,
    )
    warnings: list[str] = []
    for where, text in (
        ("title", title),
        ("description", description),
        ("requirements", requirements),
    ):
        for term, kind in find_terms(text, allowed_terms=allowed):
            warnings.append(f"{POSTING_PREFIX}{where} contains {kind} '{term}'")
    return warnings
