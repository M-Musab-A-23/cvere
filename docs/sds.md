# Software Design Specification

**CVere: Beyond Automation: Leveraging Agentic AI to Optimize Talent Acquisition Pipelines**

Final Year Design Project, Bachelor of Software Engineering, SEECS, NUST.

| | |
|---|---|
| Team | Muhammad Musab Abdullah, Abdul Manan, Abdul Rehman |
| Advisor | Dr. Syed Imran Ali |
| Co-advisor | Prof. Maajid Maqbool |
| Document | Software Design Specification (viewpoints of IEEE 1016-2009) |
| Status | Baseline, written from the code on `main` |
| Related documents | [Software Requirements Specification](srs.md), [Test plan](test-plan.md), [Traceability matrix](traceability.md) |

## Contents

1. [Introduction](#1-introduction)
2. [Context viewpoint](#2-context-viewpoint)
3. [Composition viewpoint](#3-composition-viewpoint)
4. [Logical viewpoint](#4-logical-viewpoint)
5. [Information viewpoint](#5-information-viewpoint)
6. [Interaction viewpoint](#6-interaction-viewpoint)
7. [State dynamics viewpoint](#7-state-dynamics-viewpoint)
8. [Algorithm viewpoint](#8-algorithm-viewpoint)
9. [Deployment viewpoint](#9-deployment-viewpoint)
10. [Design decisions and rationale](#10-design-decisions-and-rationale)

---

## 1. Introduction

### 1.1 Purpose

This document describes the design of CVere as implemented: its context, its parts, the data it
keeps, how the parts interact, the states its main objects go through, the algorithms that produce
scores, rankings and statistics, how it is deployed, and why the main design choices were made. It
is the design counterpart of the [SRS](srs.md); requirement identifiers (FR-nn, NFR-nn) refer to
that document.

### 1.2 Scope

The design covers the backend (`backend/app/`), the agent packages (`agents/`), the frontend
(`frontend/src/`), the database migrations (`backend/migrations/`) and the evaluation harness
(`evaluation/`). Formulas and thresholds are quoted from the code; where a module docstring is the
authoritative statement of a rule, this document names it.

### 1.3 Design stakeholders and concerns

| Stakeholder | Concerns addressed in |
|---|---|
| Project team | Composition, logical, information and interaction views; design decisions |
| Advisors and evaluators | Algorithms (how a score is produced and can be checked), design decisions |
| Recruiters and admins | State dynamics (what moves are possible), algorithms (what a tier or flag means) |
| Candidates | Privacy and fairness decisions (Sections 8.11, 10) |
| Operators | Deployment view, job queue states |

### 1.4 Viewpoints used

| IEEE 1016 viewpoint | Section | Main design elements |
|---|---|---|
| Context | 2 | Actors, external systems, system boundary |
| Composition | 3 | Modules M1 to M10, agent packages, backend layers, frontend areas |
| Logical | 4 | Main classes, services and pure functions |
| Information | 5 | Entity relationship model generated from `backend/app/models.py` |
| Interaction | 6 | Sequence diagrams of the three main flows |
| State dynamics | 7 | Application stage machine, job queue states, rubric versions and other lifecycles |
| Algorithm | 8 | Claims, corroboration, verification merge, scoring modes, aggregation, ranking, decision packet, fairness statistics |
| Deployment | 9 | Local laptop and laboratory GPU configurations |
| Rationale | 10 | Design decisions with alternatives and reasons |

---

## 2. Context viewpoint

CVere has four kinds of human user and three kinds of external system. The candidate has no
account and reaches the system through the public careers site and a secret status link. Staff
sign in and are limited by role. The model server runs on the same machine; public sources are
contacted only by the verification step and only in `online` mode.

```mermaid
flowchart TB
    subgraph People
        C([Candidate])
        R([Recruiter])
        I([Interviewer])
        A([Admin])
    end
    subgraph CVere["CVere (system boundary)"]
        FE[React frontend]
        BE[FastAPI backend and workers]
        DB[(Database)]
        FILES[(data/ folder)]
    end
    LLM[Ollama model server, same host]
    GH[api.github.com]
    CR[api.crossref.org]
    AX[export.arxiv.org]
    WEB[Pages linked in the CV]

    C -->|careers site, status link| FE
    R -->|workspace| FE
    I -->|my interviews, kits, scorecards| FE
    A -->|users, approvals, fairness| FE
    FE <-->|REST JSON over HTTP, session cookie, CSRF header| BE
    BE <--> DB
    BE <--> FILES
    BE <-->|JSON prompts, localhost| LLM
    BE -.->|online verification only| GH
    BE -.-> CR
    BE -.-> AX
    BE -.-> WEB
```

What crosses the boundary:

| Interface | Direction | Content |
|---|---|---|
| Careers site and status page | Candidate to system | Application form, CV PDF, booking, offer answer, review request, optional self-identification |
| Workspace | Staff to system | Jobs, rubrics, decisions, plans, slots, scorecards, notes, users |
| Messages | System to staff, then staff to candidate | Invitation and offer messages with status links; the system sends no email |
| Model server | Both | Blinded prompts and JSON answers |
| Public sources | System to source | URLs the candidate gave and fixed API calls; never the candidate's name or email |

---

## 3. Composition viewpoint

### 3.1 Modules

| Module | Purpose | Agent package | Backend services and routers | Frontend |
|---|---|---|---|---|
| M1 Careers portal and job setup | Jobs, careers pages, application form, status link | | `routers/jobs.py`, `routers/public.py`, `routers/applications.py` | `pages/candidate/`, `pages/recruiter/JobForm.jsx`, `JobPage.jsx` |
| M2 Rubric generator | Draft, validate, lint, version and approve rubrics | `agents/rubric/` | `routers/rubrics.py` | `RubricEditor.jsx`, `RubricPanel.jsx` |
| M3 CV parsing | Text and link extraction, model structuring | `agents/parsing/` | `parse_service.py` | |
| M4 Section agents and scoring | Claims, corroboration, blinding, scoring modes, aggregation | `agents/assessment/` | `assessment_service.py` | `components/DimensionTable.jsx`, `pages/recruiter/candidate/` |
| M5 Credential verification | Verifiers, HTTP client, merge | `agents/verification/` | `verification_service.py` | `VerificationTab.jsx` |
| M6 Ranking and shortlisting | Bands, tiers, ties, sensitivity, suggestions, decisions | `agents/ranking/` | `ranking_service.py`, `shortlist_service.py`, `routers/ranking.py`, `routers/compare.py` | `pages/recruiter/ranking/` |
| M7 Interviews | Plan, invitations, kits, slots, bookings, ICS, scorecards | `agents/interview/` | `interview_service.py`, `scheduling_service.py`, `scorecard_service.py`, `routers/interview_plan.py`, `interviewers.py`, `interviews.py`, `scheduling.py`, `scorecards.py`, `public_interviews.py` | `pages/recruiter/interviews/`, `pages/candidate/BookInterview.jsx` |
| M8 Decision and offer | Packet, decisions, approval, offers, feedback, reviews | `agents/decision/` | `decision_service.py`, `offer_service.py`, `feedback_service.py`, `review_service.py` and their routers | `pages/recruiter/decision/`, `pages/candidate/DecisionCards.jsx` |
| M9 Fairness monitoring | Self-identification, statistics, report | | `fairness/self_id.py`, `fairness/metrics.py`, `fairness/report.py`, `routers/demographics.py`, `routers/fairness.py` | `pages/admin/Fairness.jsx`, `pages/candidate/SelfIdCard.jsx` |
| M10 Workspace, login and roles | Authentication, users, access, dashboard, board, candidate page, notes, activity | | `auth.py`, `access.py`, `audit.py`, `timeline.py`, `cli.py`, `routers/auth.py`, `users.py`, `dashboard.py`, `board.py`, `candidate.py`, `notes.py`, `activity.py` | `auth/`, `pages/recruiter/Dashboard.jsx`, `board/`, `candidate/`, `Activity.jsx`, `pages/admin/Users.jsx` |
| Platform | Job queue and workers, model client, configuration, migrations | | `queue_service.py`, `worker.py`, `handlers.py`, `llm.py`, `config.py`, `db.py`, `migrate.py`, `routers/queue.py` | `components/QueueIndicator.jsx` |

### 3.2 Layers

```mermaid
flowchart TB
    subgraph Frontend["frontend/src"]
        PAGES[pages: candidate, recruiter, admin]
        COMP[components, auth, utils]
        APIJS[api.js: fetch client, CSRF header]
    end
    subgraph Backend["backend/app"]
        ROUTERS[routers: HTTP, validation, require_role]
        SERVICES[services: *_service.py, fairness/, access, audit]
        QUEUE[queue_service, worker, handlers]
        MODELS[models.py: SQLAlchemy tables]
        LLMC[llm.py: model client]
    end
    subgraph Agents["agents"]
        RUB[rubric]
        PAR[parsing]
        ASS[assessment]
        VER[verification]
        RAN[ranking]
        INT[interview]
        DEC[decision]
    end
    PAGES --> COMP --> APIJS --> ROUTERS
    ROUTERS --> SERVICES
    ROUTERS --> QUEUE
    QUEUE --> SERVICES
    SERVICES --> MODELS
    SERVICES --> Agents
    RUB --> LLMC
    PAR --> LLMC
    ASS --> LLMC
    INT --> LLMC
```

Rules of composition:

1. **Agents never call each other** and never touch the database. A service gathers the inputs,
   calls an agent function, and stores the result. The only cross-package imports are shared data
   types and pure helpers (for example `agents/decision/packet.py` reuses `fit_adjusted` from
   `agents/assessment/aggregate.py`, and the merge table in `agents/verification/merge.py` returns
   the `Corroboration` type of `agents/assessment/corroborate.py`).
2. **Routers do not run slow work.** They validate, check the role, add a queue job and return 202.
3. **One model client.** Every model call goes through `backend/app/llm.py` (`generate_json`).
4. **Ranking, decision packet and fairness statistics are pure functions** with no database and no
   model, so they are tested exhaustively on constructed inputs.
5. **Demographic data is reachable only from `backend/app/fairness/` and the demographics router.**
   A static test enforces this (Section 10.6).

### 3.3 Agent packages

| Package | Entry points | Model use |
|---|---|---|
| `agents/rubric/` | `generate_rubric` (`generate.py`), `fallback_rubric`, `lint_rubric`, `lint_posting`, `RubricDraft` schema | Yes, temperature 0.2, 3 attempts |
| `agents/parsing/` | `parse_cv`, `extract_text_and_links`, `find_links`, `classify`, `merge_links`, `structure_profile_with_error`, `Profile` schema | Yes, with regular expression fallback |
| `agents/assessment/` | `assess_profile` (`assess.py`), `extract_claims`, `corroborate`, `blind_claims`, `run_section`, `run_section_checklist`, `compute_features`, `aggregate` | Yes, temperature 0.1, 2 attempts per call |
| `agents/verification/` | `run_verifiers` (`runner.py`), the verifier classes, `HttpClient` (`http.py`), `merge` (`merge.py`) | No |
| `agents/ranking/` | `rank_candidates` (`rank.py`) | No |
| `agents/interview/` | `generate_kit`, `fallback_kit`, `validate` (`kit.py`) | Yes, with template fallback |
| `agents/decision/` | `build_packet` (`packet.py`), `generate` and `lint_feedback` (`feedback.py`) | No |

### 3.4 Frontend composition

The frontend is a React single page application built with Vite. `App.jsx` defines the routes of
[SRS Section 3.1](srs.md#31-user-interfaces); `auth/` holds the session context, the login and
password pages and the route guards by role; `api.js` is the only place that calls the backend and
adds the `X-CSRF-Token` header to requests that change state; `components/` holds shared parts
(the dimension table, verdict and status badges, the queue indicator, the workspace layout);
`pages/` holds one folder per area. Styles are plain CSS with custom properties in `styles/`.

---

## 4. Logical viewpoint

### 4.1 Backend services

| Service | Main operations | Responsibility |
|---|---|---|
| `auth.py` | `hash_password`, `verify_password`, `create_session`, `load_session`, `check_csrf`, `require_role`, `csrf_token_for` | Passwords (argon2), sessions (token hashes), CSRF, role dependency used by every route |
| `access.py` | `can_see_job`, `in_interview_stage`, `visible_job`, `visible_application` | What an interviewer may see |
| `audit.py` | `Actor`, `as_actor`, `record` | One function writes every audit entry with the actor |
| `parse_service.py` | `finish_parse`, `fail_parse` | Store the parsed profile and its status |
| `verification_service.py` | `begin_verification`, `run_verification`, `fail_verification`, `request_log` | Run the verifiers, store results and the request log |
| `assessment_service.py` | `begin_assessment`, `run_assessment`, `stored_verifications`, `fail_assessment` | Run `assess_profile`, store evidence and scores, move to `screened` |
| `ranking_service.py` | `build_inputs`, `refresh_ranking`, `latest_snapshot`, `reference` | Turn assessments into `CandidateInput`, store snapshots, blinded labels |
| `shortlist_service.py` | `check_decision`, `apply_decision`, `decide_many` | Shortlist, reject, undo, bulk; reasons; snapshot link |
| `interview_service.py` | `invite`, `build_kit_input`, `start_kit`, `run_kit`, `edit_kit`, `kit_is_stale`, `invitation_message` | Invitations, kit versions, staleness |
| `scheduling_service.py` | `create_slots`, `open_slots`, `book`, `reschedule`, `cancel`, `sync_stage`, `ics` | Slots, atomic bookings, change windows, calendar files, stage sync |
| `scorecard_service.py` | `save_draft`, `submit`, `unlock`, `may_read_others`, `lint_scorecard`, `aggregate`, `cv_levels` | Scorecards, independence, bias guard, results |
| `decision_service.py` | `gather_packet`, `move`, decision creation, approval and return | The packet, decisions, the `MOVES` table |
| `offer_service.py` | `preview`, `send`, `accept`, `decline`, `withdraw`, `expire_if_due`, `expire_due`, `make_pdf` | Offer letters and their lifecycle |
| `feedback_service.py` | `prepare`, `edit`, `approve`, `candidate_feedback` | Candidate feedback after a rejection |
| `review_service.py` | `can_request`, `request_review`, `resolve`, `reopen` | Human review requests |
| `fairness/self_id.py` | `save`, `remove`, `is_editable`, `candidate_view` | Candidate's own answers |
| `fairness/report.py` | `job_report`, `summary`, `flagged_jobs` | Collect records per step and call the metrics |
| `queue_service.py` | `enqueue`, `claim_next`, `mark_done`, `fail_or_retry`, `positions`, `stats`, `schedule_daily` | The queue table |
| `worker.py` | `JobRunner`, `JobContext`, `Handler`, `Followup`, `check_deadline`, `recover_jobs`, `JobTimeout`, `JobCancelled` | Worker threads, timeouts, chaining |
| `handlers.py` | `build_runners`, `recover`, one handler per job kind | What each job kind does |
| `llm.py` | `generate_json`, `is_available`, cache helpers | The model client |
| `timeline.py` | `describe` | Audit entries as sentences |

### 4.2 Main classes

```mermaid
classDiagram
    class JobRunner {
        +name
        +kinds
        +handlers
        +timeouts
        +start()
        +stop()
        +run_one()
        +drain()
        +run_periodic()
    }
    class Handler {
        +run(ctx)
        +fail(ctx, error)
        +reset(ctx)
    }
    class JobContext {
        +job_id
        +kind
        +target_id
        +attempt
        +max_attempts
        +payload
    }
    class Followup {
        +kind
        +target_id
        +payload
    }
    JobRunner "1" o-- "*" Handler : by kind
    JobRunner ..> JobContext : creates
    Handler ..> Followup : returns

    class Claim {
        +id
        +kind
        +section
        +text
        +source
        +refs
        +meta
    }
    class Corroboration {
        +verdict
        +confidence
        +reason
        +verified_by
        +verifications
        +externally_supported
    }
    class VerificationResult {
        +verifier
        +verdict
        +confidence
        +reason
        +evidence
        +notes
        +flags
        +needs_network
    }
    class Verifier {
        <<interface>>
        +name
        +needs_network
        +applies_to(claim)
        +verify(claim, ctx)
    }
    class Evidence {
        +verdict
        +confidence
        +external
        +section
        +flags
    }
    class DimensionOutcome {
        +dimension_key
        +weight
        +must_have
        +level
        +confidence
        +cited_claims
        +source
        +notes
    }
    class Aggregate {
        +outcomes
        +flags
        +overall_fit
        +coverage
        +fit_adjusted
    }
    Verifier ..> VerificationResult : produces
    Claim ..> Corroboration : corroborate()
    Corroboration ..> Corroboration : merge(results)
    Aggregate "1" *-- "*" DimensionOutcome

    class CandidateInput {
        +application_id
        +fit_adjusted
        +coverage
        +dimensions
        +flags
    }
    class DimInput {
        +key
        +weight
        +level
        +confidence
        +must_have
    }
    CandidateInput "1" *-- "*" DimInput

    class KitInput {
        +stage
        +job_title
        +duration_minutes
        +dimensions
    }
    class KitResult {
        +dimensions
        +source
        +notes
        +dropped
    }
    KitInput ..> KitResult : generate_kit()
```

`Verifier` is the protocol every check in `agents/verification/` implements (`base.py`), with a `VerifyContext`
that carries the claims, the date, the candidate's name for local matching only, the GitHub user
name and the fetch function. The implementations are `GitHubProfileVerifier`, `GitHubRepoVerifier`,
`SkillFromCodeVerifier`, `LinkLivenessVerifier`, `CertificateVerifier`, `PublicationVerifier`,
`DateConsistencyVerifier` and `LinkedInVerifier`; all outside requests go through `HttpClient`
(`http.py`) with its `RateLimiter` and `ResponseCache`.

### 4.3 Pure functions

These functions take plain data and return plain data; they read no database, call no model and
make no request. They hold the rules that decide scores, rankings and statistics.

| Function | File | Input to output |
|---|---|---|
| `extract_claims(profile, links)` | `agents/assessment/claims.py` | Profile dictionary to a list of `Claim` with stable ids |
| `corroborate(claims, today)` | `agents/assessment/corroborate.py` | Claims to a CV-only `Corroboration` per claim id (table `RULES`) |
| `merge(internal, results)` | `agents/verification/merge.py` | Internal verdict and verifier results to the merged verdict |
| `blind_text`, `blind_claims` | `agents/assessment/blind.py` | Text or claims and an `Identity` to blinded text |
| `checklist_level(checks, relevant_ids)` | `agents/assessment/checklist.py` | Yes/no answers to a level and its citations |
| `feature_level(features)`, `hybrid_level(checklist, feature)` | `agents/assessment/features.py` | Evidence counts to a level; two levels to the hybrid level |
| `aggregate(dimensions, sections, evidence, features, mode)` | `agents/assessment/aggregate.py` | Section results to one outcome per dimension, flags, fit, coverage, `fit_adjusted` |
| `rank_candidates(candidates, shortlist_target)` | `agents/ranking/rank.py` | Candidate inputs to the ranked, explained list with suggestions |
| `build_packet(...)`, `combine(...)`, `open_issues(...)`, `brief(...)` | `agents/decision/packet.py` | CV levels and scorecards to the decision packet |
| `generate(...)`, `lint_feedback(...)` | `agents/decision/feedback.py` | Packet and anchors to candidate feedback |
| `selection_rate`, `impact_ratio`, `fisher_exact`, `compare`, `conditional_bands` | `backend/app/fairness/metrics.py` | Records to the fairness tables |
| `lint_rubric`, `lint_posting`, `find_terms` | `agents/rubric/lint.py` | Text to protected and pedigree term warnings |
