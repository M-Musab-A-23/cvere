"""Deterministic rubric quality, observability, evidence feasibility, and overlap checks."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, get_args

from .schema import Dimension, EvidenceSource, RubricDraft

# Vague adjective patterns that make anchors non-observable (penalty triggers)
_VAGUE_PATTERNS = re.compile(
    r"\b(good|excellent|strong|proficient|familiar|knowledge of|"
    r"understanding of|experience with)\b",
    re.IGNORECASE,
)

# Observable evidence patterns that make anchors concrete (reward triggers)
_OBSERVABLE_PATTERNS = re.compile(
    r"\b(\d+\s*(years?|months?)|published|deployed|maintained|built|architected|"
    r"project|repository|pipeline|cluster|certification|conference|journal|course|"
    r"tests?|CI/CD|kubernetes|docker|terraform|aws|gcp|azure)\b",
    re.IGNORECASE,
)

OBSERVABILITY_MIN_THRESHOLD = 0.45
OVERLAP_SIMILARITY_THRESHOLD = 0.5

CANONICAL_EVIDENCE_SOURCES: tuple[EvidenceSource, ...] = get_args(EvidenceSource)


@dataclass(frozen=True)
class EvidenceCapability:
    """Verification capability metadata for a canonical rubric evidence source."""

    source: EvidenceSource
    module: str
    capability: str
    automated: bool
    description: str


EVIDENCE_CAPABILITY_REGISTRY: dict[EvidenceSource, EvidenceCapability] = {
    "cv": EvidenceCapability(
        "cv",
        "M3",
        "parsed_cv",
        True,
        "Parsed CV claims and profile sections.",
    ),
    "links": EvidenceCapability(
        "links",
        "M5",
        "link_verification",
        True,
        "External link and portfolio verification.",
    ),
    "code_repos": EvidenceCapability(
        "code_repos",
        "M5",
        "github_verification",
        True,
        "GitHub profile and repository verification.",
    ),
    "publications": EvidenceCapability(
        "publications",
        "M5",
        "publication_verification",
        True,
        "Crossref and arXiv publication verification.",
    ),
    "certifications": EvidenceCapability(
        "certifications",
        "M5",
        "certificate_verification",
        True,
        "Certificate and credential page verification.",
    ),
    "interview": EvidenceCapability(
        "interview",
        "M7",
        "interview_kit",
        False,
        "Structured hiring-panel interview kit probes.",
    ),
}

_SOFT_TERMS: tuple[str, ...] = (
    "communication",
    "teamwork",
    "collaboration",
    "attitude",
    "soft_skill",
)
_BEHAVIORAL_TERMS: tuple[str, ...] = (
    *_SOFT_TERMS,
    "interpersonal",
    "stakeholder",
    "leadership",
    "mentor",
    "mentoring",
    "mentorship",
    "coaching",
    "negotiation",
    "conflict",
    "empathy",
    "adaptability",
    "rapport",
    "etiquette",
    "bedside",
    "presentation",
    "listening",
    "patience",
    "initiative",
    "accountability",
    "team_player",
    "self_motivated",
)
_LANGUAGE_EXEMPT_TERMS: frozenset[str] = frozenset(
    {
        "english",
        "spanish",
        "french",
        "german",
        "mandarin",
        "arabic",
        "bilingual",
        "language",
        "fluency",
    }
)
_NON_TECHNICAL_RE = re.compile(r"\bnon[- ]technical\b", re.IGNORECASE)
_STRICT_TECH_LANGUAGE_TOKENS: frozenset[str] = frozenset(
    {
        "programming",
        "scripting",
        "query",
        "markup",
        "assembly",
        "compiler",
        "compilers",
        "nlp",
        "dsl",
        "syntax",
        "runtime",
        "bytecode",
        "firmware",
        "kernel",
        "embedded",
    }
)
_KEY_NAME_TECH_LANGUAGE_TOKENS: frozenset[str] = frozenset(
    {
        "c",
        "r",
        "systems",
        "statistics",
        "statistical",
        "typed",
        "functional",
        "object",
        "oriented",
        "shell",
        "cli",
        "regex",
        "formal",
    }
)
_TECH_LANGUAGE_DESC_RE = re.compile(
    r"\b(?:(?:c|r)\s+(?:language|programming|compiler|syntax|runtime|code|statistical|statistics)|"
    r"systems\s+programming|"
    r"object[- ]oriented|functional\s+programming|"
    r"formal\s+(?:methods|verification|specification)|shell\s+scripting)\b",
    re.IGNORECASE,
)
_TEACHING_TERMS: tuple[str, ...] = (
    "teaching",
    "lecturing",
    "lecture",
    "pedagogy",
    "pedagogical",
    "advising",
    "student_advising",
    "classroom",
    "instruction",
    "instructional",
    "facilitation",
    "curriculum",
    "mentoring",
)
_STRICT_TECH_COMM_TOKENS: frozenset[str] = frozenset(
    {
        "ipc",
        "radio",
        "modem",
        "kernel",
        "firmware",
        "hardware",
        "socket",
        "sockets",
        "microservice",
        "microservices",
        "rpc",
        "grpc",
        "http",
        "tcp",
        "udp",
        "serial",
        "wireless",
        "satellite",
        "telecom",
        "telecommunications",
    }
)
_TECH_PROTOCOL_RE = re.compile(
    r"\b(?:network|routing|communication|ipc|radio|modem|serial|tcp|udp|http|rpc|grpc|"
    r"wireless|transport|wire)\s+protocols?\b",
    re.IGNORECASE,
)
_TECH_COMM_CONTEXT: frozenset[str] = frozenset(
    {
        "data",
        "network",
        "networks",
        "service",
        "services",
        "system",
        "systems",
        "inter_service",
        "interservice",
        "microservice",
        "microservices",
        "process",
        "processes",
        "technical",
        "bus",
        "hardware",
        "protocol",
        "protocols",
        "ipc",
        "radio",
        "modem",
        "kernel",
        "firmware",
        "socket",
        "sockets",
        "wireless",
        "satellite",
        "telecom",
        "telecommunications",
    }
)
_TECH_SERVICE_COMM_RE = re.compile(
    r"(?:^|_)(?:inter_service|micro_services?|service_to_service|service_mesh|web_services?)(?:_|$)"
)

_CODE_CUE_RE = re.compile(
    r"(?:"
    r"\b(?:code|coding|software|programming|python|java|javascript|typescript|golang|rust|"
    r"(?:c|r)\s+"
    r"(?:language|programming|services?|backends?|concurrency|modules?|routines?)|"
    r"node\.js|react\.js|reactjs|django|flask|fastapi|sql|postgresql|mysql|"
    r"mongodb|redis|api|rest\s+(?:api|apis|endpoints?|services?|architecture|web)|"
    r"graphql|rpc|grpc|"
    r"backend|frontend|"
    r"full[- ]?stack|git|github|gitlab|bitbucket|docker|kubernetes|terraform|pulumi|ansible|"
    r"ci/cd|jenkins|github\s+actions|aws|gcp|azure|linux|bash|pytorch|tensorflow|"
    r"scikit-learn|pandas|numpy|spark|kafka|airflow|dbt|testing|tests|automation|tooling|"
    r"infrastructure|devops|sre|mlops|observability|prometheus|grafana|opa|rego|vllm|cuda|"
    r"software\s+engineer\w*|developer|open[- ]?source|machine\s+learning|deep\s+learning|"
    r"artificial\s+intelligence|computer\s+vision|hugging\s*face|ruby|kotlin|swiftui|scala)\b"
    r"|\bc(?:\+\+(?:\d+)?|#)(?!\w)"
    r"|\.net\b"
    r"|(?<!-)(?<!\bto\s)\bgo\s+(?:language|programming|services?|backends?|concurrency|modules?|"
    r"routines?|code|apis?|microservices?)\b"
    r"|(?-i:\b(?:in|using|writes?|builds?|develops?)\s+(?:in\s+)?Go\b)(?!-)(?!\s+[Ll]ive\b)"
    r"|(?<!-)(?-i:\bGo\b)(?=\s*\))"
    r"|(?-i:\bGo\b)(?=(?:\s*[,/&]\s*|\s+(?:and|or)\s+)"
    r"(?:Python|Rust|Java|C\+\+|C#|TypeScript|JavaScript|Elixir|Kotlin|Scala|Ruby|SQL|"
    r"Docker|Kubernetes)(?!\w))"
    r"|(?:(?:\b(?:Python|Rust|Java|TypeScript|JavaScript|Elixir|Kotlin|Scala|Ruby|SQL|"
    r"Docker|Kubernetes)|\bc(?:\+\+(?:\d+)?|#)))(?:\s*[,/&]\s*|\s+(?:and|or)\s+)(?-i:Go)\b"
    r"|\breact\s+(?:hooks?|components?|redux|router|native|frontend|ui|typescript|javascript)\b"
    r"|(?-i:\b(?:in|using|writes?|builds?|develops?)\s+(?:in\s+)?React\b)(?!-)"
    r"|(?<!-)(?-i:\bReact\b)(?=\s*\))"
    r"|(?-i:\bReact\b)(?=(?:\s*[,/&]\s*|\s+(?:and|or)\s+)"
    r"(?:TypeScript|JavaScript|Vue|Angular|Next\.js|Node|Redux|HTML|CSS)(?!\w))"
    r"|\b(?:TypeScript|JavaScript|Vue|Angular|Next\.js|Node|Redux|HTML|CSS)"
    r"(?:\s*[,/&]\s*|\s+(?:and|or)\s+)(?-i:React)\b"
    r"|\bswift\s+(?:ios|macos|xcode|programming|language|concurrency|packages?|code|"
    r"developer|engineer)\b"
    r"|(?-i:\b(?:in|using|writes?|builds?|develops?)\s+(?:in\s+)?Swift\b)(?!-)"
    r"|(?<!-)(?-i:\bSwift\b)(?=\s*\))"
    r"|(?-i:\bSwift\b)(?=(?:\s*[,/&]\s*|\s+(?:and|or)\s+)"
    r"(?:Objective-C|Kotlin|iOS|Xcode|UIKit|SwiftUI)(?!\w))"
    r"|\b(?:Objective-C|Kotlin|iOS|Xcode|UIKit|SwiftUI)"
    r"(?:\s*[,/&]\s*|\s+(?:and|or)\s+)(?-i:Swift)\b"
    r"|(?-i:\bRESTful\b)"
    r"|\b(?:builds?|designs?|develops?|exposes?|implements?)\s+(?-i:\bREST\b)\b"
    r")",
    re.IGNORECASE,
)
_PUBLICATION_CUE_RE = re.compile(
    r"\b(?:publications?|journals?|"
    r"(?:academic|scientific|research|peer[- ]reviewed|ieee|acm|scholarly)\s+conferences?|"
    r"conferences?\s+(?:and\s+journals?|proceedings|papers?)|"
    r"(?:research|academic|published|journal|conference|peer[- ]reviewed|"
    r"scientific|scholarly|white|ieee|acm)\s+papers?|"
    r"(?:independent|academic|scientific|published|peer[- ]reviewed|"
    r"funded|grant[- ]funded|original)\s+research|"
    r"research\s+(?:grants?|papers?|projects?|output|publications?|agenda|program|"
    r"track|fellow|scientist|faculty|professor|experience)|"
    r"publish(?:ed|ing)?\s+(?:in|papers?|articles?|research|journals?|findings|studies|work)|"
    r"ieee|acm|neurips|icml|iclr|acl|emnlp|"
    r"(?:research|nsf|nih|erc|eu|federal|academic|competitive|funding|seed|external)\s+grants?|"
    r"grants?\s+(?:and\s+funding|writing|proposals?|awards?|funded|administration)|"
    r"(?:research|academic|external|grant|nsf|nih|erc|eu|federal|competitive|seed)\s+funding|"
    r"funding\s+(?:grants?|proposals?|awards?|track\s+record)|"
    r"grant[- ]funded|thesis|dissertation|citations?|"
    r"peer[- ]reviewed|post[- ]?doc|ph\.?d|doctor(?:ate|al)|arxiv|crossref|doi|preprint|"
    r"scholar|faculty|professor|tenure)\b",
    re.IGNORECASE,
)
_CERTIFICATION_CUE_RE = re.compile(
    r"\b(?:certif\w*|licen[cs]\w*|credential\w*|cissp|cism|ceh|pmp|cpa|cka|ckad|cks|"
    r"hipaa|osha|soc\s*2|compliance|audit\w*|accredit\w*|rn|bls|acls|degree|bachelor\w*|"
    r"master\w*|ph\.?d|doctor(?:ate|al)|diploma|mba|clearance|ts/sci|registered\s+nurse|"
    r"cna|lpn|cdl)\b",
    re.IGNORECASE,
)
_TENURE_TECH_RE = re.compile(
    r"(?:"
    r"\b(?:\d+\s*\+?\s*(?:years?|yrs?)|sql|api|apis|"
    r"rest\s+(?:api|apis|endpoints?|services?|architecture|web)|"
    r"grpc|database|databases|cloud|algorithm|algorithms|system\s+design|architecture|"
    r"devops|sre|mlops|security|testing|ehr|erp|accounting|spreadsheet|"
    r"microsoft\s+excel|excel\s+(?:macros?|vba|formulas?|spreadsheets?|pivot|tables?|charts?|"
    r"dashboards?|models?|modeling|reporting|skills?|proficiency))\b"
    r"|(?-i:\b(?:in|using)\s+Excel\b)(?!-)"
    r"|(?<!-)(?-i:\bExcel\b)(?=\s*\))"
    r"|(?-i:\bExcel\b)(?=(?:\s*[,/&]\s*|\s+(?:and|or)\s+)"
    r"(?:SQL|Power\s*BI|Tableau|Sheets|Word|PowerPoint)(?!\w))"
    r"|\b(?:SQL|Power\s*BI|Tableau|Sheets|Word|PowerPoint)"
    r"(?:\s*[,/&]\s*|\s+(?:and|or)\s+)(?-i:Excel)\b"
    r"|(?-i:\bRESTful\b)"
    r"|\b(?:builds?|designs?|develops?|exposes?|implements?)\s+(?-i:\bREST\b)\b"
    r")",
    re.IGNORECASE,
)

_GENERIC_QUALITY_WORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "across",
        "using",
        "our",
        "your",
        "their",
        "will",
        "have",
        "has",
        "are",
        "was",
        "were",
        "can",
        "able",
        "work",
        "working",
        "role",
        "position",
        "candidate",
        "team",
        "related",
        "field",
        "equivalent",
        "other",
        "such",
        "including",
        "based",
        "well",
        "assesses",
        "evaluates",
        "verifies",
        "demonstrated",
        "capability",
        "minimum",
        "requirement",
        "preferred",
        "qualification",
        "responsibility",
        "execution",
        "relevant",
        "practical",
    }
)


def score_anchor_observability(anchor_text: str) -> float:
    """Score 0-1 how observable an anchor description is.

    Penalises vague adjectives; rewards concrete evidence references.
    """
    if not anchor_text or len(anchor_text) < 10:
        return 0.0
    vague_hits = len(_VAGUE_PATTERNS.findall(anchor_text))
    observable_hits = len(_OBSERVABLE_PATTERNS.findall(anchor_text))
    score = 0.5
    score -= vague_hits * 0.15
    score += observable_hits * 0.1
    return max(0.0, min(1.0, score))


def score_dimension_observability(dim: Dimension) -> float:
    """Return the mean anchor observability score across a dimension's anchors."""
    if not dim.anchors:
        return 0.0
    scores = [score_anchor_observability(anchor.description) for anchor in dim.anchors]
    return round(sum(scores) / len(scores), 4)


