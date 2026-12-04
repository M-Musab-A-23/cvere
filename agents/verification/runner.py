"""Run the verifiers over a profile's claims.

Modes: "off" runs nothing, "offline" runs only verifiers that need no network, "online" runs all.
A verifier that raises, or whose request fails, produces "unverifiable" with the reason; a failure
can never produce "contradicted".
"""

import logging
from collections.abc import Callable
from datetime import date

from agents.assessment.claims import Claim

from .base import VerificationResult, Verifier, VerifyContext, unverifiable
from .dates import DateConsistencyVerifier
from .http import FetchError
from .linkedin import LinkedInVerifier
from .links import github_username

logger = logging.getLogger(__name__)

MODES = ("off", "offline", "online")


def default_verifiers() -> list[Verifier]:
    """In the order they run. Later verifiers may use what earlier ones put in `context.state`:
    the GitHub profile check runs before the repository and skill checks."""
    from .certificate import CertificateVerifier
    from .github_profile import GitHubProfileVerifier
    from .github_repo import GitHubRepoVerifier
    from .liveness import LinkLivenessVerifier
    from .publication import PublicationVerifier
    from .skill_from_code import SkillFromCodeVerifier

    return [
        DateConsistencyVerifier(),
        LinkedInVerifier(),
        GitHubProfileVerifier(),
        GitHubRepoVerifier(),
        SkillFromCodeVerifier(),
        LinkLivenessVerifier(),
        CertificateVerifier(),
        PublicationVerifier(),
    ]


def make_context(
    claims: list[Claim],
    today: date | None = None,
    candidate_name: str = "",
    fetch: Callable | None = None,
    github_token: str = "",
    identities: dict[str, str] | None = None,
) -> VerifyContext:
    """`identities` is the profile's own (M3). When given it decides whose account a GitHub link
    is: it already weighs the form against the CV, reads an owner shared by every repository
    link, and leaves a platform out when the links name two accounts, so no one else's work is
    credited to the candidate. Older profiles have none, and the claims are read as before."""
    if identities is not None:
        username = identities.get("github")
    else:
        username = github_username(claims)
    return VerifyContext(
        claims=claims,
        today=today or date.today(),
        candidate_name=candidate_name,
        github_username=username,
        identities=dict(identities or {}),
        fetch=fetch,
        github_token=github_token,
    )


def selected(verifiers: list[Verifier], mode: str, can_fetch: bool) -> list[Verifier]:
    if mode == "off":
        return []
    if mode == "offline" or not can_fetch:
        return [v for v in verifiers if not v.needs_network]
    return list(verifiers)


def run_verifiers(
    claims: list[Claim],
    context: VerifyContext,
    mode: str,
    verifiers: list[Verifier] | None = None,
    on_progress: Callable[[str, Claim, VerificationResult], None] | None = None,
) -> dict[str, list[VerificationResult]]:
    """Results by claim id, in the order the verifiers ran. Claims nobody checked are absent."""
    if mode not in MODES:
        raise ValueError(f"Unknown verification mode '{mode}'; expected one of {', '.join(MODES)}")
    active = selected(
        verifiers if verifiers is not None else default_verifiers(), mode, context.fetch is not None
    )
    results: dict[str, list[VerificationResult]] = {}
    for verifier in active:
        context.current_verifier = verifier.name
        for claim in claims:
            if not verifier.applies_to(claim):
                continue
            try:
                result = verifier.verify(claim, context)
            except FetchError as exc:
                result = unverifiable(exc.reason)
            except Exception as exc:
                logger.exception("Verifier %s failed on %s", verifier.name, claim.id)
                result = unverifiable(f"The check failed unexpectedly ({type(exc).__name__})")
            if result is None:
                continue
            result.verifier = verifier.name
            result.needs_network = verifier.needs_network
            results.setdefault(claim.id, []).append(result)
            if on_progress:
                on_progress(verifier.name, claim, result)
    return results


def count_results(results: dict[str, list[VerificationResult]]) -> dict:
    """Checks by verdict, and how many claims an outside source supported."""
    counts = {"supported": 0, "partly_supported": 0, "contradicted": 0, "unverifiable": 0}
    external = set()
    for claim_id, items in results.items():
        for item in items:
            counts[item.verdict] += 1
            if item.verdict == "supported" and item.needs_network:
                external.add(claim_id)
    return {**counts, "checks": sum(counts.values()), "externally_supported": len(external)}
