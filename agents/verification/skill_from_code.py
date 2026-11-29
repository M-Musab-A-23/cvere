"""Support a skill claim from the code the candidate has published on a verified GitHub profile."""

import base64
import re

from agents.assessment.claims import Claim

from .base import VerificationResult, VerifyContext, evidence_item, unverifiable
from .github import Unavailable, api_get

NAME = "skill_from_code"
DEPENDENCY_REPOS = 5  # most recently pushed owned repositories whose dependency files are read
DEPENDENCY_FILES = ("requirements.txt", "pyproject.toml", "package.json")
MAX_FILE_BYTES = 200_000
MIN_FRAMEWORK_CHARS = 3
_ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "golang": "go",
    "cpp": "c++",
    "c sharp": "c#",
    "py": "python",
    "postgres": "postgresql",
}
_SPLIT = re.compile(r"\s*(?:/|,|&|\band\b)\s*", re.IGNORECASE)
ABSENT = (
    "Not found in the languages or dependency files of the candidate's public repositories; "
    "absence does not contradict the skill"
)


def _normal(name: str) -> str:
    name = " ".join(name.lower().split())
    return _ALIASES.get(name, name)


def skill_parts(skill: str) -> list[str]:
    """ "HTML/CSS" -> ["html", "css"]; a skill without a separator stays whole."""
    parts = [_normal(p) for p in _SPLIT.split(skill) if p.strip()]
    return parts or [_normal(skill)]


def framework_patterns(part: str) -> list[re.Pattern]:
    """Spellings of a framework name as it appears in dependency files."""
    base = re.sub(r"\.js$", "", part)
    spellings = {base, base.replace(" ", "-"), base.replace(" ", ""), base.replace(" ", "_")}
    patterns = []
    for spelling in spellings:
        if len(spelling) >= MIN_FRAMEWORK_CHARS:
            escaped = re.escape(spelling.replace("_", "-"))
            patterns.append(re.compile(rf"(?<![\w.-]){escaped}(?![\w-])"))
    return patterns


def _dependency_files(context: VerifyContext, repos: list[dict]) -> list[dict]:
    """Read once per run: requirements.txt, pyproject.toml and package.json at the root of the
    most recently pushed owned repositories. A missing file is skipped."""
    if "dependency_files" in context.state:
        return context.state["dependency_files"]
    files: list[dict] = []
    context.state["dependency_files"] = files
    for repo in repos[:DEPENDENCY_REPOS]:
        for path in DEPENDENCY_FILES:
            try:
                _, found = api_get(context, f"/repos/{repo['full_name']}/contents/{path}")
            except Unavailable:
                return files  # rate limited or unreachable: use what was read
            if not isinstance(found, dict) or found.get("encoding") != "base64":
                continue
            try:
                text = base64.b64decode(found.get("content", ""))[:MAX_FILE_BYTES]
            except ValueError:
                continue
            files.append(
                {
                    "repo": repo["full_name"],
                    "path": path,
                    "url": found.get("html_url") or f"{repo['html_url']}/blob/HEAD/{path}",
                    "text": text.decode("utf-8", errors="replace").lower().replace("_", "-"),
                }
            )
    return files


class SkillFromCodeVerifier:
    """A skill is supported when its language is used in one of the candidate's owned, non-fork
    repositories, or its framework is named in a dependency file of one of the five most recently
    pushed. Runs only after the candidate's GitHub profile was found. Absence never contradicts."""

    name = NAME
    needs_network = True

    def applies_to(self, claim: Claim) -> bool:
        return claim.kind == "skill"

    def verify(self, claim: Claim, context: VerifyContext) -> VerificationResult | None:
        github = context.state.get("github")
        if not github or not github["repos"]:
            return None
        parts = skill_parts(claim.meta.get("skill", ""))

        best = None  # (bytes, language, repo)
        for repo in github["repos"]:
            for language, size in repo["languages"].items():
                if _normal(language) in parts and (best is None or size > best[0]):
                    best = (size, language, repo)
        if best:
            size, language, repo = best
            return VerificationResult(
                "supported",
                0.8,
                f"{language} is used in {repo['full_name']}, a public repository of the candidate.",
                [
                    evidence_item(
                        repo["html_url"], f"{language}: {size // 1024} KB in {repo['name']}."
                    )
                ],
            )

        patterns = [p for part in parts for p in framework_patterns(part)]
        if patterns:
            for item in _dependency_files(context, github["repos"]):
                if any(p.search(item["text"]) for p in patterns):
                    return VerificationResult(
                        "supported",
                        0.8,
                        f"The skill is a dependency in {item['path']} of {item['repo']}.",
                        [evidence_item(item["url"], f"Listed in {item['path']}.")],
                    )
        return unverifiable(ABSENT, 0.3)
