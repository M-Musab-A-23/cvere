"""Check a GitHub profile link: the account exists and has work in it."""

from agents.assessment.claims import Claim

from .base import VerificationResult, VerifyContext, evidence_item, unverifiable
from .github import LANGUAGE_REPOS, Unavailable, api_get, language_shares
from .links import claim_url, github_target

NAME = "github_profile"


class GitHubProfileVerifier:
    """Supported if the account exists and has at least one non-fork public repository;
    partly supported if it exists but has none; unverifiable if it is not found or GitHub could
    not be asked. Also leaves the owned repositories and their languages in `context.state` for
    the skill check."""

    name = NAME
    needs_network = True

    def applies_to(self, claim: Claim) -> bool:
        target = github_target(claim_url(claim)) if claim.kind == "link" else None
        return target is not None and target[1] is None

    def verify(self, claim: Claim, context: VerifyContext) -> VerificationResult:
        username = github_target(claim_url(claim))[0]
        page = f"https://github.com/{username}"
        try:
            _, user = api_get(context, f"/users/{username}")
            if user is None:
                return unverifiable(f"No GitHub account named {username} was found")
            _, listed = api_get(
                context,
                f"/users/{username}/repos",
                {"type": "owner", "sort": "pushed", "per_page": 100},
            )
        except Unavailable as exc:
            return unverifiable(exc.reason)

        original = [r for r in listed or [] if not r.get("fork")]
        created = (user.get("created_at") or "")[:10]
        public = user.get("public_repos", len(listed or []))
        repos = [
            {
                "name": r["name"],
                "full_name": r.get("full_name") or f"{username}/{r['name']}",
                "html_url": r.get("html_url") or f"https://github.com/{username}/{r['name']}",
                "pushed_at": r.get("pushed_at"),
                "languages": {},
            }
            for r in original[:LANGUAGE_REPOS]
        ]
        languages: dict[str, int] = {}
        note = []
        for entry in repos:
            try:
                _, found = api_get(context, f"/repos/{entry['full_name']}/languages")
            except Unavailable as exc:
                note.append(f"Languages were not counted for every repository ({exc.reason})")
                break
            entry["languages"] = found or {}
            for language, size in entry["languages"].items():
                languages[language] = languages.get(language, 0) + size

        is_candidates = (context.github_username or "").lower() == username.lower()
        if is_candidates:
            context.state["github"] = {
                "username": username,
                "created_at": created,
                "repos": repos,
                "languages": languages,
            }

        summary = (
            f"Account created {created or 'on an unknown date'}; {public} public "
            f"repositories, {len(original)} original (not forks); languages by size: "
            f"{language_shares(languages)}."
        )
        evidence = [evidence_item(page, summary)]
        if original:
            return VerificationResult(
                "supported",
                0.9,
                f"The GitHub account {username} exists and has {len(original)} original public "
                "repositories.",
                evidence,
                notes=note,
            )
        return VerificationResult(
            "partly_supported",
            0.5,
            f"The GitHub account {username} exists but has no original public repositories.",
            evidence,
            notes=note,
        )
