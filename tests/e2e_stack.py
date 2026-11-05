"""Start everything the end-to-end suite needs, and stop it all again. Run from anywhere:

    python tests/e2e_stack.py

1. a fresh working directory (default `frontend/e2e/.stack/`) with an empty SQLite database,
   brought to the newest revision with `alembic upgrade head`;
2. the users in `frontend/e2e/users.json`, made with the CLI (`python -m backend.app.cli`);
3. the fake model server (`tests/fake_ollama/server.py`);
4. the backend, with LLM_BASE_URL pointing to the fake server and VERIFICATION_MODE=off;
5. the Vite dev server, forwarding /api to that backend.

It waits until each answers, prints "E2E stack ready", and keeps running until it is stopped
(Ctrl+C, SIGTERM, or Playwright ending its run), then stops every process it started. Each
server's output goes to a log file in the working directory (`backend.log`, `fake_ollama.log`,
`vite.log`), which the CI job keeps when a test fails.

Ports: E2E_FAKE_PORT (11435), E2E_API_PORT (8765), E2E_WEB_PORT (5174). E2E_DIR changes the
working directory. Works on Windows and Linux.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
USERS = FRONTEND / "e2e" / "users.json"
WORKDIR = Path(os.environ.get("E2E_DIR") or FRONTEND / "e2e" / ".stack").resolve()
FAKE_PORT = int(os.environ.get("E2E_FAKE_PORT", "11435"))
API_PORT = int(os.environ.get("E2E_API_PORT", "8765"))
WEB_PORT = int(os.environ.get("E2E_WEB_PORT", "5174"))
WINDOWS = os.name == "nt"
STARTUP_SECONDS = 120

processes: list[tuple[str, subprocess.Popen]] = []
log_files: list = []


def say(message: str) -> None:
    print(f"[e2e-stack] {message}", flush=True)


def backend_env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "DATABASE_URL": f"sqlite:///{(WORKDIR / 'e2e.db').as_posix()}",
            "LLM_BASE_URL": f"http://127.0.0.1:{FAKE_PORT}",
            "LLM_MODEL": "qwen2.5:3b",
            "LLM_CACHE": "false",
            "VERIFICATION_MODE": "off",
            "ASSESSMENT_MODE": "hybrid",
            "UPLOAD_DIR": str(WORKDIR / "uploads"),
            "OFFER_DIR": str(WORKDIR / "offers"),
            "HTTP_CACHE_DIR": str(WORKDIR / "cache" / "http"),
            "PUBLIC_BASE_URL": f"http://localhost:{WEB_PORT}",
            "JOB_WORKERS": "true",
            "PYTHONUNBUFFERED": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    # The repository's own .env (a developer's settings) must not leak into the run; every
    # setting above is passed explicitly, and environment variables win over .env.
    return env


def run(args: list[str], env: dict[str, str], stdin: str | None = None) -> None:
    result = subprocess.run(
        args, cwd=ROOT, env=env, input=stdin, text=True, capture_output=True, check=False
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Command failed ({result.returncode}): {' '.join(args)}\n{result.stdout}"
            f"{result.stderr}"
        )


def start(name: str, args: list[str], env: dict[str, str], cwd: Path = ROOT) -> None:
    log = open(WORKDIR / f"{name}.log", "w", encoding="utf-8")  # closed in stop_all
    log_files.append(log)
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0
    process = subprocess.Popen(
        args,
        cwd=cwd,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=flags,
        start_new_session=not WINDOWS,
    )
    processes.append((name, process))
    say(f"started {name} (pid {process.pid}), log {WORKDIR / f'{name}.log'}")


def wait_for(name: str, url: str) -> None:
    deadline = time.monotonic() + STARTUP_SECONDS
    while time.monotonic() < deadline:
        for proc_name, process in processes:
            if process.poll() is not None:
                raise SystemExit(f"{proc_name} exited early; see {WORKDIR / f'{proc_name}.log'}")
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status < 500:
                    say(f"{name} is up at {url}")
                    return
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(0.5)
    raise SystemExit(f"{name} did not answer at {url} within {STARTUP_SECONDS} seconds")


def stop_all(*_args) -> None:
    for name, process in reversed(processes):
        if process.poll() is not None:
            continue
        say(f"stopping {name}")
        if WINDOWS:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                capture_output=True,
                check=False,
            )
        else:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                continue
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            if not WINDOWS:
                os.killpg(process.pid, signal.SIGKILL)
    processes.clear()
    for log in log_files:
        log.close()
    log_files.clear()


def fresh_workdir() -> None:
    if WORKDIR.exists():
        shutil.rmtree(WORKDIR)
    (WORKDIR / "uploads").mkdir(parents=True)


def create_users(env: dict[str, str]) -> None:
    users = json.loads(USERS.read_text(encoding="utf-8"))
    for key, user in users.items():
        if key.startswith("_"):
            continue
        run(
            [
                sys.executable,
                "-m",
                "backend.app.cli",
                "create-user",
                "--email",
                user["email"],
                "--name",
                user["name"],
                "--role",
                user["role"],
            ],
            env,
            stdin=f"{user['password']}\n{user['password']}\n",
        )
        say(f"created {user['role']} {user['email']}")


def main() -> int:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    if hasattr(signal, "SIGBREAK"):  # Windows console close / Ctrl+Break
        signal.signal(signal.SIGBREAK, lambda *_: sys.exit(0))
    fresh_workdir()
    env = backend_env()
    try:
        run([sys.executable, "-m", "alembic", "upgrade", "head"], env)
        say("database migrated")
        create_users(env)

        uvicorn = [sys.executable, "-m", "uvicorn", "--host", "127.0.0.1"]
        fake_app = "tests.fake_ollama.server:app"
        start("fake_ollama", [*uvicorn, fake_app, "--port", str(FAKE_PORT)], env)
        wait_for("fake model server", f"http://127.0.0.1:{FAKE_PORT}/api/tags")
        start("backend", [*uvicorn, "backend.app.main:app", "--port", str(API_PORT)], env)
        wait_for("backend", f"http://127.0.0.1:{API_PORT}/api/health")

        web_env = dict(env, CVERE_API_URL=f"http://127.0.0.1:{API_PORT}")
        npm = shutil.which("npm") or "npm"
        start(
            "vite",
            [npm, "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
            web_env,
            cwd=FRONTEND,
        )
        wait_for("vite", f"http://localhost:{WEB_PORT}/api/health")
        say("E2E stack ready")
        while all(process.poll() is None for _, process in processes):
            time.sleep(1)
        dead = [name for name, process in processes if process.poll() is not None]
        say(f"stopped because {', '.join(dead)} exited")
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        stop_all()


if __name__ == "__main__":
    sys.exit(main())
