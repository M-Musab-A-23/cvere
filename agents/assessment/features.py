"""Evidence features: counts and durations taken from the claims, with no model involved.

This file is the whole of the hybrid mode's non-model half, laid out to be read top to bottom:
1. which claims are about a dimension (`ALIASES`),
2. what is measured about them (`Features`),
3. the rule tables that turn the measurements into a level (`*_RULES`),
4. the one rule that combines the checklist level with the feature level (`HYBRID_*`).
"""

import re
from dataclasses import asdict, dataclass, field
from datetime import date

from agents.verification.dates import parse_moment

from .claims import Claim
from .fallback import key_terms

# ---------------------------------------------------------------------------------------------
# 1. Which claims are about a dimension
# ---------------------------------------------------------------------------------------------
# A dimension is matched by the words in its name and key (see fallback.key_terms), each widened
# by the aliases below. Aliases are regular expressions that must start at a word boundary.
ALIASES: dict[str, list[str]] = {
    "python": [r"python"],
    "api": [r"apis?\b", r"rest\b", r"restful", r"endpoints?\b", r"fastapi", r"flask", r"graphql"],
    "postgresql": [r"postgres\w*", r"psql\b"],
    "git": [r"git\b", r"github", r"gitlab", r"pull requests?", r"merge requests?"],
    "docker": [r"docker\w*", r"containers?\b", r"containeris\w*", r"containeriz\w*", r"compose\b"],
    "cloud": [r"cloud", r"aws\b", r"gcp\b", r"azure", r"ec2\b", r"s3\b", r"lambda\b"],
    "teamwork": [
        r"teams?\b",
        r"teammates?",
        r"collaborat\w*",
        r"pair programming",
        r"code review",
        r"mentor\w*",
        r"group of",
        r"scrum",
        r"agile",
    ],
    "communication": [
        r"communicat\w*",
        r"documentation",
        r"documented",
        r"readme",
        r"runbooks?",
        r"design docs?",
        r"design documents?",
        r"guides?\b",
        r"present(?:ed|ing|ation|ations)\b",
        r"demo(?:s|ed)?\b",
        r"blog",
        r"talks?\b",
        r"spoke\b",
        r"articles?\b",
        r"stakeholders?",
    ],
}

SOURCE_ONLY_KINDS = {"skill"}  # claims that only name a thing
COURSE_KINDS = {"education", "certification"}  # claims about learning it, not using it
PROJECT_SECTION, EXPERIENCE_SECTION = "projects", "experience"
# A project counts as substantial when its description shows tests, deployment or real users.
SUBSTANTIAL = re.compile(
    r"(?<!no )\b(?:\d+|with|has|have)\s+(?:unit\s+)?tests?\b|\bdeployed\b|\bin production\b"
    r"|\bin use\b|\bused (?:by|at|on)\b|\bruns? (?:in|on)\b|\bhas run\b|\bpublished on\b",
    re.IGNORECASE,
)


def has_vocabulary(dimension: dict) -> bool:
    """True if the dimension's name matches a known topic in ALIASES, so that keyword matching can
    say which claims are about it. Otherwise (say, "Programming languages") it cannot."""
    return any(term in ALIASES for term in key_terms(dimension))


def dimension_patterns(dimension: dict) -> list[re.Pattern]:
    patterns = []
    for term in key_terms(dimension):
        for alias in ALIASES.get(term, [re.escape(term)]):
            patterns.append(re.compile(rf"(?<![\w+#]){alias}", re.IGNORECASE))
    return patterns


def claim_text(claim: Claim) -> str:
    """The text a claim is judged on: the claim itself plus a project's technologies."""
    extra = " ".join(claim.meta.get("technologies") or [])
    return f"{claim.text} {extra}".strip()


def relevant_claims(dimension: dict, claims: list[Claim]) -> list[Claim]:
    """Claims that mention the dimension. Whether they show it well is another matter."""
    patterns = dimension_patterns(dimension)
    return [c for c in claims if any(p.search(claim_text(c)) for p in patterns)]


# ---------------------------------------------------------------------------------------------
# 2. What is measured
# ---------------------------------------------------------------------------------------------
@dataclass
class Features:
    n_claims: int = 0  # relevant claims that are not contradicted
    n_sections: int = 0  # distinct sections those claims come from
    months: int = 0  # months of jobs whose description mentions it (overlaps counted once)
    n_projects: int = 0  # projects that mention it
    n_substantial_projects: int = 0  # ...and show tests, deployment or real users
    n_course_claims: int = 0  # education or certification claims that mention it
    skills_only: bool = False  # every relevant claim just names it
    supported_share: float | None = None  # share of those claims the CV itself supports
    contradicted_only: bool = False  # relevant claims exist but all are contradicted
    level: int | None = None  # the feature level, from the rule tables below
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def job_span(claim: Claim, today: date) -> tuple[int, int] | None:
    """First and last month (as year*12+month) of a job claim, or None when dates are unreadable.

    When both dates are only years, "2022 - 2025" counts as the three years between them; when
    one has a month, a bare year reads as January (start) or December (end)."""
    start = parse_moment(claim.meta.get("start"))
    end = parse_moment(claim.meta.get("end"))
    if end == "ongoing":
        end = (today.year, today.month)
    if not isinstance(start, tuple) or not isinstance(end, tuple):
        return None
    (start_year, start_month), (end_year, end_month) = start, end
    if start_month is None and end_month is None:
        first = start_year * 12 + 1
        last = first + 12 * (end_year - start_year) - 1
    else:
        first = start_year * 12 + (start_month or 1)
        last = end_year * 12 + (end_month or 12)
    return (first, last) if last >= first else None


