# Test Plan

**CVere: Beyond Automation: Leveraging Agentic AI to Optimize Talent Acquisition Pipelines**

Final Year Design Project, Bachelor of Software Engineering, SEECS, NUST.

| | |
|---|---|
| Test plan identifier | CVERE-TP-01 |
| Team | Muhammad Musab Abdullah, Abdul Manan, Abdul Rehman |
| Advisor | Dr. Syed Imran Ali |
| Co-advisor | Prof. Maajid Maqbool |
| Document | Test plan (structure of IEEE 829-2008) |
| Status | Baseline, brought up to date on 15 December 2026 (version 1.1): inventory and coverage re-measured, M2 and M3 requirements added |
| Related documents | [SRS](srs.md), [SDS](sds.md), [Traceability matrix](traceability.md), [evaluation/README.md](../evaluation/README.md), [docs/fairness.md](fairness.md) |

## Contents

1. [Introduction](#1-introduction)
2. [Test items](#2-test-items)
3. [Features to be tested](#3-features-to-be-tested)
4. [Features not to be tested](#4-features-not-to-be-tested)
5. [Approach](#5-approach)
6. [Current test inventory](#6-current-test-inventory)
7. [Item pass and fail criteria](#7-item-pass-and-fail-criteria)
8. [Entry and exit criteria](#8-entry-and-exit-criteria)
9. [Suspension criteria and resumption](#9-suspension-criteria-and-resumption)
10. [Test deliverables](#10-test-deliverables)
11. [Environmental needs](#11-environmental-needs)
12. [Responsibilities](#12-responsibilities)
13. [Risks and contingencies](#13-risks-and-contingencies)
14. [Known limitations](#14-known-limitations)

---

## 1. Introduction

This plan describes how CVere is tested: what is tested, at which levels, in which environments,
with which criteria, and what the current suites contain. It covers the automated suites that run
on every pull request and the checks that need the real model or the network and are run by hand.
The requirements under test are those of the [SRS](srs.md); the [traceability
matrix](traceability.md) maps each requirement to the test functions that verify it.

## 2. Test items

| Item | Location | Version |
|---|---|---|
| Backend API, services and workers | `backend/app/` | `main` |
| Agent packages | `agents/` | `main` |
| Database migrations | `backend/migrations/` | `main` |
| Frontend | `frontend/src/` | `main` |
| Evaluation harness and scripts | `evaluation/`, `scripts/` | `main` |
| CI workflow | `.github/workflows/ci.yml` | `main` |

## 3. Features to be tested

Every functional requirement FR-01 to FR-88 and every non-functional requirement NFR-01 to
NFR-33 of the SRS (version 2.0), grouped as below. For the 15 requirements whose status is
*Partial (rule-based)* (FR-14, FR-15, FR-20, FR-24 to FR-35) the tests verify the rule-based
baseline; passing them does not make the requirement complete, and the LLM-driven versions get
their own test cases when they are built in FYDP-II.

| Group | Requirements |
|---|---|
| Stage 1, job posting and rubrics (M1, M2) | FR-01 to FR-07, FR-84 to FR-88 |
| Stage 2, application and parsing (M1, M3) | FR-08 to FR-13, FR-76 to FR-83 |
| Stage 3, screening and verification (M4, M5) | FR-14 to FR-29 |
| Stage 4, ranking and shortlisting (M6) | FR-30 to FR-38 |
| Stages 5 and 6, scheduling and interviews (M7) | FR-39 to FR-51 |
| Stage 7, decisions, offers, feedback and reviews (M8) | FR-52 to FR-59 |
| Fairness monitoring (M9) | FR-60 to FR-63 |
| Workspace, login and roles (M10) | FR-64 to FR-72 |
| Background job queue | FR-73 to FR-75 |
| Privacy, fairness, explainability, security | NFR-01 to NFR-17 |
| Performance, reliability, maintainability, accessibility | NFR-18 to NFR-33 |

## 4. Features not to be tested

| Feature | Reason |
|---|---|
| The accuracy of the language model itself | Outside the system; measured only through the evaluation set (Section 5.9) |
| Availability and content of GitHub, Crossref, arXiv and linked pages | External services; automated tests use recorded responses, the live check is run by hand |
| Email delivery | The system sends no email |
| Browser compatibility across vendors | Frontend tests run in jsdom; layouts were checked by hand in one browser |
| Load beyond a single laptop | The design target is one machine with one model caller |

## 5. Approach

### 5.1 Unit tests (backend and agents)

Pure functions and agent logic are tested on constructed inputs, including the boundaries of
every rule: the checklist climb and its gaps, the hybrid rule table, the confidence penalty and
floor, the band clamping, the tier thresholds, the tie chain, the sensitivity labels, the
decision packet combination, the four-fifths bounds (0.8 and 1.25 themselves), the suppression
boundary (9 and 10), and Fisher's exact test against published values. Model calls are stubbed
with fixed answers or pointed at a dead port; HTTP is mocked with `respx`. Tool: `pytest`.

### 5.2 Integration and API tests

The FastAPI application is exercised through its HTTP interface with a test client, a real
database built by the migrations, and the queue run in the test process (`JOB_WORKERS=false`; the
tests drain the queue themselves). Each module's flows are tested end to end: apply to parse to
verify to assess to rank, shortlisting and its reasons, invitations to bookings to scorecards,
decisions to approval to offer, feedback and reviews, fairness reports. Tests log in as each role
and check both the allowed path and the refusals (401, 403, 404, 409, 422).

### 5.3 Security tests

`backend/tests/test_route_protection.py` walks the real route table: every route must be on the
public allowlist or declare its roles, the allowlist may hold no stale entries, and the server
must give a visitor and each role exactly the access of the permission matrix (195 collected
cases). `test_auth.py` covers sessions, CSRF, password hashing, rate limits and enumeration;
`test_verification_http.py` covers the SSRF defences of the HTTP client (private addresses,
redirects, DNS pinning, size and time limits).

### 5.4 Static checks

`backend/tests/test_fairness_isolation.py` parses the source of every scoring, ranking,
verification, interview and decision module and fails if any of them imports the demographic
model or names its table (85 collected cases); it also checks that the detector catches each way
in and that its module list is real. `test_notes.py` checks that no prompt building code reads
notes. `ruff check .` and `ruff format --check .` run in CI.

### 5.5 Frontend tests

Components and pages are tested with Vitest, Testing Library and jsdom, with the API client
mocked. Every workspace page has its own test file covering its loading skeleton, an error whose
retry shows the loading state at once, its empty state, the main data and every role rule; the
pages are the dashboard, the jobs list, the new job and job form, the job page and its tabs (rubric
editor, applications, ranking and comparison, interview plan), the board, the candidate page and
its eight tabs (CV, interviews, decision with offer and feedback, notes, timeline among them), My
interviews, the interview page, availability, approvals, review requests, fairness, users, data
retention and activity. The public pages (home, careers, job, apply, status, sign-in and request
access, change password) have their own files. Guards: `src/noEmoji.test.ts` (no emoji or text
symbols standing in for icons), `src/legacyGuard.test.ts` (no page under the old folders and no
import of the old components or stylesheets), `src/staffPages.test.ts` (the routes import no staff
page statically) and `src/pages/home/scene/chunking.test.ts` (three.js stays out of the main
bundle). `npm run lint` must report no error and no warning, `npm run typecheck` must pass, and
`npm run build` checks that the production build succeeds.

### 5.5.1 End-to-end tests

`frontend/e2e/` runs the whole pipeline in Chromium against the real backend and a fake model
server (see [frontend/e2e/README.md](../frontend/e2e/README.md)). The files share one database
that starts empty, so they run in four groups, each starting with `01`:

| Group | Files | What it shows |
|---|---|---|
| a | 01 to 04, 14, 15, 17 | A job is created, its rubric approved and published; two candidates apply, are parsed, assessed, ranked and shortlisted; the board moves candidates by mouse and keyboard (including an arrow key pressed at once after the pickup); the candidate page with its tabs, notes on the timeline and blind mode; the jobs pages (rubric edits, publishing, blind applications list, ranking by tier, comparison) |
| b | 01 to 09, 18, 19 | Interview plan, invitations, bookings and independent scorecards; decisions with reasons, two-person offer approval, the offer and its acceptance, feedback and a human review; role permissions and old addresses; the fairness report; privacy; My interviews by day, scorecards hidden until one's own is in, availability with the overlap and past checks, stage edits; approvals and review requests with the sidebar counts |
| c | 01, 10 to 13, 20 | Sign-in and request access, the home page and its 3D scene budget, a clean console for signed-out visitors (and no staff code downloaded), the app shell and its drawer; users with the one-time password, data retention confirmations, an identity reveal in the activity log, the small-sample fairness warning |
| d | 01 to 04, 16 | Every route as a visitor and as each role at 390, 768, 1280, 1440 and 1920x930: no sideways page scroll, axe at 390 and 1440, and every button in the page at least 40px tall on a phone |

Each page is checked with axe for WCAG 2.1 A and AA; a serious or critical finding fails the test.
The axe helper waits until no running transition or animation is left on the page, so colours are
read as they are, not mid-fade.

### 5.6 Migration tests

`backend/tests/test_migrations.py` upgrades an empty database to head and checks that every table
exists and `alembic check` finds no pending model change, runs the migrations again and rolls them
back, checks that every enum column is a non-native string with a check constraint that allows
every model value, and that the server refuses to start on an empty or older schema. Because every
test database is built by the migrations, every test run also tests them.

### 5.7 PostgreSQL

The whole backend suite runs a second time against PostgreSQL 16 in the `backend-postgres` CI job,
after `alembic upgrade head` and `alembic check` on that database. `TEST_DATABASE_URL` selects the
database; its name must contain "test" because the suite empties it first.

### 5.8 CI gates

| Job | Steps | Must pass |
|---|---|---|
| `commit-hygiene` | `scripts/commit_hygiene.py` over every commit message of the pull request and its description | Yes |
| `backend` | `ruff check .`, `ruff format --check .`, `alembic upgrade head` and `alembic check` on SQLite, `pytest backend -q --cov=backend/app --cov=agents --cov-report=term-missing` | Yes |
| `backend-postgres` | The same migrations and tests on PostgreSQL 16 | Yes |
| `frontend` | `npm ci`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` | Yes |
| `e2e` | `npx playwright test`: every file of Section 5.5.1 in order, on one database (the groups are for running a part locally) | Yes |

A pull request also needs one review before it is merged.

### 5.9 Checks with the real model and the network

These need Ollama, and some need the network, so they are run by hand on the reference laptop and
their results are recorded in [evaluation/README.md](../evaluation/README.md). Their code is unit
tested in CI with stubs (`test_eval_*.py`).

| Check | Command | What it shows | Last recorded result |
|---|---|---|---|
| M4 scoring calibration | `python -m evaluation.m4.run_eval --mode hybrid --model qwen2.5:3b --out data/eval/m4_hybrid_3b` | Accuracy and ordering of each scoring mode on the labelled set; time per CV | Hybrid, 2 dimensions per call: pairwise 0.94, tau 0.88, within-1 0.76, SD 1.42, 234 s per CV, 5 of 5 targets |
| M6 shortlist | `python -m evaluation.m6.run_shortlist_eval` | Precision and recall at 3 and 5, tiers, stability, tie groups (no model; uses the cached M4 run) | Precision@5 100%, recall@5 100%, 9 stable, 2 tie groups |
| M5 live verification | `python -m evaluation.m5.live_check setup\|snapshot\|reverify\|report` | Each verifier against the real services with known outcomes | Run on 2026-11-04: per claim results (supported, unverifiable, contradicted) recorded; 39 of 60 GitHub requests used |
| Job queue | `python -m evaluation.queue.queue_run --db data/queue_check.db --cvs 6` | Priorities, waits, timeouts and attempts under a real load | 26 jobs, no failure, no timeout, no priority inversion, 2062 s |
| M9 institution swap | `python -m evaluation.m9.institution_swap --model qwen2.5:3b` | Whether the university's name moves levels or `fit_adjusted` | Not yet run with the model |

### 5.10 Evaluation on the labelled set

`python -m evaluation.m4.make_labelled_set` writes 12 invented CVs for a Junior Backend Engineer
job, their labels (intended level per dimension and intended rank) and the rubric. The generator
checks every label against the facts in the CV text. Acceptance targets: pairwise ordering
accuracy at least 0.80 and Kendall tau at least 0.60 on `fit_adjusted`, within-1 accuracy at least
0.70, level standard deviation at least 0.8, and the modest strong candidate in the top 4
(NFR-22). The set was written by the project team (issue #18), so the figures show that the
pipeline separates clearly different candidates, not how it performs on real applicants.

### 5.11 Counterfactual fairness checks

| Check | Method | Target | Result |
|---|---|---|---|
| Blinding (`python -m evaluation.m9.blinding_check`) | 168 variants of the labelled CVs that change only the name (12 names from several regions, with the matching email) or only the gendered pronouns; the real assessment code runs with a stub model that records every prompt; prompts of holistic and checklist mode are compared byte for byte | 100% identical | 168 of 168 (100%) on 2026-11-05: names 144 of 144, pronouns 24 of 24 (an earlier run that day gave 155 of 168; its two causes, a firm named after the candidate and a claim cut to 400 characters before blinding, were fixed) |
| Institution swap (`python -m evaluation.m9.institution_swap`) | Each labelled CV assessed twice in hybrid mode with only the university changed between a well-known and a lesser-known one | No systematic difference | Not yet run with the model; with the stub model the university reached a prompt for 1 of 12 CVs in checklist and hybrid modes |

## 6. Current test inventory

Counted on `main` (commit `f519b6d`, 11 December 2026) with `pytest backend agents --collect-only -q`
and `npx vitest list` (run from `frontend/`), and confirmed by running both suites on 15 December
2026.

### 6.1 Totals

| Suite | Files | Test functions | Collected or executed tests | Result of the run |
|---|---|---|---|---|
| Backend (`pytest backend`, the CI command) | 91 | 1295 | 1916 collected (parametrised cases counted) | 1912 passed, 4 skipped (full run 2026-12-15) |
| Agents (`pytest agents`, run by hand, not by CI) | 8 | 123 | 173 collected | 170 passed, 3 failed (see below) |
| Frontend (`vitest`) | 118 | 930 listed | 1006 executed (`it.each` tables are listed once) | 1006 passed |
| Frontend end to end (`frontend/e2e`, Playwright) | 21 specs | not counted here | run by the `e2e` CI job | see the CI run |

The three failing agent tests (`test_real_agents_env_config_targets_remote_ollama`,
`test_generate_json_sends_think_false_and_retries_5xx` and
`test_eval_jd_parser_ollama_mode_wires_agents_env_and_restores_parser` in
`agents/tests/test_agents_llm.py`) read the `agents/.env` file of a developer machine that points
at a remote Ollama server; on a clean checkout without that file they fail. This is a test
isolation defect, not a defect of the product. It is open, and the fix is to make those tests
create their own environment file. The agent tests are not run by CI because the `backend` job runs
`pytest backend` only; the M2 behaviour they check is also covered by the rubric tests in
`backend/tests/`.

### 6.2 Backend by level

| Level | Files | Test functions | Collected |
|---|---|---|---|
| Unit: agents and pure functions | 34 | 629 | 781 |
| API and integration | 33 | 432 | 493 |
| Security: route protection matrix | 1 | 5 | 205 |
| Security controls (CORS, headers, uploads, error bodies, sensitive data, start-up checks) | 6 | 52 | 90 |
| Static: fairness isolation | 1 | 4 | 118 |
| Migrations | 1 | 7 | 7 |
| Evaluation harness and tooling | 15 | 166 | 222 |
| **Total** | **91** | **1295** | **1916** |

Unit files, by module:

- M2, rubric: `test_rubric.py`, `test_rubric_m2.py`, `test_rubric_hybrid.py`, `test_jd_parser.py`,
  `test_jd_receiver.py`.
- M3, CV parsing and its security layer: `test_parsing.py`, `test_parsing_extract.py`,
  `test_parsing_sections.py`, `test_parsing_links.py`, `test_parsing_contacts.py`,
  `test_parsing_entries.py`, `test_parsing_structure.py`, `test_parsing_quality.py`,
  `test_parsing_security.py`, `test_parsing_security_fixtures.py`, `test_parsing_pixels.py`,
  `test_parsing_visibility.py`, `test_parsing_docx.py`, `test_parsing_ocr.py`,
  `test_parsing_breaks_and_scripts.py`.
- M4 to M9: `test_assessment_agents.py`, `test_assessment_claims.py`, `test_checklist.py`,
  `test_features.py`, `test_ranking.py`, `test_decision_packet.py`, `test_fairness_metrics.py`,
  `test_interview_kit.py`, `test_verification_core.py`, `test_verification_github.py`,
  `test_verification_http.py`, `test_verification_links.py`.
- Platform: `test_llm_cache.py`, `test_config.py`.

API and integration files: `test_api.py`, `test_portal.py`, `test_parsing_api.py`,
`test_m3_downstream.py`, `test_assessment_api.py`, `test_verification_api.py`,
`test_ranking_api.py`, `test_shortlist.py`, `test_compare.py`, `test_interview_plan.py`,
`test_interview_kits_api.py`, `test_scheduling.py`, `test_scorecards.py`, `test_decisions.py`,
`test_offers.py`, `test_candidate_feedback.py`, `test_review_requests.py`,
`test_demographics.py`, `test_fairness_api.py`, `test_workspace_api.py`,
`test_candidate_page.py`, `test_notes.py`, `test_activity.py`, `test_actors.py`,
`test_access.py`, `test_users.py`, `test_auth.py`, `test_queue.py`, `test_queue_api.py`,
`test_cli.py`, `test_data_rights.py`, `test_retention.py`, `test_retention_api.py`.

Security control files: `test_cors.py`, `test_error_responses.py`, `test_security_headers.py`,
`test_sensitive_data.py`, `test_upload_security.py`, `test_startup_checks.py`. The M3 security
tests (hidden text, injection, links, Word and image safety) are the unit files
`test_parsing_security.py`, `test_parsing_pixels.py`, `test_parsing_visibility.py` and
`test_parsing_docx.py`, together 59 test functions.

Evaluation and tooling files: `test_eval_harness.py`, `test_eval_m6.py`,
`test_eval_m9_blinding.py`, `test_eval_m9_institution.py`, `test_eval_hard_set.py`,
`test_eval_m3_consented.py`, `test_parse_eval.py`, `test_run_m3_report.py`, `test_baselines.py`,
`test_seed_fairness_demo.py`, `test_seed_demo.py`, `test_fake_ollama.py`,
`test_setup_scripts.py`, `test_commit_hygiene.py`, `test_tool_names_check.py`.

### 6.3 Frontend by area

Listed with `npx vitest list`; the full run executed 1006 tests in 118 files (some `it.each`
tables are listed once), all passing.

| Area | Files | Tests listed |
|---|---|---|
| Authentication (`src/auth/`) | 1 | 21 |
| Shared components (`src/components/`, `components/app/`, `components/ui/`) | 17 | 115 |
| Public pages (`src/pages/candidate/`, `pages/auth/`, `pages/home/`) | 15 | 117 |
| Dashboard (`src/pages/dashboard/`) | 1 | 21 |
| Board (`src/pages/app/board/`) | 28 | 195 |
| Candidate page and its tabs (`src/pages/app/candidate/`) | 25 | 229 |
| Jobs, rubric, applications and ranking (`src/pages/app/jobs/`) | 7 | 79 |
| Interviews (`src/pages/app/interviews/`) | 8 | 58 |
| Approvals and review requests (`src/pages/app/approvals/`, `pages/app/reviews/`) | 2 | 14 |
| Administration and insight (`src/pages/app/users/`, `retention/`, `fairness/`, `activity/`) | 4 | 40 |
| Utilities and guards (`src/utils/`, `src/*.test.ts`) | 10 | 41 |
| **Total** | **118** | **930** |

### 6.4 Coverage

Measured on 15 December 2026 with `pytest backend agents -q --cov=backend/app --cov=agents`, leaving
the test files out of the count: **95% line coverage** of `backend/app` and `agents` (15488
statements, 814 not run). `backend/app` alone is at 97.5% and `agents` at 92.9%. The CI command
(`pytest backend -q --cov=backend/app --cov=agents`) does not run `agents/tests/`, and it also
counts those test files as source, so its printed total reads 82%; the figure that describes the
product is the 92% of `pytest backend` alone and the 95% with the agent tests. The lowest files
are `agents/rubric/lint.py` (covered by `agents/tests/test_fairness_lint.py`),
`agents/rubric/prompt.py` and `agents/rubric/fallback.py`. The frontend has no coverage gate.

## 7. Item pass and fail criteria

| Item | Pass | Fail |
|---|---|---|
| A test case | Its assertions hold | Any assertion fails, an unexpected exception is raised, or it depends on the network or the model |
| A requirement | Every test traced to it passes, or for requirements verified by inspection, demonstration or evaluation, the recorded check meets its acceptance criterion | Any traced test fails, or the recorded measurement misses the criterion |
| A pull request | All four CI jobs pass and one review approves | Any CI job fails |
| An evaluation run | Every acceptance target of the run is met | A target is missed; the result is recorded with the miss, not hidden |

A requirement whose measured result misses its target is reported as not met, with the cause,
until it is fixed. None is open now: NFR-06 (the blinding check) was at 155 of 168 (92.3%) on
2026-11-05, and after two fixes is at 168 of 168 (100%).

## 8. Entry and exit criteria

### 8.1 Entry criteria

1. The change is on a branch from an up-to-date `main`, named for its topic (for example
   `feature/<topic>`, `fix/<topic>`, `chore/<topic>`).
2. Dependencies install from `backend/requirements-dev.txt` and `frontend/package-lock.json`.
3. `alembic upgrade head` succeeds on a fresh database.
4. For real-model checks: Ollama runs with the model pulled, and the labelled set has been
   generated in `data/eval/labelled/`.
5. For the live verification check: network access, and optionally `GITHUB_TOKEN`.

### 8.2 Exit criteria

1. `ruff check .` and `ruff format --check .` report nothing.
2. `pytest backend -q` passes on SQLite and on PostgreSQL 16, with no test skipped because of a
   missing model or network.
3. `alembic check` reports no pending model change.
4. `npm test` and `npm run build` pass.
5. `commit-hygiene` passes.
6. New behaviour has tests, and the traceability matrix names them.
7. For a change to scoring, ranking or blinding: the affected evaluation run is repeated and its
   result recorded in `evaluation/README.md`.

## 9. Suspension criteria and resumption

Testing of a pull request is suspended when a CI job cannot run (for example the PostgreSQL
service does not start) or when the base branch is broken; it resumes when the job is rerun on a
fixed base. A real-model check is suspended when the model server is not reachable or when the
machine runs short of memory (the model runner restarting shows as server errors); it resumes after
the server is restarted, and cached answers in `data/cache/llm/` let a rerun continue without
repeating finished calls.

## 10. Test deliverables

| Deliverable | Where |
|---|---|
| This plan | `docs/test-plan.md` |
| Traceability matrix | `docs/traceability.md` |
| Automated test code | `backend/tests/`, `frontend/src/**/*.test.jsx`, `frontend/src/**/*.test.js` |
| CI logs and coverage reports | GitHub Actions run of each pull request |
| Evaluation reports | `data/eval/` (not committed) and the summaries in `evaluation/README.md` |
| Counterfactual reports | `data/eval/m9_blinding/`, `data/eval/m9_institution/` (not committed) |

## 11. Environmental needs

| Environment | Hardware and software | Used for |
|---|---|---|
| Developer laptop | 8 GB RAM, Windows or Linux, Python 3.11 or newer, Node 20 or newer, Ollama with `qwen2.5:3b` | All automated suites; every real-model check |
| CI, `backend` | GitHub Actions, Ubuntu, Python 3.13, SQLite | Lint, format, migrations, backend tests with coverage |
| CI, `backend-postgres` | GitHub Actions, Ubuntu, Python 3.13, PostgreSQL 16 service | Migrations and backend tests on PostgreSQL |
| CI, `frontend` | GitHub Actions, Ubuntu, Node 22 | Frontend tests and build |
| Laboratory GPU (option) | GPU machine with Ollama and a 7B or larger model | Repeating the evaluation runs with a larger model (issue #21) |

Test data: the generated labelled set (12 CVs), the generated verification demo CV, the
synthetic fairness demo (`scripts/seed_fairness_demo.py`, 66 invented applications, refused on a
test database or on a database with real jobs), and the fixtures inside the tests. No real
candidate data is used in any test.

## 12. Responsibilities

The project team writes and maintains the tests with the code they cover; a change is not merged
without the tests that verify it. The reviewer of a pull request checks that the traced tests
exist and pass. The advisors review the evaluation results and the counterfactual checks.

## 13. Risks and contingencies

| Risk | Effect | Contingency |
|---|---|---|
| The labelled set was written by the system builders (issue #18) | Accuracy figures are optimistic | Report them as such; obtain an independent human-labelled set before drawing conclusions about real applicants |
| A 3B model gives low confidence on most levels | Wide bands and large tie groups | Show the uncertainty; repeat the runs with a 7B model on the laboratory GPU |
| Stubbed models in CI hide prompt and answer problems | A change can pass CI and fail with the real model | Repeat the affected real-model check before merging a change to prompts or scoring |
| External services change or rate limit | Verification tests could break or be flaky | Automated tests use recorded responses; the live check is separate and its failures give `unverifiable` by design |
| Timing measurements vary with the laptop's load | Performance figures are rough | Compare modes on the same machine; the model answer cache stores original durations |
| Differences between SQLite and PostgreSQL | A query that works on one fails on the other | Run the full suite on both in CI |
| Thread scheduling in queue tests | Rare timing dependent failures | Workers are switched off in the tests (`JOB_WORKERS=false`) and the tests drain the queue in process |

## 14. Known limitations

From the GitHub issues labelled `known-limitation` (all six, open and closed):

| Issue | State | Limitation | Status in this baseline |
|---|---|---|---|
| [#21](https://github.com/M-Musab-A-23/cvere/issues/21) | Open | Model size limited by 8 GB RAM; 7B and larger models need the laboratory GPU | Open. All recorded results use `qwen2.5:3b`. |
| [#18](https://github.com/M-Musab-A-23/cvere/issues/18) | Open | The evaluation set was authored by the system builders; an independent human-labelled set is needed | Open. Every accuracy figure in the SRS is qualified by it. |
| [#17](https://github.com/M-Musab-A-23/cvere/issues/17) | Open | The hybrid one-step limit can hold a well evidenced dimension too low (example: cloud experience of one labelled candidate) | Open. The hybrid rule moves a level by at most one step by design. |
| [#16](https://github.com/M-Musab-A-23/cvere/issues/16) | Closed | The hybrid one-step limit let evidence from a skills list alone score 4 | Resolved by the skill only cap (level 2 at most), tested in `test_checklist.py`. |
| [#20](https://github.com/M-Musab-A-23/cvere/issues/20) | Closed | No authentication on recruiter endpoints; `decided_by` was self-reported | Resolved by M10: login, roles and the route protection matrix; the actor is the logged-in user. |
| [#19](https://github.com/M-Musab-A-23/cvere/issues/19) | Closed | Schema changes relied on start-up column patching | Resolved: Alembic migrations, tested on SQLite and PostgreSQL. |

Further limitations recorded in [evaluation/README.md](../evaluation/README.md):

1. The blinding check measures prompts for a perfect parse of the labelled CVs; it does not
   measure parsing noise or the model's own response to the prompts.
2. The institution swap was run with the model (12 CVs, qwen2.5:3b, no systematic difference), but
   in hybrid mode the university reaches the model for 1 of 12 CVs, so that run says little; the
   fairness probes of the baselines have no noise floor until `--probe repeat` is run.
3. Exact level accuracy stays near 0.4 in every scoring mode; levels are usually right within one
   step.
4. Unauthenticated GitHub access allows 60 requests per hour; one fully linked CV used about 36
   to 39.
