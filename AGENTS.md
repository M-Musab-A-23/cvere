# AGENTS.md

CVere is an evidence-verifying hiring pipeline: FastAPI + SQLAlchemy/Alembic backend, React 18 + Vite frontend, and a self-hosted Ollama model. `README.md` is the authoritative behavior reference; `docs/` holds the SRS, SDS, test plan, privacy and fairness notes. Read the relevant README section before changing pipeline behavior.

## Setup and run

- Windows: `.\scripts\setup.ps1`, then `.\scripts\dev.ps1`. Linux/macOS: `bash scripts/setup.sh`, then `bash scripts/dev.sh`.
- By hand: create `.venv` with Python 3.13, `pip install -r backend\requirements-dev.txt`, copy `.env.example` to `.env`, `alembic upgrade head`, `uvicorn backend.app.main:app --reload`.
- Frontend: `cd frontend; npm ci; npm run dev`. App on 5173, API on 8000 (`/docs` in development).
- Node 22 is required (CI uses 22); Python 3.13 is required.
- Ollama model: `ollama pull qwen2.5:3b`. Without it the app still runs on fallbacks, but real model paths are not exercised.
- First user: `python -m backend.app.cli create-user --email you@example.com --name "Your Name" --role admin`. The password is prompted (or read from two stdin lines), never passed as an argument. Demo data: `python -m scripts.seed_demo --yes`.
- Containers: `docker compose up -d --build`, then once `docker compose exec ollama ollama pull qwen2.5:3b`; see `docs/docker.md`.

## Verification commands

Run backend checks from the repository root with the venv active, in this order:

```powershell
ruff check .
ruff format --check .        # ruff format . to fix
alembic upgrade head
alembic check
pytest backend -q --cov=backend/app --cov=agents
```

Run frontend checks from `frontend/`:

```powershell
npm run lint
npm run typecheck
npm test
npm run build
```

- One backend test: `pytest backend/tests/test_file.py -q` or `pytest backend/tests/test_file.py::test_name -q`.
- One frontend test: `npx vitest run src/path/to/file.test.ts`.
- End-to-end: `cd frontend; npm run e2e`. This starts `tests/e2e_stack.py` (fake Ollama, fresh SQLite database, backend, Vite). Scenarios share state and run in file order, so run the whole suite, not one file. Needs `npx playwright install chromium`.
- The pull-request `commit-hygiene` CI job runs both `python scripts/commit_hygiene.py` and `python scripts/tool_names_check.py`.

## Database and migrations

- The schema is created and changed only by Alembic migrations in `backend/migrations/`. The server refuses to start if the database is not at the newest revision. Do not add `create_all`.
- After changing a model: `alembic revision --autogenerate -m "describe the change"`, read the generated migration, then run `alembic check`. CI fails on pending model changes.
- Enums are string columns with CHECK constraints (`native_enum=False`). To add a value, edit the Python enum and the migration constraint; never use `ALTER TYPE`.
- A development database made before the Alembic baseline (`cvere.db` by default) must be deleted once before the first `alembic upgrade head`.
- Tests build their own database by running the migrations. `TEST_DATABASE_URL` must contain "test" in the database name because the test setup empties it first.

## Test quirks

- Tests run with `JOB_WORKERS=false`; `backend/tests/conftest.py` drains the queue inline after each response. Opt in with the `real_background_tasks` fixture for parse jobs, or `real_assessment` for verify/assess (and the whole chain).
- Tests default to `ASSESSMENT_MODE=holistic` and `VERIFICATION_MODE=off`. Model calls are stubbed as unreachable; patch `backend.app.llm.generate_json` when a test needs model output.
- Every `TestClient` is logged in as an admin by default with a real session and CSRF header. Use the `anonymous` fixture or `helpers.login_as` to test other access.
- Every API route must declare `require_role(...)` and be added to the permission matrix in `backend/tests/test_route_protection.py`. That test walks the real route table and fails otherwise.
- `conftest.py` scans every JSON response for secret-like fields. Do not return password hashes, tokens, session data, CSRF values or `*_hash` fields.

## Architecture

- `agents/` contains pure pipeline packages: rubric, assessment, ranking, interview, verification. Agents never call each other; they read and write the shared records in `backend/app/models.py`.
- Slow work is rows in `queue_jobs`. Model-calling kinds (`parse`, `rubric`, `assess`, `interview_kit`) run on one model worker thread, serialized so the model server gets one call at a time; verification, ranking, offer expiry and retention run on a second worker.
- A finished job enqueues the next pipeline stage in the same database transaction that marks it done. The chain is parse, then verify, then assess, then rank.
- `backend/app/routers/` is thin HTTP; business logic lives in the `*_service.py` modules; `backend/app/handlers.py` maps job kinds to work.
- Configuration is `backend/app/config.py` via pydantic-settings. Environment variables override `.env`.
- Fairness data (`demographic_responses`) must never be read by agents, scoring, ranking, interview or decision code. `backend/tests/test_fairness_isolation.py` enforces this.

## Frontend

- The frontend is mid-migration from `.jsx` to TypeScript. New files should be `.ts`/`.tsx`; ESLint is strict for TypeScript and only warns on legacy `.jsx`.
- No emoji and no text symbols standing in for icons in UI, docs, comments or commit messages. Use `<Icon name="..." />` from `frontend/src/components/ui/Icon.tsx` (lucide-react). An icon-only button needs an `aria-label`; an icon beside text is decorative. `src/noEmoji.test.ts` scans the repo and fails on forbidden characters.
- The home page 3D scene must stay in its own lazy chunk: three.js and `SceneCanvas` are loaded only through `LazyScene.tsx`. `src/pages/home/scene/chunking.test.ts` fails on static imports.
- The workspace lives under `/app/...` in `frontend/src/App.jsx`. The `/recruiter/...` paths are legacy redirects. The Routes section of `README.md` still lists the old paths, so trust `App.jsx` over it.

## Repo rules that are easy to miss

- Do not add `Co-authored-by:` trailers, "Generated with" text, tool session links, or AI coding tool names to commit messages, pull request descriptions, code, docs or config. `commit-hygiene` and `scripts/tool_names_check.py` fail on these; only `evaluation/` is exempt from the tracked-file check. This is a project policy: no tool attribution anywhere.
- Never commit `.env`, `data/` (CVs, caches, offers, databases) or `models/`; all are gitignored.
- Branch from `main` as `feature/<topic>`, `fix/<topic>` or `chore/<topic>`. Open a pull request against `main`; all CI checks must pass and one review is required.
