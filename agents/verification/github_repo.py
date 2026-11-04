"""Check a project claim that links to a GitHub repository."""

from agents.assessment.claims import Claim

from .base import VerificationResult, VerifyContext, evidence_item, unverifiable
from .github import Unavailable, api_get, language_shares
from .links import claim_url, github_target

NAME = "github_repo"
OWNERSHIP_FLAG = "ownership_check"
OWNERSHIP_REASON = "Ownership not confirmed: candidate is not listed as owner or contributor"
CONTRIBUTORS_PAGE = 100  # one page; a full page means the list may be incomplete


class GitHubRepoVerifier:
    """Is the repository real, and is it the candidate's?

    * supported: it exists and the candidate owns it or is among its contributors with at least
      one commit.
    * partly supported: the candidate owns it but no commit is counted under their account.
    * unverifiable with the flag "ownership_check": it exists, is public, the contributor list is
      complete (fewer than 100 contributors) and the candidate is neither its owner nor in the
      list. The work may sit under another account, so this is a question for the candidate, not
      a contradiction.
    * unverifiable: not found, private, no GitHub username to compare, a contributor list that may
      be incomplete, or GitHub could not be asked.

    The verifier never returns "contradicted".
    """

    name = NAME
    needs_network = True

    def applies_to(self, claim: Claim) -> bool:
        target = github_target(claim_url(claim)) if claim.kind == "project" else None
        return target is not None and target[1] is not None

    def verify(self, claim: Claim, context: VerifyContext) -> VerificationResult:
        owner, name = github_target(claim_url(claim))
        username = context.github_username
        page = f"https://github.com/{owner}/{name}"
        if not username:
            return unverifiable(
                "No GitHub profile link was given, so the repository owner cannot be compared "
                "with the candidate"
            )
        try:
            _, repo = api_get(context, f"/repos/{owner}/{name}")
            if repo is None:
                return unverifiable("The repository was not found, or it is private")
            if repo.get("private"):
                return unverifiable("The repository is private and cannot be checked")
            full = repo.get("full_name") or f"{owner}/{name}"
            actual_owner = ((repo.get("owner") or {}).get("login") or owner).lower()
            pushed = (repo.get("pushed_at") or "")[:10] or "an unknown date"

            contributors, note = None, []
            try:
                _, listed = api_get(
                    context, f"/repos/{full}/contributors", {"per_page": CONTRIBUTORS_PAGE}
                )
                contributors = listed or []
            except Unavailable as exc:
                if exc.reason.startswith("The GitHub API rate limit"):
                    raise
                note.append(f"Contributors could not be listed ({exc.reason})")
        except Unavailable as exc:
            return unverifiable(exc.reason)

        is_owner = actual_owner == username.lower()
        mine = next(
            (c for c in contributors or [] if (c.get("login") or "").lower() == username.lower()),
            None,
        )
        commits = (mine or {}).get("contributions", 0)

        def evidence(extra: str) -> list[dict]:
            return [
                evidence_item(
                    page,
                    f"{extra} Last push {pushed}. Languages: "
                    f"{language_shares(self._languages(context, full))}.",
                )
            ]

        if commits >= 1:
            reason = (
                f"{full} is owned by {username}, with {commits} commit(s) counted for them."
                if is_owner
                else f"{username} is among the contributors of {full}, with {commits} commit(s)."
            )
            return VerificationResult(
                "supported",
                0.9,
                reason,
                evidence(f"{username} has {commits} commit(s) in {full}."),
                notes=note,
            )
        if is_owner:
            return VerificationResult(
                "partly_supported",
                0.5,
                f"{full} belongs to {username}, but no commits are counted under that account.",
                evidence(f"Owned by {username}."),
                notes=note,
            )
        if contributors and len(contributors) < CONTRIBUTORS_PAGE:
            return VerificationResult(
                "unverifiable",
                0.3,
                OWNERSHIP_REASON,
                [
                    evidence_item(
                        page,
                        f"Owner: {actual_owner}. {len(contributors)} contributors; "
                        f"{username} is not one of them.",
                    )
                ],
                notes=note,
                flags=[OWNERSHIP_FLAG],
            )
        why = (
            "the contributor list may be incomplete (100 or more contributors)"
            if contributors
            else "the contributors could not be compared"
        )
        return unverifiable(f"{full} exists but {username} is not its owner and {why}", notes=note)

    @staticmethod
    def _languages(context: VerifyContext, full: str) -> dict[str, int]:
        try:
            _, found = api_get(context, f"/repos/{full}/languages")
            return found or {}
        except Unavailable:
            return {}
