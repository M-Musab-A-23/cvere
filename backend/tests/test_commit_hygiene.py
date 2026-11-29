"""The commit-hygiene check CI runs on pull requests (scripts/commit_hygiene.py)."""

import json
import subprocess

import pytest

from scripts import commit_hygiene as hygiene

TRAILER = "Co-" + "authored-by: Someone <someone@example.com>"
GENERATED = "Generated" + " with some tool"
SESSION = "https://example.com/code/" + "session_0123abc"


@pytest.mark.parametrize(
    "text",
    [
        f"Fix the parser\n\n{TRAILER}\n",
        f"Fix the parser\n\n{TRAILER.upper()}\n",
        f"Fix the parser\n\n  {TRAILER.lower()}\n",
        f"Summary\n\n{GENERATED}\n",
        f"Summary\n\n{GENERATED.lower()}\n",
        f"See {SESSION} for details",
        f"See {SESSION.upper()}",
    ],
)
def test_each_pattern_is_found_whatever_the_case(text):
    assert hygiene.problems(text)


@pytest.mark.parametrize(
    "text",
    [
        "Add the fairness monitor\n\nAuthored by the team.",
        "Mention co-authors in the README",  # not a trailer
        "The authored-by field of the audit entry",
        "Link to https://example.com/code/sessions/overview",  # no session_ id
        "Generate the report with the script",
        "",
    ],
)
def test_ordinary_text_passes(text):
    assert hygiene.problems(text) == []


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("claude", "Refactor the board with Claude"),
        ("anthropic", "Use the ANTHROPIC client"),
        ("copilot", "Suggested by copilot"),
        ("chatgpt", "Asked ChatGPT about the regex"),
        ("openai codex", "Written with OpenAI Codex"),
        ("cursor", "Rename the props in the Cursor editor"),
        ("gemini", "Checked the copy with Gemini"),
    ],
)
def test_each_ai_coding_tool_is_blocked(name, text):
    assert hygiene.tool_names(text) == [name]
    assert hygiene.problems(text) == [f'the AI coding tool name "{name}"']


@pytest.mark.parametrize(
    "text",
    [
        "Cursor IDE settings",
        "cursor-ai",
        "Downloaded from cursor.sh",
        "See cursor.com",
        "Add a .cursorrules file",
        "Keep .cursor/settings.json out of git",
        "Cursor agent",
        "Cursor composer",
    ],
)
def test_the_editor_is_blocked_wherever_it_is_named(text):
    assert hygiene.tool_names(text) == ["cursor"]


@pytest.mark.parametrize(
    "text",
    [
        "AI agents read every CV",
        "feat(home): agentic AI explains every score",
        "Show cursor: pointer on the row",
        "Use cursor-not-allowed on a disabled button",
        "Advance the cursor by one slot",
        "Ship the OpenAI embeddings baseline",  # an embeddings model, not a coding tool
        "Claudette joined the panel",  # not a whole word
        "Geminid meteor shower",
    ],
)
def test_product_and_code_wording_passes(text):
    assert hygiene.tool_names(text) == []
    assert hygiene.problems(text) == []


def test_a_tool_name_in_a_commit_and_the_description_is_reported():
    findings = hygiene.check([("abc1234", "fix: thanks Copilot")], "Made with Gemini")
    assert findings == [
        'commit abc1234: the AI coding tool name "copilot"',
        'pull request description: the AI coding tool name "gemini"',
    ]


def test_a_trailer_must_start_a_line():
    assert hygiene.problems(f"Text that quotes {TRAILER} mid-line") == []


def test_automation_added_coauthor_trailer_is_ignored():
    trailer = "Co-authored-by: copilot-swe-agent[bot] <198982749+Copilot@users.noreply.github.com>"
    assert hygiene.check([("abc1234", f"Fix the parser\n\n{trailer}\n")], "") == []
    assert hygiene.check([("abc1234", f"Fix with Copilot\n\n{trailer}\n")], "") == [
        'commit abc1234: the AI coding tool name "copilot"'
    ]
    assert hygiene.check([], trailer) == [
        "pull request description: a Co-authored-by trailer",
        'pull request description: the AI coding tool name "copilot"',
    ]


def test_other_coauthor_trailers_are_still_blocked():
    trailer = "Co-authored-by: copilot-swe-agent[bot] <other@example.com>"
    assert hygiene.problems(f"Fix the parser\n\n{trailer}\n") == [
        "a Co-authored-by trailer",
        'the AI coding tool name "copilot"',
    ]


def test_check_names_the_commit_and_the_description():
    findings = hygiene.check(
        [("abc1234", "Clean message"), ("def5678", f"Bad\n\n{TRAILER}")],
        f"Body\n\n{GENERATED}",
    )
    assert findings == [
        "commit def5678: a Co-authored-by trailer",
        'pull request description: the text "Generated with"',
    ]


def test_the_body_is_read_from_the_event_payload(tmp_path):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"body": SESSION}}), encoding="utf-8")
    assert hygiene.pr_body(str(event)) == SESSION
    event.write_text(json.dumps({"pull_request": {"body": None}}), encoding="utf-8")
    assert hygiene.pr_body(str(event)) == ""
    assert hygiene.pr_body(str(tmp_path / "missing.json")) == ""
    assert hygiene.pr_body(None) == ""


def _git(repo, *args):
    return subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "Base")
    return tmp_path


def test_the_messages_between_base_and_head_are_read_from_git(repo):
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "First\n\nwith a body")
    _git(repo, "commit", "-q", "--allow-empty", "-m", f"Second\n\n{TRAILER}")
    head = _git(repo, "rev-parse", "HEAD")
    commits = hygiene.commit_messages(base, head, cwd=str(repo))
    assert [m.splitlines()[0] for _, m in commits] == ["Second", "First"]
    assert hygiene.check(commits, "") == [f"commit {commits[0][0]}: a Co-authored-by trailer"]


def test_main_fails_on_a_finding_and_passes_when_clean(repo, tmp_path, monkeypatch, capsys):
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "Clean")
    head = _git(repo, "rev-parse", "HEAD")
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"body": "All good."}}), encoding="utf-8")
    monkeypatch.chdir(repo)
    assert hygiene.main(["--base", base, "--head", head, "--event", str(event)]) == 0
    event.write_text(json.dumps({"pull_request": {"body": GENERATED}}), encoding="utf-8")
    assert hygiene.main(["--base", base, "--head", head, "--event", str(event)]) == 1
    assert "::error::pull request description" in capsys.readouterr().out
