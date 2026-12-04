"""The verifier contract: what a check looks like and what it returns.

A verifier looks at one claim and reports a verdict with a reason. The rules every verifier
follows:

* "contradicted" needs positive evidence that the claim itself is false (a DOI that belongs to a
  clearly different work, a certificate naming someone else, impossible dates). A check that
  fails, is blocked, finds nothing or hits a private page is "unverifiable", never
  "contradicted". Not finding the candidate among a repository's owners and contributors proves
  nothing about the claim (the work may sit under another account), so it is "unverifiable" with
  the flag "ownership_check".
* Only links the candidate supplied and the fixed public APIs named in the verifier are read.
* Nothing about the candidate is sent in a request.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Protocol

from agents.assessment.claims import Claim

VERDICTS = ("supported", "partly_supported", "contradicted", "unverifiable")
SNIPPET_CHARS = 200


def now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def evidence_item(url: str, snippet: str) -> dict:
    """One piece of evidence: where it is and a short excerpt (at most 200 characters)."""
    text = " ".join(snippet.split())
    if len(text) > SNIPPET_CHARS:
        text = text[: SNIPPET_CHARS - 1].rstrip() + "…"
    return {"url": url, "snippet": text}


@dataclass
class VerificationResult:
    verdict: str
    confidence: float  # 0 to 1: how sure the verifier is of its own verdict
    reason: str
    evidence: list[dict] = field(default_factory=list)  # [{"url", "snippet"}]
    checked_at: datetime = field(default_factory=now)
    # Filled in by the runner, so a verifier does not have to repeat its own name.
    verifier: str = ""
    needs_network: bool = False
    notes: list[str] = field(default_factory=list)
    # Signals for the recruiter that are not a verdict, for instance "ownership_check".
    flags: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.verdict not in VERDICTS:
            raise ValueError(f"Unknown verdict '{self.verdict}'")
        self.confidence = min(1.0, max(0.0, float(self.confidence)))
        self.evidence = [evidence_item(e["url"], e.get("snippet", "")) for e in self.evidence]

    def to_dict(self) -> dict:
        return {
            "verifier": self.verifier,
            "needs_network": self.needs_network,
            "verdict": self.verdict,
            "confidence": round(self.confidence, 3),
            "reason": self.reason,
            "evidence": self.evidence,
            "notes": self.notes,
            "flags": self.flags,
            "checked_at": self.checked_at.isoformat(timespec="seconds"),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VerificationResult":
        return cls(
            verdict=data["verdict"],
            confidence=data["confidence"],
            reason=data["reason"],
            evidence=data.get("evidence", []),
            checked_at=datetime.fromisoformat(data["checked_at"]),
            verifier=data.get("verifier", ""),
            needs_network=data.get("needs_network", False),
            notes=data.get("notes", []),
            flags=data.get("flags", []),
        )


def unverifiable(reason: str, confidence: float = 0.3, **kwargs) -> VerificationResult:
    return VerificationResult("unverifiable", confidence, reason, **kwargs)


@dataclass
class VerifyContext:
    """Everything a verifier may use. `fetch` is the only way out to the network."""

    claims: list[Claim]
    today: date
    candidate_name: str = ""  # used for matching inside a verifier; never sent anywhere
    github_username: str | None = None  # taken from the candidate's own profile link
    # The candidate's account on each platform, as M3 resolved it from all their links
    # ("github": "hamzatariq"). A platform whose links disagree is absent.
    identities: dict[str, str] = field(default_factory=dict)
    # (url, headers) -> HttpResponse; raises FetchError. None when the mode allows no network.
    fetch: Callable | None = None
    github_token: str = ""
    # Shared between verifiers in one run, for instance the repositories found on a profile.
    state: dict = field(default_factory=dict)
    current_verifier: str = ""  # set by the runner, so request logs can say who asked


class Verifier(Protocol):
    name: str
    needs_network: bool

    def applies_to(self, claim: Claim) -> bool: ...

    def verify(self, claim: Claim, context: VerifyContext) -> VerificationResult | None:
        """Check one claim. None means the check does not apply in this context and is not
        recorded, for instance a skill check when no GitHub profile was verified."""
        ...