def _normalize_dim_tokens(
    key: str, name: str, description: str = ""
) -> tuple[list[str], list[str], str, str, str]:
    key_name_clean = _NON_TECHNICAL_RE.sub(
        "nontechnical", f"{key.replace('_', ' ')} {name}".lower()
    )
    desc_clean = _NON_TECHNICAL_RE.sub("nontechnical", description.lower())
    tokens = re.findall(r"[a-z0-9]+", key_name_clean)
    desc_tokens = re.findall(r"[a-z0-9]+", desc_clean)
    norm = "_".join(tokens)
    all_norm = "_".join([*tokens, *desc_tokens])
    return tokens, desc_tokens, norm, all_norm, desc_clean


def _is_behavioral_or_soft_dim(key: str, name: str, description: str = "") -> bool:
    tokens, desc_tokens, norm, all_norm, desc_clean = _normalize_dim_tokens(key, name, description)
    if not tokens:
        return False
    token_set = set(tokens)
    all_tokens = token_set | set(desc_tokens)
    if token_set & _LANGUAGE_EXEMPT_TERMS:
        return False
    matched = [
        term for term in _BEHAVIORAL_TERMS if re.search(rf"(?:^|_){re.escape(term)}s?(?:_|$)", norm)
    ]
    if not matched:
        return False
    if matched == ["communication"] and (
        (token_set & _TECH_COMM_CONTEXT)
        or (all_tokens & _STRICT_TECH_COMM_TOKENS)
        or _TECH_SERVICE_COMM_RE.search(all_norm)
        or _TECH_PROTOCOL_RE.search(desc_clean)
        or _TECH_PROTOCOL_RE.search(" ".join(tokens))
    ):
        return False
    return True


