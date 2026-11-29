"""Check a certification claim against the certificate page the candidate linked to."""

import re

from agents.assessment.claims import Claim

from .base import VerificationResult, VerifyContext, evidence_item, unverifiable
from .http import FetchError
from .links import claim_url, full_url, host_of, is_linkedin
from .pages import excerpt, html_text, name_matches, shares_a_name_word, words

NAME_MATCH = 0.6  # share of the certification's words the page must contain

# Verification pages of known issuers: host -> (path prefix, how the holder's name is shown)
_NAME = r"[A-Z][\w'’.-]*(?:\s+[A-Z][\w'’.-]*){1,3}"
ISSUERS = {
    "coursera.org": ("/verify/", rf"({_NAME})\s+has successfully completed"),
    "credly.com": ("/badges/", rf"(?i:issued to|earned by|earner)[:\s]+({_NAME})"),
}
_GENERIC = re.compile(
    rf"(?i:awarded to|issued to|presented to|certif(?:y|ies) that|earned by|recipient)"
    rf"[:\s]+({_NAME})"
)
_NOT_A_PERSON = re.compile(
    r"certificate|course|university|institute|academy|learners?|specialization|program|inc|ltd|"
    r"verified|badge|completion",
    re.IGNORECASE,
)


def issuer_pattern(url: str) -> tuple[str, re.Pattern | None]:
    """("Coursera", pattern) for a known issuer's verification page, else ("", None)."""
    host = host_of(url)
    path = "/" + full_url(url).split("://", 1)[1].partition("/")[2]
    for domain, (prefix, pattern) in ISSUERS.items():
        if (host == domain or host.endswith("." + domain)) and path.startswith(prefix):
            return domain.split(".")[0].title(), re.compile(pattern)
    return "", None


def holder_names(text: str, url: str) -> list[str]:
    """Full names the page shows as the holder of the certificate."""
    _, specific = issuer_pattern(url)
    found = []
    for pattern in (specific, _GENERIC):
        for match in pattern.finditer(text) if pattern else []:
            name = " ".join(match.group(1).split())
            if not _NOT_A_PERSON.search(name) and name not in found:
                found.append(name)
    return found


def certification_in(name: str, text: str) -> bool:
    wanted = set(words(name))
    return bool(wanted) and len(wanted & set(words(text))) / len(wanted) >= NAME_MATCH


class CertificateVerifier:
    """Supported when the page is reachable and contains both the certification name (at least
    60% of its words) and the candidate's name. Contradicted only when the page is about this
    certification and clearly names a different person as the holder. Anything else, including
    an unreachable page, is unverifiable. The candidate's name is used only to read the page."""

    name = "certificate"
    needs_network = True

    def applies_to(self, claim: Claim) -> bool:
        url = claim_url(claim)
        return claim.kind == "certification" and bool(url) and not is_linkedin(url)

    def verify(self, claim: Claim, context: VerifyContext) -> VerificationResult:
        url = full_url(claim_url(claim))
        try:
            reply = context.fetch(url, None)
        except FetchError as exc:
            return unverifiable(exc.reason)
        if reply.status != 200:
            return unverifiable(f"The certificate page answered with status {reply.status}")

        title, text = html_text(reply.text())
        page = f"{title} {text}"
        issuer, _ = issuer_pattern(url)
        source = f"{issuer} verification page" if issuer else "certificate page"
        cert = claim.meta.get("name", "")
        about_this = certification_in(cert, page)
        candidate = context.candidate_name
        holds = bool(candidate) and name_matches(candidate, page)

        if about_this and holds:
            return VerificationResult(
                "supported",
                0.85,
                f"The {source} names both the certification and the candidate.",
                [evidence_item(url, excerpt(page, cert.split()[0] if cert.split() else cert))],
            )
        if about_this and candidate and not holds:
            others = [n for n in holder_names(page, url) if not shares_a_name_word(n, candidate)]
            if others:
                return VerificationResult(
                    "contradicted",
                    0.8,
                    f"The {source} for this certification names {others[0]} as the holder, "
                    "not the candidate.",
                    [evidence_item(url, excerpt(page, others[0]))],
                )
            return unverifiable(
                f"The {source} shows the certification but not the candidate's name"
            )
        if holds:
            return unverifiable(f"The {source} names the candidate but not this certification")
        return unverifiable(f"The {source} contains neither the certification nor the candidate")
