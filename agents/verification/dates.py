"""Date checks on education and experience entries. No network, so they run in every mode except
"off". They moved here from the CV-only corroboration so all external and internal checks share
one shape.

A date problem is a contradiction only when the dates themselves disagree: an end before the
start, or an end in the future for a job (a future end for a degree reads as an expected
completion date). Missing or unreadable dates are "partly_supported", never "contradicted".
"""

import re
from datetime import date

from agents.assessment.claims import Claim

from .base import VerificationResult, unverifiable

NAME = "date_consistency"

CONFIDENCE = {"dates_contradict": 0.8, "dates_missing": 0.3, "dates_ok": 0.3}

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


def _overlap_notes(claim: Claim, claims: list[Claim], today: date) -> list[str]:
    """Overlapping jobs are allowed, but worth a note for the recruiter."""
    if claim.kind != "experience" or _NON_FULL_TIME.search(claim.meta.get("title", "")):
        return []
    mine = _resolved_span(claim, today)
    if mine is None:
        return []
    notes = []
    for other in claims:
        if other is claim or other.kind != "experience":
            continue
        if _NON_FULL_TIME.search(other.meta.get("title", "")):
            continue
        theirs = _resolved_span(other, today)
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


def check_dates(claim: Claim, claims: list[Claim], today: date) -> VerificationResult:
    start, end = _span(claim)
    ongoing = end == "ongoing"
    end_moment = end if isinstance(end, tuple) else None
    notes = _overlap_notes(claim, claims, today)
    if start is not None and end_moment is not None and _before(end_moment, start):
        return VerificationResult(
            "contradicted",
            CONFIDENCE["dates_contradict"],
            "The end date is before the start date.",
            notes=notes,
        )
    if end_moment is not None and _after_today(end_moment, today):
        if claim.kind == "education":
            # An expected graduation date is normal for a current student.
            return VerificationResult(
                "partly_supported",
                CONFIDENCE["dates_missing"],
                "The end date is in the future; read as an expected completion date.",
                notes=[*notes, "Expected completion date"],
            )
        return VerificationResult(
            "contradicted",
            CONFIDENCE["dates_contradict"],
            "The end date is in the future.",
            notes=notes,
        )
    if start is None or (end_moment is None and not ongoing):
        return VerificationResult(
            "partly_supported",
            CONFIDENCE["dates_missing"],
            "A start or end date is missing or cannot be read.",
            notes=notes,
        )
    return unverifiable(
        "Dates are consistent, but nothing in the CV can confirm the entry; external check needed.",
        CONFIDENCE["dates_ok"],
        notes=notes,
    )


class DateConsistencyVerifier:
    name = NAME
    needs_network = False

    def applies_to(self, claim: Claim) -> bool:
        return claim.kind in ("education", "experience")

    def verify(self, claim, context):
        return check_dates(claim, context.claims, context.today)