def _is_interview_verifiable_dim(key: str, name: str, description: str = "") -> bool:
    """Return True if a dimension can be validly verified via interview alone."""
    if _is_behavioral_or_soft_dim(key, name, description):
        return True
    tokens, desc_tokens, norm, all_norm, desc_clean = _normalize_dim_tokens(key, name, description)
    if not tokens:
        return False
    token_set = set(tokens)
    all_tokens = token_set | set(desc_tokens)

    if (
        (all_tokens & _STRICT_TECH_COMM_TOKENS)
        or _TECH_SERVICE_COMM_RE.search(all_norm)
        or _TECH_PROTOCOL_RE.search(desc_clean)
        or _TECH_PROTOCOL_RE.search(" ".join(tokens))
    ):
        return False

    if token_set & _LANGUAGE_EXEMPT_TERMS:
        return not (
            (all_tokens & _STRICT_TECH_LANGUAGE_TOKENS)
            or (token_set & _KEY_NAME_TECH_LANGUAGE_TOKENS)
            or _TECH_LANGUAGE_DESC_RE.search(desc_clean)
        )

    return any(re.search(rf"(?:^|_){re.escape(term)}s?(?:_|$)", norm) for term in _TEACHING_TERMS)


def _has_technical_or_credential_cues(text: str) -> bool:
    return bool(
        _CODE_CUE_RE.search(text)
        or _PUBLICATION_CUE_RE.search(text)
        or _CERTIFICATION_CUE_RE.search(text)
        or _TENURE_TECH_RE.search(text)
    )


