"""The create-user command, with the password prompt mocked."""

import getpass

import pytest

from backend.app import auth, cli
from backend.app.db import SessionLocal
from backend.app.models import AuditLog, User


def answers(monkeypatch, *passwords):
    """The terminal prompt, mocked: the answers come one by one."""
    queue = list(passwords)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": queue.pop(0))


def run(monkeypatch, email, role="recruiter", name="Sara Khan", passwords=("a long password",) * 2):
    answers(monkeypatch, *passwords)
    return cli.main(["create-user", "--email", email, "--name", name, "--role", role])


def stored(email):
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).first()


def test_create_user_makes_a_user_with_a_hashed_password(monkeypatch, capsys):
    assert run(monkeypatch, "Cli.User@Example.com", role="admin") == 0
    user = stored("cli.user@example.com")
    assert (user.full_name, user.role.value, user.is_active) == ("Sara Khan", "admin", True)
    assert user.password_hash.startswith("$argon2") and "a long password" not in user.password_hash
    assert auth.verify_password(user.password_hash, "a long password")
    assert "Created admin cli.user@example.com" in capsys.readouterr().out
    with SessionLocal() as db:
        entry = db.query(AuditLog).filter_by(action="user_created", entity_id=user.id).one()
    assert entry.detail["role"] == "admin"


def test_the_password_is_never_an_argument(monkeypatch):
    with pytest.raises(SystemExit):
        cli.main(
            ["create-user", "--email", "x@example.com", "--name", "X", "--role", "admin",
             "--password", "secret secret"]
        )  # fmt: skip


def test_a_short_password_a_mismatch_a_duplicate_and_a_bad_role_are_refused(monkeypatch, capsys):
    assert run(monkeypatch, "short@example.com", passwords=("short", "short")) == 1
    assert "at least 10 characters" in capsys.readouterr().err
    assert (
        run(monkeypatch, "mismatch@example.com", passwords=("a long password", "another one")) == 1
    )
    assert "not the same" in capsys.readouterr().err
    assert stored("short@example.com") is None and stored("mismatch@example.com") is None

    assert run(monkeypatch, "twice@example.com") == 0
    assert run(monkeypatch, "TWICE@example.com") == 1
    assert "already exists" in capsys.readouterr().err

    answers(monkeypatch, "a long password", "a long password")
    with pytest.raises(SystemExit):
        cli.main(["create-user", "--email", "r@example.com", "--name", "R", "--role", "boss"])


def test_piped_input_is_read_as_two_lines_when_there_is_no_terminal(monkeypatch, capsys):
    import io

    monkeypatch.setattr(cli.sys, "stdin", io.StringIO("a long password\na long password\n"))
    code = cli.main(
        ["create-user", "--email", "piped@example.com", "--name", "P", "--role", "admin"]
    )
    assert code == 0
    assert auth.verify_password(stored("piped@example.com").password_hash, "a long password")
    assert "a long password" not in capsys.readouterr().out
