"""Non-blocking fairness and structure lint for scoring rubrics and job postings."""

from __future__ import annotations

import re
from bisect import bisect_left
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
_PROTECTED_SEARCH_SPECS: tuple[tuple[str, str, str, re.Pattern[str]], ...] = tuple(
    (
        term,
        "native" if term == "native speaker" else term,
        "speaker" if term == "native speaker" else "",
        pattern,
    )
    for term, pattern in _PROTECTED_PATTERNS
)
_PROTECTED_PREFILTER_RE = re.compile(
    "|".join(pattern.pattern for _term, pattern in _PROTECTED_PATTERNS),
    re.IGNORECASE,
)
_EXPLICIT_CANDIDATE_RE = re.compile(r"gender|male|speaker", re.IGNORECASE)
_PAREN_RE = re.compile(r"[()]")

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
_ASCII_NEGATION_HINTS: tuple[str, ...] = (
    "no",
    "ne",
    "without",
    "'t",
    "avoid",
    "prohibit",
    "forbid",
    "ban",
    "exclud",
    "disallow",
)
_NON_PREFIX_RE = re.compile(r"\bnon-\s*$", re.IGNORECASE)
_POST_TRIGGER_NEGATION_RE = re.compile(
    r"\s*+(?:[:\-–]\s*+)?(?:"
    r"(?:is|are|was|were)\s++"
    r"(?:not|never|no|none|prohibited|forbidden|banned|excluded|disallowed)\b|"
    r"(?:will|would|can|could|should|must|do|does|did)\s++(?:not|never|no|none)\b|"
    r"(?:isn|aren|wasn|weren|won|wouldn|can|couldn|shouldn|mustn|don|doesn|didn)['\u2019]t\b|"
    r"(?:not|never|no|none|neither|nor|without|cannot|avoid(?:ing)?|"
    r"prohibited|forbidden|banned|excluded|disallowed|n\s*+/\s*+a)\b"
    r")",
    re.IGNORECASE,
)
_POST_TERM_NEGATION_RE = re.compile(
    r"\s*+(?:"
    r"(?:is|are|was|were)\s++"
    r"(?:not|never|no|prohibited|forbidden|banned|excluded|disallowed)\b|"
    r"(?:isn|aren|wasn|weren)['\u2019]t\b|"
    r"not\s++(?:allowed|required|permitted|preferred|requested)\b|"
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
            r"(?<!\()\b(?:recruiter|hiring\s++manager)\s++(?:explicitly\s++)?"
            r"(?:prefers?|preferred|requests?|requested|requires?|required|preference|requirement)s?\b"
            r"(?!\s*+\))",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"(?<!\()\bclient\s++explicitly\s++"
            r"(?:prefers?|preferred|requests?|requested|requires?|required|preference|requirement)s?\b"
            r"(?!\s*+\))",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"\bexplicitly\s++(?:requested|preferred|required)\s++by\s++"
            r"(?:the\s++)?(?:recruiter|hiring\s++manager|client)\b",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"\b(?:preferred|requested|required)\s++by\s++"
            r"(?:the\s++)?(?:recruiter|hiring\s++manager|client)\b",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "clause",
    ),
    (
        re.compile(
            r"\b(?:role|explicit|gender)\s++(?:preference|requirement)s?\s*+[:\-–](?=\s*+\S)",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"\(\s*+(?:recruiter|hiring\s++manager|role|client|explicit)\s++"
            r"(?:preference|requirement)s?\s*+\)",
            re.IGNORECASE,
        ),
        _ROLE_EXPLICIT_ALLOWED,
        "prefix",
    ),
    (
        re.compile(
            r"\b(?:(?:spoken|written)\s++)?language\s++"
            r"(?:requirement|preference|proficiency)s?\s*+[:\-–](?=\s*+\S)",
            re.IGNORECASE,
        ),
        _LANGUAGE_EXPLICIT_ALLOWED,
        "forward",
    ),
    (
        re.compile(
            r"\(\s*+(?:(?:spoken|written)\s++)?language\s++"
            r"(?:requirement|preference|proficiency)s?\s*+\)",
            re.IGNORECASE,
        ),
        _LANGUAGE_EXPLICIT_ALLOWED,
        "prefix",
    ),
)


def _raw_find_terms(text: str) -> list[tuple[str, str]]:
    if not text:
        return []
    if text.isascii():
        lowered = text.lower()
        return [
            (term, "protected attribute")
            for term, hint1, hint2, pattern in _PROTECTED_SEARCH_SPECS
            if hint1 in lowered and (not hint2 or hint2 in lowered) and pattern.search(text)
        ]
    if not _PROTECTED_PREFILTER_RE.search(text):
        return []
    return [
        (term, "protected attribute")
        for term, pattern in _PROTECTED_PATTERNS
        if pattern.search(text)
    ]


_NON_PREFIX_WINDOW = 16


def _has_non_prefix_before(clause: str, pos: int) -> bool:
    if pos < 4:
        return False
    ch = clause[pos - 1]
    if ch != "-" and not ch.isspace():
        return False
    wstart = max(0, pos - _NON_PREFIX_WINDOW)
    i = pos
    while i > wstart and clause[i - 1].isspace():
        i -= 1
    if i - wstart < 4 or clause[i - 1] != "-":
        return False
    return bool(_NON_PREFIX_RE.search(clause, wstart, pos))


