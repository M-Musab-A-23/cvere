"""Initial verdicts for each claim, using only the CV itself. No model.

All rules live in RULES, one function per claim kind, so a later stage (M5, external checks) can
replace a verdict by calling `override`. Unverifiable never means false and is never scored low.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from .claims import Claim

VERIFIED_BY = "cv_internal"

# Confidence in the verdict itself, 0 to 1. One place to tune.
CONFIDENCE = {
    "skill_mentioned": 0.6,
    "skill_mentioned_often": 0.7,
    "skill_unmentioned": 0.3,
    "dates_contradict": 0.8,
    "dates_missing": 0.3,
    "dates_ok": 0.3,
    "link_present": 0.5,
    "no_link": 0.3,
    "link_claim": 0.3,
}

_MONTH_NAMES = [
    ("jan", "january"),
    ("feb", "february"),
    ("mar", "march"),
    ("apr", "april"),
    ("may",),
    ("jun", "june"),
    ("jul", "july"),
    ("aug", "august"),
    ("sep", "sept", "september"),
    ("oct", "october"),
    ("nov", "november"),
    ("dec", "december"),
]
_MONTHS = {name: i for i, names in enumerate(_MONTH_NAMES, start=1) for name in names}
_ONGOING = re.compile(
    r"^\W*(present|current|currently|now|ongoing|to date|till date|today)\W*$", re.IGNORECASE
)
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_NUMERIC_MONTH = re.compile(r"(?<!\d)(0?[1-9]|1[0-2])\s*[/.-]\s*((?:19|20)\d{2})(?!\d)")
_ISO_MONTH = re.compile(r"((?:19|20)\d{2})\s*[/-]\s*(0?[1-9]|1[0-2])(?!\d)")
_NON_FULL_TIME = re.compile(r"intern|part[- ]?time|freelance|contract|volunteer", re.IGNORECASE)


@dataclass
class Corroboration:
    verdict: str
    confidence: float
    reason: str
    notes: list[str] = field(default_factory=list)
    verified_by: str = VERIFIED_BY


@dataclass
class Context:
    claims: list[Claim]
    today: date


# ---------- dates ----------
Moment = tuple[int, int | None]  # (year, month, or None when only the year is known)


def parse_moment(raw: str | None) -> Moment | str | None:
    """A (year, month) pair, "ongoing" for present/current, or None if no date can be read."""
    if not raw or not raw.strip():
        return None
    if _ONGOING.match(raw):
        return "ongoing"
    if m := _ISO_MONTH.search(raw):
        return int(m.group(1)), int(m.group(2))
    if m := _NUMERIC_MONTH.search(raw):
        return int(m.group(2)), int(m.group(1))
    year = _YEAR.search(raw)
    if not year:
        return None
    for word in re.findall(r"[A-Za-z]+", raw):
        if (month := _MONTHS.get(word.lower())) is not None:
            return int(year.group(1)), month
    return int(year.group(1)), None


def _before(a: Moment, b: Moment) -> bool:
    """True if a is strictly before b, comparing months only when both are known."""
    if a[1] is not None and b[1] is not None:
        return a < b
    return a[0] < b[0]


def _after_today(moment: Moment, today: date) -> bool:
    if moment[1] is None:
        return moment[0] > today.year
    return moment > (today.year, today.month)


def _span(claim: Claim) -> tuple[Moment | None, Moment | str | None]:
    start = parse_moment(claim.meta.get("start"))
    return (start if isinstance(start, tuple) else None), parse_moment(claim.meta.get("end"))


def _resolved_span(claim: Claim, today: date) -> tuple[Moment, Moment] | None:
    start, end = _span(claim)
    if end == "ongoing":
        end = (today.year, today.month)
    if start is None or not isinstance(end, tuple):
        return None
    return start, end


def _overlap_notes(claim: Claim, ctx: Context) -> list[str]:
    """Overlapping jobs are allowed, but worth a note for the recruiter."""
    if claim.kind != "experience" or _NON_FULL_TIME.search(claim.meta.get("title", "")):
        return []
    mine = _resolved_span(claim, ctx.today)
    if mine is None:
        return []
    notes = []
    for other in ctx.claims:
        if other is claim or other.kind != "experience":
            continue
        if _NON_FULL_TIME.search(other.meta.get("title", "")):
            continue
        theirs = _resolved_span(other, ctx.today)
        if theirs is None:
            continue
        # overlap of more than a month, so handovers between jobs are not reported
        latest_start, earliest_end = max(mine[0], theirs[0]), min(mine[1], theirs[1])
        if latest_start[1] is None or earliest_end[1] is None:
            overlaps = earliest_end[0] > latest_start[0]
        else:
            months = (earliest_end[0] - latest_start[0]) * 12 + earliest_end[1] - latest_start[1]
            overlaps = months > 1
        if overlaps:
            notes.append(f"Dates overlap with {other.id}; allowed, shown for the recruiter")
    return notes


def _dated_entry(claim: Claim, ctx: Context) -> Corroboration:
    start, end = _span(claim)
    ongoing = end == "ongoing"
    end_moment = end if isinstance(end, tuple) else None
    notes = _overlap_notes(claim, ctx)
    if start is not None and end_moment is not None and _before(end_moment, start):
        return Corroboration(
            "contradicted",
            CONFIDENCE["dates_contradict"],
            "The end date is before the start date.",
            notes,
        )
    if end_moment is not None and _after_today(end_moment, ctx.today):
        if claim.kind == "education":
            # An expected graduation date is normal for a current student.
            return Corroboration(
                "partly_supported",
                CONFIDENCE["dates_missing"],
                "The end date is in the future; read as an expected completion date.",
                [*notes, "Expected completion date"],
            )
        return Corroboration(
            "contradicted",
            CONFIDENCE["dates_contradict"],
            "The end date is in the future.",
            notes,
        )
    if start is None or (end_moment is None and not ongoing):
        return Corroboration(
            "partly_supported",
            CONFIDENCE["dates_missing"],
            "A start or end date is missing or cannot be read.",
            notes,
        )
    return Corroboration(
        "unverifiable",
        CONFIDENCE["dates_ok"],
        "Dates are consistent, but nothing in the CV can confirm the entry; external check needed.",
        notes,
    )


# ---------- other kinds ----------
def _mentions(skill: str, text: str) -> bool:
    flags = 0 if len(skill) <= 3 else re.IGNORECASE
    return re.search(rf"(?<![\w+#.]){re.escape(skill)}(?![\w+#])", text, flags) is not None


def _skill(claim: Claim, ctx: Context) -> Corroboration:
    skill = claim.meta["skill"]
    where = []
    for other in ctx.claims:
        if other.kind == "experience":
            haystack = f"{other.meta.get('title', '')} {other.meta.get('description', '')}"
        elif other.kind == "project":
            techs = " ".join(other.meta.get("technologies", []))
            haystack = f"{other.meta.get('description', '')} {techs}"
        else:
            continue
        if _mentions(skill, haystack):
            where.append(other.id)
    if where:
        key = "skill_mentioned_often" if len(where) > 1 else "skill_mentioned"
        return Corroboration(
            "supported",
            CONFIDENCE[key],
            f"The skill is mentioned in {', '.join(where)}.",
            [f"Mentioned in: {', '.join(where)}"],
        )
    return Corroboration(
        "unverifiable",
        CONFIDENCE["skill_unmentioned"],
        "The skill is listed but not mentioned in any experience or project description.",
    )


def _linked(claim: Claim, ctx: Context) -> Corroboration:
    if claim.meta.get("link"):
        return Corroboration(
            "partly_supported",
            CONFIDENCE["link_present"],
            "A link is given; its content has not been checked.",
        )
    return Corroboration(
        "unverifiable", CONFIDENCE["no_link"], "No link or other evidence is given in the CV."
    )


def _link(claim: Claim, ctx: Context) -> Corroboration:
    return Corroboration(
        "unverifiable",
        CONFIDENCE["link_claim"],
        "A link listed in the CV; whether it exists and what it holds is checked externally.",
    )


# Claim kind -> rule. Add or replace entries here; nothing else decides a verdict.
RULES: dict[str, Callable[[Claim, Context], Corroboration]] = {
    "skill": _skill,
    "education": _dated_entry,
    "experience": _dated_entry,
    "project": _linked,
    "certification": _linked,
    "publication": _linked,
    "link": _link,
}


def corroborate(claims: list[Claim], today: date | None = None) -> dict[str, Corroboration]:
    """Initial verdict per claim id."""
    ctx = Context(claims=claims, today=today or date.today())
    return {claim.id: RULES[claim.kind](claim, ctx) for claim in claims}


def override(
    result: Corroboration, verdict: str, confidence: float, reason: str, verified_by: str
) -> Corroboration:
    """A later stage replaces the verdict, keeping earlier notes. Used by M5."""
    return Corroboration(
        verdict, confidence, reason, [*result.notes, f"Previously {result.verdict}"], verified_by
    )
