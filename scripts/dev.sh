#!/usr/bin/env bash
# Start the backend (uvicorn, port 8000) and the frontend (Vite, port 5173) together, with each
# line of output labelled [backend] or [frontend]. Ctrl+C stops both. Run scripts/setup.sh first.
#
#     bash scripts/dev.sh

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

BACKEND_PORT="${BACKEND_PORT:-8000}"
VENV_PY="$ROOT/.venv/bin/python"

if [ ! -x "$VENV_PY" ]; then
  echo "No .venv found. Run 'bash scripts/setup.sh' first." >&2
  exit 1
fi
if [ ! -d frontend/node_modules ]; then
  echo "No frontend/node_modules found. Run 'bash scripts/setup.sh' first." >&2
  exit 1
fi

# Each service runs in its own process group (job control on), so stopping it also stops the
# processes it started: uvicorn's reloader and Vite's esbuild.
set -m

label() {
  # Prefix every line; flush each one so the two streams interleave as they happen.
  local name="$1"
  while IFS= read -r line || [ -n "$line" ]; do
    printf '[%s] %s\n' "$name" "$line"
  done
}

"$VENV_PY" -m uvicorn backend.app.main:app --reload --port "$BACKEND_PORT" \
  > >(label backend) 2>&1 &
BACKEND_PID=$!

(cd frontend && exec npm run dev) > >(label frontend) 2>&1 &
FRONTEND_PID=$!
set +m  # groups are made; no job notices from here on

STOPPING=0
stop() {
  [ "$STOPPING" -eq 1 ] && return
  STOPPING=1
  echo
  echo "Stopping the backend and the frontend..."
  for pid in "$BACKEND_PID" "$FRONTEND_PID"; do
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
  done
  # Give them a moment, then make sure.
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if ! kill -0 "$BACKEND_PID" 2>/dev/null && ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
      break
    fi
    sleep 0.5
  done
  for pid in "$BACKEND_PID" "$FRONTEND_PID"; do
    kill -KILL -- "-$pid" 2>/dev/null || true
  done
  echo "Stopped."
}
trap 'stop; exit 130' INT TERM
trap stop EXIT

cat <<EOF
CVere is starting:
  backend   http://localhost:$BACKEND_PORT   (API docs: http://localhost:$BACKEND_PORT/docs)
  frontend  http://localhost:5173
Press Ctrl+C to stop both.

EOF

# Wait until either one exits (portable: macOS ships bash 3.2, which has no `wait -n`).
while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
  sleep 1
done
if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
  echo "The backend stopped; stopping the frontend too." >&2
else
  echo "The frontend stopped; stopping the backend too." >&2
fi
exit 1
