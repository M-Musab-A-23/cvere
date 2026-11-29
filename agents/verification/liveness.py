"""Check that a portfolio or project link that is not on GitHub exists and is about the project.

GitHub, LinkedIn and DOI or arXiv links are left to their own checks."""

from agents.assessment.claims import Claim

from .base import VerificationResult, VerifyContext, evidence_item, unverifiable
from .http import FetchError
from .links import claim_url, full_url, is_github, is_linkedin, is_publication_link
from .pages import FIRST_CHARS, excerpt, html_text, mentions


def _project_names(claim: Claim, claims: list[Claim]) -> list[str]:
    """The project name(s) a link is about: the project's own name, or the names of the projects
    that point at this link claim."""
    if claim.kind == "project":
        name = claim.meta.get("name", "")
        return [name] if name and name != "unnamed" else []
    return [
        c.meta["name"]
        for c in claims
        if c.kind == "project" and claim.id in c.refs and c.meta.get("name", "unnamed") != "unnamed"
    ]


class LinkLivenessVerifier:
    """GET the page. Supported (for existence) if it answers 200 and its title or first 5 KB of
    text mentions the project name; partly supported if it is reachable but does not mention it,
    or there is no project name to look for; unverifiable otherwise."""

    name = "link_liveness"
    needs_network = True

    def applies_to(self, claim: Claim) -> bool:
        url = claim_url(claim)
        if not url or is_github(url) or is_linkedin(url) or is_publication_link(url):
            return False
        return claim.kind in ("project", "link")

    def verify(self, claim: Claim, context: VerifyContext) -> VerificationResult:
        url = full_url(claim_url(claim))
        try:
            reply = context.fetch(url, None)
        except FetchError as exc:
            return unverifiable(exc.reason)
        if reply.status != 200:
            return unverifiable(f"The page answered with status {reply.status}")
        title, text = html_text(reply.text())
        looked_in = f"{title} {text[:FIRST_CHARS]}"
        names = _project_names(claim, context.claims)
        found = next((n for n in names if mentions(n, looked_in)), None)
        if found:
            return VerificationResult(
                "supported",
                0.7,
                f"The page exists and mentions '{found}'.",
                [evidence_item(url, f"{title}: {excerpt(looked_in, found.split()[0])}")],
            )
        if names:
            return VerificationResult(
                "partly_supported",
                0.5,
                f"The page exists but does not mention '{names[0]}'.",
                [evidence_item(url, title or text[:200])],
            )
        return VerificationResult(
            "partly_supported",
            0.5,
            "The page exists; there is no project name to look for in it.",
            [evidence_item(url, title or text[:200])],
        )
