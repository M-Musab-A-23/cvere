#!/usr/bin/env bash
# Set up CVere for development on Linux or macOS. Run from anywhere:
#
#     bash scripts/setup.sh            # set up, or bring an existing setup up to date
#     bash scripts/setup.sh --force    # reinstall the Python and Node packages
#
# It checks Python 3.13 and Node 22, creates .venv, installs the backend and dev requirements,
# runs `npm ci` in frontend/, copies .env.example to .env if there is no .env, migrates the
# database and checks that Ollama is reachable and has the configured model. Running it again
# only does what is missing: packages are reinstalled only when a requirements file or
# package-lock.json changed since the last run (or with --force).
#
# Environment: PYTHON names the Python 3.13 interpreter if it is not found on its own.

set -euo pipefail

REQUIRED_PYTHON="3.13"
REQUIRED_NODE_MAJOR=22

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

FORCE=0
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    -h | --help)
      sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (try --help)" >&2
      exit 2
      ;;
  esac
done

step() { printf '\n==> %s\n' "$*"; }
ok() { printf '    ok: %s\n' "$*"; }
warn() { printf '    warning: %s\n' "$*"; }
fail() {
  printf '\nSetup stopped: %s\n' "$*" >&2
  exit 1
}

# sha256 of the given files, with whichever tool this system has
checksum() {
  if command -v sha256sum >/dev/null 2>&1; then
    cat "$@" | sha256sum | cut -d' ' -f1
  else
    cat "$@" | shasum -a 256 | cut -d' ' -f1
  fi
}

# ---------- Python ----------
step "Python $REQUIRED_PYTHON"
PY=""
for candidate in "${PYTHON:-}" "python$REQUIRED_PYTHON" python3 python; do
  [ -n "$candidate" ] || continue
  command -v "$candidate" >/dev/null 2>&1 || continue
  version="$("$candidate" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || true)"
  if [ "$version" = "$REQUIRED_PYTHON" ]; then
    PY="$(command -v "$candidate")"
    break
  fi
done
[ -n "$PY" ] || fail "Python $REQUIRED_PYTHON was not found. Install it (https://www.python.org/downloads/, or your package manager, e.g. 'sudo apt install python3.13 python3.13-venv' or 'brew install python@3.13'), or set PYTHON=/path/to/python3.13."
ok "$("$PY" --version) at $PY"

# ---------- Node ----------
step "Node $REQUIRED_NODE_MAJOR"
command -v node >/dev/null 2>&1 || fail "Node.js was not found. Install Node $REQUIRED_NODE_MAJOR LTS (https://nodejs.org/ or nvm: 'nvm install $REQUIRED_NODE_MAJOR')."
command -v npm >/dev/null 2>&1 || fail "npm was not found; it comes with Node.js. Reinstall Node $REQUIRED_NODE_MAJOR."
NODE_VERSION="$(node --version)"
NODE_MAJOR="${NODE_VERSION#v}"
NODE_MAJOR="${NODE_MAJOR%%.*}"
if [ "$NODE_MAJOR" -lt "$REQUIRED_NODE_MAJOR" ]; then
  fail "Node $NODE_VERSION is too old; Node $REQUIRED_NODE_MAJOR is needed (CI uses $REQUIRED_NODE_MAJOR)."
elif [ "$NODE_MAJOR" -ne "$REQUIRED_NODE_MAJOR" ]; then
  warn "Node $NODE_VERSION found; CI uses Node $REQUIRED_NODE_MAJOR. It will probably work."
else
  ok "Node $NODE_VERSION"
fi

# ---------- virtual environment ----------
step "Virtual environment (.venv)"
VENV_PY="$ROOT/.venv/bin/python"
if [ -x "$VENV_PY" ]; then
  venv_version="$("$VENV_PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || echo broken)"
  if [ "$venv_version" != "$REQUIRED_PYTHON" ]; then
    fail ".venv uses Python $venv_version, not $REQUIRED_PYTHON. Delete the .venv folder and run this script again."
  fi
  ok ".venv already exists"
else
  "$PY" -m venv .venv || fail "Could not create .venv. On Debian or Ubuntu install the venv module: 'sudo apt install python3.13-venv'."
  ok "created .venv"
fi