def _extract_dim_fields(
    dim: Dimension | Mapping[str, Any],
) -> tuple[str, str, str, list[str]]:
    if isinstance(dim, Dimension):
        return dim.key, dim.name, dim.description, [str(s) for s in dim.evidence_sources]
    raw_sources = dim.get("evidence_sources")
    if isinstance(raw_sources, (list, tuple)):
        sources = [str(s) for s in raw_sources]
    elif raw_sources is None:
        sources = []
    else:
        sources = [str(raw_sources)]
    return (
        str(dim.get("key") or ""),
        str(dim.get("name") or ""),
        str(dim.get("description") or ""),
        sources,
    )


def check_evidence_feasibility(
    dim: Dimension | Mapping[str, Any],
    *,
    jd_text: str = "",
) -> list[str]:
    """Return deterministic evidence feasibility issue codes for a dimension."""
    key, name, description, raw_sources = _extract_dim_fields(dim)
    if not raw_sources:
        return ["empty_evidence_sources"]

    reasons: list[str] = []
    valid_sources: list[str] = []
    for raw in raw_sources:
        src = raw.strip()
        if src not in EVIDENCE_CAPABILITY_REGISTRY:
            reasons.append(f"unknown_evidence_source:{src}")
        else:
            valid_sources.append(src)

    dim_text = f"{key.replace('_', ' ')} {name} {description}".strip()
    if valid_sources and set(valid_sources) == {"interview"}:
        if _has_technical_or_credential_cues(dim_text) or not _is_interview_verifiable_dim(
            key, name, description
        ):
            reasons.append("interview_only_technical_or_credential")

    combined = f"{dim_text}\n{jd_text}".strip()
    cue_checks: tuple[tuple[str, re.Pattern[str]], ...] = (
        ("code_repos", _CODE_CUE_RE),
        ("publications", _PUBLICATION_CUE_RE),
        ("certifications", _CERTIFICATION_CUE_RE),
    )
    seen_valid = set(valid_sources)
    for src_name, cue_re in cue_checks:
        if src_name in seen_valid and not cue_re.search(combined):
            reasons.append(f"missing_domain_cue:{src_name}")

    return reasons


