# CVere

*Pronounced "severe".* An evidence-verifying, multiagent hiring pipeline: job posting, application, screening, shortlisting, interview scheduling, interview, and decision. AI agents gather and check the evidence; people make every decision. All models are self-hosted.

Final Year Design Project, BESE, SEECS, NUST.
Team: Muhammad Musab Abdullah, Abdul Manan, Abdul Rehman.
Advisor: Dr. Syed Imran Ali. Co-Advisor: Prof. Maajid Maqbool.

## Repository layout

```
agents/       rubric generator, section agents, verification
backend/      FastAPI app, database models, pipeline stages
frontend/     React app: careers page, candidate portal, recruiter workspace
evaluation/   baselines B1 to B3 and the experiment harness
docs/         SRS, SDS, test plan
```

## Getting started (Windows, PowerShell)

Requirements: Python 3.11 or newer, Node 20 or newer, and [Ollama](https://ollama.com) for the local model.

**1. Local model**

```powershell
ollama pull qwen2.5:3b
```

**2. Backend**, from the repository root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
copy .env.example .env
uvicorn backend.app.main:app --reload
```

API docs: http://localhost:8000/docs

**3. Frontend**, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

App: http://localhost:5173

**4. Tests**, from the repository root:

```powershell
pytest backend
cd frontend; npm test
```

## Development workflow

- Branch from an up-to-date `main` and name branches `feature/<topic>`, `fix/<topic>` or `chore/<topic>`.
- Lint and format check, from the repository root with the virtual environment active:

  ```powershell
  pip install -r backend
equirements-dev.txt
  ruff check .
  ruff format --check .   # run `ruff format .` to fix
  ```

- Tests, with coverage:

  ```powershell
  pytest backend -q --cov=backend/app --cov=agents
  ```

- Frontend build: `cd frontend; npm ci; npm run build`.
- Open a pull request against `main`. The `backend` and `frontend` CI checks must pass and 1 review is required before merging.

## Database

Tables are created with `create_all` and there are no migrations yet, so a schema change does not alter existing tables. The rubric tables changed in M2 (rubric versions, status, source, warnings): delete the development database (`cvere.db` by default, see `DATABASE_URL` in `.env`) and restart the API.

Nullable columns added by later milestones (for example `assessments.mode` and `assessments.fit_adjusted` in M4 calibration, and `jobs.shortlist_target` in M6) are added to an existing table when the API starts; any other schema change still needs a fresh database. M6 added the stage value `rejected`; it is stored as text in SQLite, but a PostgreSQL enum type would need an `ALTER TYPE` (see the Alembic issue).

## Scoring modes

`ASSESSMENT_MODE` in `.env` selects how the section agents turn evidence into levels: `holistic` (the model picks a level), `checklist` (the model answers yes/no questions about each level and code derives the level) or `hybrid` (checklist, checked against counts and durations taken from the claims). `CHECKLIST_BATCH_SIZE` sets how many dimensions share one model call. Each assessment records the mode it used. The comparison of the modes is in `evaluation/README.md`.

## Ranking and shortlisting

When an assessment finishes, the job's candidates are ranked again and the result is stored as a snapshot (history is kept; the latest is current). The ranking is a suggestion for the recruiter, not a decision:

- Each candidate gets an uncertainty band around `fit_adjusted`: a level with confidence below 0.5 counts as +/-1 and a dimension with no evidence as 0 to 2. The rule is in the docstring of `agents/ranking/rank.py`, and the thresholds are in its `CONFIG`.
- Tiers come from the band and the flags: `strong_match`, `possible_match`, `insufficient_evidence` (coverage below 50%) and `unlikely_match`. Candidates whose bands overlap within a tier are shown as tied, not as 4th and 5th.
- The rank is also recomputed 50 times with every rubric weight changed by up to 15%; the candidate's stability is `stable`, `moderate` or `sensitive`.
- The suggested shortlist is every strong match plus possible matches up to the job's `shortlist_target` (default 5). Anyone with a contradicted-claim flag is suggested only with that flag listed as something to check.
- Stages: `applied`, `screened` (assessment done), then the recruiter moves a candidate to `shortlisted` or `rejected`. A shortlisted candidate can go back to `screened` (undo). Other moves return 409. Shortlisting someone who was not suggested, or rejecting someone who was, needs a written reason of at least 10 characters. Every decision is stored with the snapshot it was made on and written to the audit log.
- Names are hidden in the Ranking tab unless the recruiter chooses to show them; that is recorded.

## Data handling

Candidate CVs and evaluation data live in `data/` and model weights in `models/`. Both are excluded from git and must never be committed.

## Routes

Candidates: `/careers`, `/careers/:jobId`, `/careers/:jobId/apply`, `/application/submitted`, `/status/:token`.
Recruiters: `/recruiter/jobs`, `/recruiter/jobs/new`, `/recruiter/jobs/:jobId` (tabs: job and rubric, applications, ranking; `?tab=ranking` opens the ranking directly).

Demo flow: create a job, generate and approve its rubric, publish it, then apply from `/careers`.

## TODO

- Authentication. The recruiter screens have no login yet ("Demo mode: no login" is shown in their header) and the recruiter API endpoints are open. Add sign-in and role checks before any real use.
