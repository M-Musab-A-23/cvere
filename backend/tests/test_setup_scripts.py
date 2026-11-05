"""The setup and dev scripts parse, and the Linux and Windows versions do the same steps.

`bash -n` runs wherever bash is installed. shellcheck and PowerShell's own parser run when they
are installed (both are on the GitHub Ubuntu runners; .github/workflows/scripts.yml runs them
too)."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
SHELL = sorted(SCRIPTS.glob("*.sh"))
POWERSHELL = sorted(SCRIPTS.glob("*.ps1"))


def test_both_platforms_have_setup_and_dev_scripts():
    assert {p.name for p in SHELL} >= {"setup.sh", "dev.sh"}
    assert {p.name for p in POWERSHELL} >= {"setup.ps1", "dev.ps1"}


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is not installed")
@pytest.mark.parametrize("script", SHELL, ids=lambda p: p.name)
def test_shell_scripts_parse(script):
    result = subprocess.run(
        ["bash", "-n", script.name], cwd=script.parent, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck is not installed")
@pytest.mark.parametrize("script", SHELL, ids=lambda p: p.name)
def test_shell_scripts_pass_shellcheck(script):
    result = subprocess.run(
        ["shellcheck", "--severity=warning", str(script)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


# With -Command, arguments after the command are joined into its text rather than passed as
# $args, so the path goes into the text itself (in single quotes, doubled if it has any).
PARSE = (
    "$errors = $null; "
    "[System.Management.Automation.Language.Parser]::ParseFile('{path}', [ref]$null, "
    "[ref]$errors) | Out-Null; "
    "if ($errors) {{ $errors | ForEach-Object {{ $_.ToString() }}; exit 1 }}"
)


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="PowerShell (pwsh) is not installed")
@pytest.mark.parametrize("script", POWERSHELL, ids=lambda p: p.name)
def test_powershell_scripts_parse(script):
    result = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            PARSE.format(path=str(script).replace("'", "''")),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("script", SHELL, ids=lambda p: p.name)
def test_shell_scripts_have_unix_line_endings(script):
    assert b"\r\n" not in script.read_bytes()


# What every setup script must do, as text each version contains.
SETUP_STEPS = (
    "3.13",  # the Python version
    "22",  # the Node major version
    "-m venv .venv",
    "requirements-dev.txt",
    "npm ci",
    ".env.example",
    "alembic upgrade head",
    "/api/tags",  # the Ollama check
    "ollama pull",
)


@pytest.mark.parametrize("name", ["setup.sh", "setup.ps1"])
def test_setup_scripts_cover_every_step(name):
    text = (SCRIPTS / name).read_text(encoding="utf-8")
    missing = [step for step in SETUP_STEPS if step not in text]
    assert not missing, f"{name} lacks: {missing}"


@pytest.mark.parametrize("name", ["dev.sh", "dev.ps1"])
def test_dev_scripts_start_both_and_stop_both(name):
    text = (SCRIPTS / name).read_text(encoding="utf-8")
    assert "uvicorn" in text and "backend.app.main:app" in text
    assert "npm" in text and "dev" in text
    assert "Ctrl+C" in text