def months_covered(spans: list[tuple[int, int]]) -> int:
    """Months in the union of the spans; both end months count."""
    total, current_end = 0, None
    for first, last in sorted(spans):
        if current_end is None or first > current_end:
            total += last - first + 1
            current_end = last
        elif last > current_end:
            total += last - current_end
            current_end = last
    return total


def extract_features(
    dimension: dict, claims: list[Claim], verdicts: dict[str, str], today: date
) -> Features:
    relevant = relevant_claims(dimension, claims)
    usable = [c for c in relevant if verdicts.get(c.id) != "contradicted"]
    features = Features(contradicted_only=bool(relevant) and not usable)
    if not usable:
        return features
    features.n_claims = len(usable)
    features.n_sections = len({c.section for c in usable})
    features.skills_only = all(c.kind in SOURCE_ONLY_KINDS for c in usable)
    features.supported_share = round(
        sum(verdicts.get(c.id) in ("supported", "partly_supported") for c in usable) / len(usable),
        2,
    )
    spans = [
        span
        for c in usable
        if c.section == EXPERIENCE_SECTION and (span := job_span(c, today)) is not None
    ]
    features.months = months_covered(spans)
    projects = [c for c in usable if c.section == PROJECT_SECTION]
    features.n_projects = len(projects)
    features.n_substantial_projects = sum(bool(SUBSTANTIAL.search(c.text)) for c in projects)
    features.n_course_claims = sum(c.kind in COURSE_KINDS for c in usable)
    features.level, features.reasons = feature_level(features)
    return features


# ---------------------------------------------------------------------------------------------
# 3. Rule tables: measurement -> level. Each row is (at least this much, gives this level);
#    the first row that fits wins, and the feature level is the highest level any table gives.
# ---------------------------------------------------------------------------------------------
MONTHS_RULES = [(18, 4), (6, 3), (1, 2)]  # months of jobs that mention it
SUBSTANTIAL_PROJECT_RULES = [(2, 4), (1, 3)]  # projects with tests, deployment or users
ANY_PROJECT_RULES = [(1, 2)]  # any project that mentions it
COURSE_RULES = [(1, 2)]  # coursework or a certificate that mentions it
BREADTH_RULES = [(3, 2)]  # distinct sections that mention it
SKILLS_ONLY_LEVEL = 1  # it is only named in a skills list
# Top level: both a long track record and repeated substantial work.
TOP_LEVEL = 5
TOP_MONTHS, TOP_SUBSTANTIAL_PROJECTS = 36, 2


def _lookup(rules: list[tuple[int, int]], value: int) -> int | None:
    return next((level for threshold, level in rules if value >= threshold), None)


def feature_level(f: Features) -> tuple[int | None, list[str]]:
    """The level the measurements alone support, with the reasons, or (None, []) if no usable
    claim mentions the dimension."""
    if f.n_claims == 0:
        return None, []
    candidates: list[tuple[int, str]] = []
    for level, why in (
        (_lookup(MONTHS_RULES, f.months), f"{f.months} months in jobs"),
        (
            _lookup(SUBSTANTIAL_PROJECT_RULES, f.n_substantial_projects),
            f"{f.n_substantial_projects} substantial project(s)",
        ),
        (_lookup(ANY_PROJECT_RULES, f.n_projects), f"{f.n_projects} project(s)"),
        (_lookup(COURSE_RULES, f.n_course_claims), "coursework or certificate"),
        (_lookup(BREADTH_RULES, f.n_sections), f"mentioned in {f.n_sections} sections"),
    ):
        if level is not None:
            candidates.append((level, why))
    if f.months >= TOP_MONTHS and f.n_substantial_projects >= TOP_SUBSTANTIAL_PROJECTS:
        candidates.append(
            (TOP_LEVEL, f"{f.months} months in jobs and {f.n_substantial_projects} projects")
        )
    if not candidates:
        return SKILLS_ONLY_LEVEL, ["named without any described use"]
    best = max(level for level, _ in candidates)
    return best, [why for level, why in candidates if level == best]


# ---------------------------------------------------------------------------------------------
# 4. Hybrid: the checklist level, nudged toward the feature level
# ---------------------------------------------------------------------------------------------
HYBRID_DISAGREEMENT = 2  # levels apart before the features are allowed to move the result
HYBRID_MAX_STEP = 1  # and then by at most this much
HYBRID_AGREEMENT_BONUS = 0.1  # added to confidence when the two give the same level


def hybrid_level(checklist: int | None, feature: int | None) -> tuple[int | None, str]:
    """Return the hybrid level and how it relates to the checklist level:
    "agree" (same level), "close" (one apart), "adjusted", or "unchecked" (one is missing)."""
    if checklist is None or feature is None:
        return checklist, "unchecked"
    gap = feature - checklist
    if gap == 0:
        return checklist, "agree"
    if abs(gap) < HYBRID_DISAGREEMENT:
        return checklist, "close"
    step = min(abs(gap), HYBRID_MAX_STEP)
    return checklist + (step if gap > 0 else -step), "adjusted"


def compute_features(
    dimensions: list[dict], claims: list[Claim], verdicts: dict[str, str], today: date
) -> dict[str, Features]:
    return {d["key"]: extract_features(d, claims, verdicts, today) for d in dimensions}
