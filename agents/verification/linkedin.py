"""LinkedIn is never fetched, so a LinkedIn link is always unverifiable."""

from agents.assessment.claims import Claim

from .base import VerificationResult, unverifiable
from .links import LINKEDIN_REASON, claim_url, is_linkedin


class LinkedInVerifier:
    name = "linkedin"
    needs_network = False

    def applies_to(self, claim: Claim) -> bool:
        return is_linkedin(claim_url(claim))

    def verify(self, claim, context) -> VerificationResult:
        return unverifiable(LINKEDIN_REASON, 0.3)
