"""Fail a pull request whose commit messages or description carry tool-generated attribution.

Checked, case-insensitively: a "Co-authored-by:" trailer, the text "Generated with", and a URL
whose path contains "/code/session_". Run by the commit-hygiene job in CI:

    python scripts/commit_hygiene.py --base <sha> --head <sha> --event "$GITHUB_EVENT_PATH"

The messages come from `git log base..head`; the description is read from the event payload,
never from the command line, so its text never passes through a shell.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

RULES = (
    ("a Co-authored-by trailer", re.compile(r"^[ \t]*co-authored-by[ \t]*:", re.I | re.M)),
    ('the text "Generated with"', re.compile(r"generated\s+with", re.I)),
    ('a URL containing "/code/session_"', re.compile(r"\S*/code/session_\S*", re.I)),
)


def problems(text: str) -> list[str]:
    """What in this text breaks the rules, one line per rule broken."""
    return [label for label, pattern in RULES if pattern.search(text or "")]


def commit_messages(base: str, head: str, cwd: str | None = None) -> list[tuple[str, str]]:
    """(short sha, full message) for every commit in base..head."""
    out = subprocess.run(
        ["git", "log", "--format=%h%x1f%B%x1e", f"{base}..{head}"],
        check=True,
        capture_output=True,
        text=True,
        cwd=cwd,
    ).stdout
    commits = []
    for record in out.split("\x1e"):
        record = record.strip("\n")
        if record:
            sha, _, message = record.partition("\x1f")
            commits.append((sha, message))
    return commits


def pr_body(event_path: str | None) -> str:
    if not event_path or not Path(event_path).is_file():
        return ""
    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    return (event.get("pull_request") or {}).get("body") or ""


def check(commits: list[tuple[str, str]], body: str) -> list[str]:
    """Every finding, as a line to print. Empty when all is well."""
    findings = [f"commit {sha}: {p}" for sha, message in commits for p in problems(message)]
    findings += [f"pull request description: {p}" for p in problems(body)]
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--event", default=None, help="path to the GitHub event payload")
    args = parser.parse_args(argv)
    commits = commit_messages(args.base, args.head)
    findings = check(commits, pr_body(args.event))
    for line in findings:
        print(f"::error::{line}")
    if findings:
        print("Remove these from the commit messages (rebase) and the description.")
        return 1
    print(f"Checked {len(commits)} commit message(s) and the description: clean.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
