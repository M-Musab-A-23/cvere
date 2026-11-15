"""Fail when a tracked file names an AI coding tool.

The names and patterns are the ones commit hygiene uses (commit_hygiene.TOOL_NAMES). Skipped:
evaluation/ (research notes that cite other systems), the hygiene script and its tests, which
have to list the names, and binary files. Run from the repository root:

    python scripts/tool_names_check.py
"""

import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):  # run as a script: make `scripts` importable
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.commit_hygiene import TOOL_NAMES

EXCLUDED_DIRS = ("evaluation/",)
EXCLUDED_FILES = frozenset(
    {
        "scripts/commit_hygiene.py",
        "backend/tests/test_commit_hygiene.py",
        # Cites the embeddings a published baseline used; research, not tooling.
        "evaluation/baselines/README.md",
    }
)


def excluded(path: str) -> bool:
    return path in EXCLUDED_FILES or path.startswith(EXCLUDED_DIRS)


def tracked_files(cwd: str | None = None) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], check=True, capture_output=True, text=True, cwd=cwd
    ).stdout
    return [p for p in out.split("\0") if p]


def findings_in(path: str, text: str) -> list[str]:
    """One line per match: path:line: the name found."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        for name, pattern in TOOL_NAMES:
            if pattern.search(line):
                found.append(f'{path}:{number}: names the AI coding tool "{name}"')
    return found


def check(root: str = ".") -> list[str]:
    base = Path(root)
    findings = []
    for path in tracked_files(cwd=root):
        if excluded(path):
            continue
        try:
            text = (base / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue  # binary, or deleted in the working tree
        findings += findings_in(path, text)
    return findings


def main() -> int:
    findings = check()
    for line in findings:
        print(f"::error::{line}")
    if findings:
        print("Code, docs and config must not name AI coding tools.")
        return 1
    print("No tracked file names an AI coding tool.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