def _explicit_pattern_possible(idx: int, clause: str, clause_lower: str) -> bool:
    if idx == 0:
        return "recruiter" in clause_lower or "hiring" in clause_lower
    if idx == 1:
        return "client" in clause_lower and "explicitly" in clause_lower
    if idx == 2:
        return "explicitly" in clause_lower and "by" in clause_lower
    if idx == 3:
        return "by" in clause_lower and (
            "recruiter" in clause_lower or "hiring" in clause_lower or "client" in clause_lower
        )
    if idx == 4:
        return (
            "role" in clause_lower or "explicit" in clause_lower or "gender" in clause_lower
        ) and ("preference" in clause_lower or "requirement" in clause_lower)
    if idx == 5:
        return (
            "(" in clause
            and ")" in clause
            and ("preference" in clause_lower or "requirement" in clause_lower)
        )
    if idx == 6:
        return "language" in clause_lower
    return "(" in clause and ")" in clause and "language" in clause_lower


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


def _build_parenthetical_index(
    clause: str,
) -> tuple[list[int], list[tuple[int, int]], list[int]] | None:
    """Return (opens, pairs, parent_idx) for matched parentheses in O(P), or None."""
    if "(" not in clause or ")" not in clause:
        return None
    raw_pairs: list[list[int]] = []
    open_stack: list[int] = []
    for match in _PAREN_RE.finditer(clause):
        idx = match.start()
        if match.group() == "(":
            open_stack.append(len(raw_pairs))
            raw_pairs.append([idx, -1])
        elif open_stack:
            raw_pairs[open_stack.pop()][1] = idx

    pairs = [(o, c) for o, c in raw_pairs if c != -1]
    if not pairs:
        return None
    opens = [o for o, _c in pairs]
    parent_idx = [-1] * len(pairs)
    active_stack: list[int] = []
    for idx, (o, _c) in enumerate(pairs):
        while active_stack and pairs[active_stack[-1]][1] <= o:
            active_stack.pop()
        parent_idx[idx] = active_stack[-1] if active_stack else -1
        active_stack.append(idx)
    return opens, pairs, parent_idx


def _enclosing_pair_at(
    paren_index: tuple[list[int], list[tuple[int, int]], list[int]] | None,
    pos: int,
) -> tuple[int, int] | None:
    if paren_index is None:
        return None
    opens, pairs, parent_idx = paren_index
    k = bisect_left(opens, pos) - 1
    while k >= 0:
        if pairs[k][1] > pos:
            return pairs[k]
        k = parent_idx[k]
    return None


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
        src_ascii = source.isascii()
        src_lower = ""
        if src_ascii:
            src_lower = source.lower()
            if (
                "gender" not in src_lower
                and "male" not in src_lower
                and "speaker" not in src_lower
            ):
                continue
        elif not _EXPLICIT_CANDIDATE_RE.search(source):
            continue
        has_split = "." in source or "," in source or ";" in source or "\n" in source
        clauses = _CLAUSE_SPLIT_RE.split(source) if has_split else (source,)
        for clause in clauses:
            if not clause:
                continue
            if has_split:
                is_ascii = clause.isascii()
                clause_lower = clause.lower() if is_ascii else ""
            else:
                is_ascii = src_ascii
                clause_lower = src_lower
            if is_ascii:
                possible_terms: set[str] | None = set()
                if "gender" not in allowed and "gender" in clause_lower:
                    possible_terms.add("gender")
                if "male" not in allowed and "male" in clause_lower:
                    possible_terms.add("male")
                if "female" not in allowed and "female" in clause_lower:
                    possible_terms.add("female")
                if (
                    "native speaker" not in allowed
                    and "native" in clause_lower
                    and "speaker" in clause_lower
                ):
                    possible_terms.add("native speaker")
                if not possible_terms:
                    continue
            else:
                if not clause.strip() or not _EXPLICIT_CANDIDATE_RE.search(clause):
                    continue
                possible_terms = None
            clause_len = len(clause)
            neg_checked = False
            first_neg_end: int | None = None
            enclosing_checked = False
            paren_index: tuple[list[int], list[tuple[int, int]], list[int]] | None = None
            full_clause_categories: set[frozenset[str]] = set()
            spans_by_category: dict[frozenset[str], list[tuple[int, int]]] = {}
            for pat_idx, (pattern, allowed_category, scope) in enumerate(
                _EXPLICIT_PATTERNS_BY_CATEGORY
            ):
                if allowed_category.issubset(allowed) or allowed_category in full_clause_categories:
                    continue
                if possible_terms is not None:
                    if not (allowed_category & possible_terms):
                        continue
                    if not _explicit_pattern_possible(pat_idx, clause, clause_lower):
                        continue
                for tmatch in pattern.finditer(clause):
                    if not neg_checked:
                        if not is_ascii or any(
                            hint in clause_lower for hint in _ASCII_NEGATION_HINTS
                        ):
                            neg_match = _NEGATION_RE.search(clause)
                            first_neg_end = neg_match.end() if neg_match else None
                        neg_checked = True
                    tstart = tmatch.start()
                    if first_neg_end is not None and first_neg_end <= tstart:
                        break
                    if _has_non_prefix_before(clause, tstart):
                        continue
                    if not enclosing_checked:
                        paren_index = _build_parenthetical_index(clause)
                        enclosing_checked = True
                    enclosing_pair = _enclosing_pair_at(paren_index, tstart)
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
                    if possible_terms is not None and term not in possible_terms:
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
    if isinstance(allowed_terms, (set, frozenset)) and allowed_terms <= _PROTECTED_SET:
        allowed = allowed_terms
    else:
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
