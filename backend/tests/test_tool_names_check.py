"""The repository content check (scripts/tool_names_check.py).

Names are built by concatenation so this file does not trip the check it tests.
"""

import subprocess

import pytest

from scripts import tool_names_check as content

NAME = "Co" + "pilot"
EDITOR = "Cur" + "sor IDE"


def _git(repo, *args):
    subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    return tmp_path


def _track(repo, path, text):
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    _git(repo, "add", path)


def test_the_repository_names_no_ai_coding_tool():
    assert content.check() == []


def test_a_name_in_a_tracked_file_is_reported_with_its_line(repo):
    _track(repo, "docs/notes.md", f"First line\nWritten with {NAME}\n")
    expected = f'docs/notes.md:2: names the AI coding tool "{NAME.lower()}"'
    assert content.check(str(repo)) == [expected]


def test_the_editor_counts_only_where_it_names_the_tool(repo):
    _track(repo, "src/style.css", ".row { cursor: pointer; }\n.off { cursor: not-allowed; }\n")
    _track(repo, "src/Button.tsx", 'const c = "cursor-not-allowed";\n')
    assert content.check(str(repo)) == []
    _track(repo, "README.md", f"Open it in the {EDITOR}\n")
    assert content.check(str(repo)) == ['README.md:1: names the AI coding tool "cursor"']


def test_product_wording_passes(repo):
    _track(repo, "README.md", "AI agents read every CV. Agentic AI, explained.\n")
    assert content.check(str(repo)) == []


@pytest.mark.parametrize(
    "path",
    [
        "evaluation/notes.md",
        "evaluation/baselines/README.md",
        "scripts/commit_hygiene.py",
        "backend/tests/test_commit_hygiene.py",
    ],
)
def test_excluded_paths_are_skipped(repo, path):
    _track(repo, path, f"{NAME}\n")
    assert content.check(str(repo)) == []


def test_untracked_and_binary_files_are_skipped(repo):
    (repo / "loose.md").write_text(NAME, encoding="utf-8")
    (repo / "logo.png").write_bytes(b"\x89PNG\xff\xfe" + NAME.encode())
    _git(repo, "add", "logo.png")
    assert content.check(str(repo)) == []