def evidence_infeasible(
    dim: Dimension | Mapping[str, Any],
    *,
    jd_text: str = "",
) -> bool:
    """Return True when a dimension's evidence_sources cannot be supported by M3/M5/M7."""
    return bool(check_evidence_feasibility(dim, jd_text=jd_text))


def _quality_tokens(text: str) -> set[str]:
    raw_tokens = re.findall(r"[a-z0-9]+", text.lower())
    out: set[str] = set()
    for token in raw_tokens:
        if len(token) < 3 or token in _GENERIC_QUALITY_WORDS:
            continue
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            singular = token[:-1]
            if singular not in _GENERIC_QUALITY_WORDS:
                out.add(singular)
                continue
        out.add(token)
    return out


@dataclass(frozen=True)
class DimensionOverlap:
    """Pairwise semantic overlap finding between two rubric dimensions."""

    dim_a: str
    dim_b: str
    similarity: float
    shared_terms: tuple[str, ...]


def compute_dimension_overlap(
    dimensions: Sequence[Dimension],
    *,
    threshold: float = OVERLAP_SIMILARITY_THRESHOLD,
) -> list[DimensionOverlap]:
    """Identify pairs of dimensions whose labels or descriptions overlap excessively."""
    findings: list[DimensionOverlap] = []
    n = len(dimensions)
    for i in range(n):
        dim_i = dimensions[i]
        label_i = _quality_tokens(f"{dim_i.key.replace('_', ' ')} {dim_i.name}")
        full_i = _quality_tokens(f"{dim_i.key.replace('_', ' ')} {dim_i.name} {dim_i.description}")
        norm_i = dim_i.name.strip().casefold()
        for j in range(i + 1, n):
            dim_j = dimensions[j]
            label_j = _quality_tokens(f"{dim_j.key.replace('_', ' ')} {dim_j.name}")
            full_j = _quality_tokens(
                f"{dim_j.key.replace('_', ' ')} {dim_j.name} {dim_j.description}"
            )
            norm_j = dim_j.name.strip().casefold()

            label_union = label_i | label_j
            label_jaccard = (len(label_i & label_j) / len(label_union)) if label_union else 0.0

            shared_full = full_i & full_j
            full_union = full_i | full_j
            full_jaccard = (len(shared_full) / len(full_union)) if full_union else 0.0

            if norm_i and norm_i == norm_j:
                similarity = 1.0
            elif len(shared_full) >= 2 or label_jaccard >= threshold:
                similarity = max(label_jaccard, full_jaccard)
            else:
                similarity = label_jaccard

            if similarity >= threshold or (norm_i and norm_i == norm_j):
                findings.append(
                    DimensionOverlap(
                        dim_a=dim_i.key,
                        dim_b=dim_j.key,
                        similarity=round(similarity, 4),
                        shared_terms=tuple(sorted(shared_full)),
                    )
                )

    findings.sort(key=lambda item: (-item.similarity, item.dim_a, item.dim_b))
    return findings


