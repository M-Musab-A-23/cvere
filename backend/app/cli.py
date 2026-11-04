"""Command line tools. Run from the repository root:

    python -m backend.app.cli create-user --email sara@example.com --name "Sara Khan" --role admin

The password is asked for on the terminal (or read from piped input, for scripts); it is never
taken as an argument, so it does not end up in the shell history or the process list. Nothing
creates a user automatically: the first admin is made with this command.
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from . import auth
from .audit import Actor, record
from .db import SessionLocal
from .models import User, UserRole

CLI_ACTOR = Actor("command line")


def create_user(email: str, name: str, role: str, password: str) -> User:
    """Create the user, or raise ValueError saying why not."""
    email = email.strip().lower()
    name = name.strip()
    if "@" not in email or " " in email:
        raise ValueError("That does not look like an email address")
    if not name:
        raise ValueError("The name cannot be empty")
    problem = auth.check_password_rules(password)
    if problem:
        raise ValueError(problem)
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == email)) is not None:
            raise ValueError(f"A user with the email {email} already exists")
        user = User(
            email=email,
            full_name=name,
            role=UserRole(role),
            password_hash=auth.hash_password(password),
            is_active=True,
            must_change_password=False,
        )
        db.add(user)
        db.flush()
        record(db, CLI_ACTOR, "user_created", "user", user.id, {"email": email, "role": role})
        db.commit()
        db.refresh(user)
        db.expunge(user)
        return user


def _secret(prompt: str) -> str:
    """Ask on the terminal without echo. When input is piped (a script), read a line from it
    instead; getpass cannot do that on Windows."""
    if sys.stdin is not None and sys.stdin.isatty():
        return getpass.getpass(prompt)
    print(prompt, end="", file=sys.stderr, flush=True)
    return sys.stdin.readline().rstrip("\r\n")


def _ask_password() -> str:
    first = _secret("Password: ")
    if _secret("Repeat the password: ") != first:
        raise ValueError("The two passwords are not the same")
    return first


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-user", help="create a user; asks for the password")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--role", required=True, choices=[r.value for r in UserRole])
    args = parser.parse_args(argv)
    try:
        user = create_user(args.email, args.name, args.role, _ask_password())
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Created {user.role.value} {user.email} (id {user.id})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