# ---------- Python packages ----------
step "Backend and dev requirements"
REQ_STAMP=".venv/.cvere-requirements.sha256"
REQ_HASH="$(checksum backend/requirements.txt backend/requirements-dev.txt)"
if [ "$FORCE" -eq 0 ] && [ -f "$REQ_STAMP" ] && [ "$(cat "$REQ_STAMP")" = "$REQ_HASH" ]; then
  ok "up to date (the requirements files have not changed)"
else
  "$VENV_PY" -m pip install --quiet --upgrade pip
  "$VENV_PY" -m pip install --quiet -r backend/requirements-dev.txt
  echo "$REQ_HASH" >"$REQ_STAMP"
  ok "installed backend/requirements-dev.txt (includes backend/requirements.txt)"
fi

# ---------- Node packages ----------
step "Frontend packages (npm ci)"
NPM_STAMP="frontend/node_modules/.cvere-lock.sha256"
NPM_HASH="$(checksum frontend/package-lock.json)"
if [ "$FORCE" -eq 0 ] && [ -f "$NPM_STAMP" ] && [ "$(cat "$NPM_STAMP")" = "$NPM_HASH" ]; then
  ok "up to date (package-lock.json has not changed)"
else
  (cd frontend && npm ci --no-audit --no-fund --loglevel=error)
  echo "$NPM_HASH" >"$NPM_STAMP"
  ok "installed frontend/node_modules"
fi

# ---------- .env ----------
step "Configuration (.env)"
if [ -f .env ]; then
  ok ".env already exists; left as it is"
else
  cp .env.example .env
  ok "copied .env.example to .env (edit it to change the database or the model)"
fi
mkdir -p data/uploads

# ---------- database ----------
step "Database migrations (alembic upgrade head)"
"$VENV_PY" -m alembic upgrade head || fail "The migration failed. If cvere.db was made before the migrations existed, delete it once and run this script again (see the README, Database)."
ok "database is at the newest revision"

# ---------- Ollama ----------
step "Local model (Ollama)"
# The values the backend will use: the environment wins over .env, as in backend/app/config.py.
read_setting() {
  "$VENV_PY" -c "from backend.app.config import settings; print(settings.$1)"
}
LLM_BASE_URL="$(read_setting llm_base_url)"
LLM_MODEL="$(read_setting llm_model)"
OLLAMA_STATE="$("$VENV_PY" - "$LLM_BASE_URL" "$LLM_MODEL" <<'PY'
import sys

import httpx

base, model = sys.argv[1].rstrip("/"), sys.argv[2]
try:
    response = httpx.get(f"{base}/api/tags", timeout=3.0)
    response.raise_for_status()
    names = {m.get("name", "") for m in response.json().get("models", [])}
except Exception:
    print("unreachable")
    raise SystemExit(0)
wanted = model if ":" in model else f"{model}:latest"
print("ready" if wanted in names or model in names else "missing")
PY
)"
OLLAMA_OK=0
case "$OLLAMA_STATE" in
  ready)
    ok "Ollama answers at $LLM_BASE_URL and has $LLM_MODEL"
    OLLAMA_OK=1
    ;;
  missing)
    warn "Ollama answers at $LLM_BASE_URL but the model $LLM_MODEL is not pulled. Run:"
    printf '\n        ollama pull %s\n\n' "$LLM_MODEL"
    ;;
  *)
    warn "Ollama does not answer at $LLM_BASE_URL. Install it from https://ollama.com, start it"
    warn "('ollama serve', or the Ollama app), then pull the model:"
    printf '\n        ollama pull %s\n\n' "$LLM_MODEL"
    warn "Without it the app still runs: rubrics, assessments and kits use their fallbacks."
    ;;
esac

# ---------- next steps ----------
step "Setup finished"
cat <<EOF
Next steps:

  1. Create your first admin (the password is asked for on the terminal):
       .venv/bin/python -m backend.app.cli create-user --email you@example.com --name "Your Name" --role admin
     or load the synthetic demo data instead (see docs/demo-guide.md):
       .venv/bin/python -m scripts.seed_demo --yes

  2. Start the backend and the frontend together (Ctrl+C stops both):
       bash scripts/dev.sh

  3. Open http://localhost:5173 (API docs: http://localhost:8000/docs)

  Tests:  .venv/bin/python -m pytest backend -q      and   (cd frontend && npm test)
EOF
if [ "$OLLAMA_OK" -eq 0 ]; then
  printf '\n  Remember the model: ollama pull %s\n' "$LLM_MODEL"
fi