@dataclass(frozen=True)
class DimensionQuality:
    """Deterministic quality assessment for a single rubric dimension."""

    key: str
    observability_score: float
    evidence_issues: tuple[str, ...]
    overlapping_keys: tuple[str, ...]
    flagged: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class DraftQualityReport:
    """Deterministic quality summary across all dimensions of a RubricDraft."""

    overall_score: float
    mean_observability: float
    max_overlap: float
    infeasible_count: int
    low_observability_count: int
    overlaps: tuple[DimensionOverlap, ...]
    dimensions: tuple[DimensionQuality, ...]
    flagged_keys: tuple[str, ...]
    passed: bool


def assess_dimension_quality(
    dim: Dimension,
    *,
    jd_text: str = "",
    overlapping_keys: Sequence[str] = (),
    observability_threshold: float = OBSERVABILITY_MIN_THRESHOLD,
) -> DimensionQuality:
    """Evaluate observability, evidence feasibility, and overlap for one dimension."""
    obs = score_dimension_observability(dim)
    issues = tuple(check_evidence_feasibility(dim, jd_text=jd_text))
    overlap_tuple = tuple(overlapping_keys)

    reasons: list[str] = []
    if obs < observability_threshold:
        reasons.append(f"low_observability:{obs:.2f}")
    reasons.extend(issues)
    if overlap_tuple:
        reasons.append(f"overlap:{','.join(overlap_tuple)}")

    return DimensionQuality(
        key=dim.key,
        observability_score=obs,
        evidence_issues=issues,
        overlapping_keys=overlap_tuple,
        flagged=bool(reasons),
        reasons=tuple(reasons),
    )


def assess_draft_quality(
    draft: RubricDraft,
    *,
    jd_text: str = "",
    observability_threshold: float = OBSERVABILITY_MIN_THRESHOLD,
    overlap_threshold: float = OVERLAP_SIMILARITY_THRESHOLD,
) -> DraftQualityReport:
    """Compute a deterministic overall quality score and per-dimension findings."""
    overlaps = tuple(compute_dimension_overlap(draft.dimensions, threshold=overlap_threshold))
    overlap_map: dict[str, list[str]] = {d.key: [] for d in draft.dimensions}
    for ov in overlaps:
        overlap_map.setdefault(ov.dim_a, []).append(ov.dim_b)
        overlap_map.setdefault(ov.dim_b, []).append(ov.dim_a)

    dim_reports = tuple(
        assess_dimension_quality(
            dim,
            jd_text=jd_text,
            overlapping_keys=sorted(dict.fromkeys(overlap_map.get(dim.key, []))),
            observability_threshold=observability_threshold,
        )
        for dim in draft.dimensions
    )

    n_dims = len(dim_reports)
    mean_obs = sum(report.observability_score for report in dim_reports) / n_dims if n_dims else 0.0
    infeasible_count = sum(1 for report in dim_reports if report.evidence_issues)
    low_obs_count = sum(
        1 for report in dim_reports if report.observability_score < observability_threshold
    )
    feasible_frac = ((n_dims - infeasible_count) / n_dims) if n_dims else 0.0
    max_overlap = max((ov.similarity for ov in overlaps), default=0.0)

    if n_dims == 0:
        overall = 0.0
    else:
        overall = round(
            max(
                0.0,
                min(
                    1.0,
                    0.50 * mean_obs + 0.30 * feasible_frac + 0.20 * (1.0 - max_overlap),
                ),
            ),
            4,
        )
    flagged_keys = tuple(report.key for report in dim_reports if report.flagged)
    passed = n_dims > 0 and infeasible_count == 0 and low_obs_count == 0 and not overlaps

    return DraftQualityReport(
        overall_score=overall,
        mean_observability=round(mean_obs, 4),
        max_overlap=round(max_overlap, 4),
        infeasible_count=infeasible_count,
        low_observability_count=low_obs_count,
        overlaps=overlaps,
        dimensions=dim_reports,
        flagged_keys=flagged_keys,
        passed=passed,
    )


__all__ = [
    "CANONICAL_EVIDENCE_SOURCES",
    "OBSERVABILITY_MIN_THRESHOLD",
    "OVERLAP_SIMILARITY_THRESHOLD",
    "DimensionOverlap",
    "DimensionQuality",
    "DraftQualityReport",
    "EVIDENCE_CAPABILITY_REGISTRY",
    "EvidenceCapability",
    "_OBSERVABLE_PATTERNS",
    "_VAGUE_PATTERNS",
    "assess_dimension_quality",
    "assess_draft_quality",
    "check_evidence_feasibility",
    "compute_dimension_overlap",
    "evidence_infeasible",
    "score_anchor_observability",
    "score_dimension_observability",
]
