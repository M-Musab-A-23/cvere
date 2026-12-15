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
11. [Planned extension: dynamic agent orchestration](#11-planned-extension-dynamic-agent-orchestration)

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
| `agents/rubric/` | `generate_rubric` (`generate.py`), `receive_job_description` (`receiver.py`), `parse_job_description` (`parser.py`), `quality.py`, `critic.py`, `sparsity.py`, `fallback_rubric`, `lint_rubric`, `lint_posting`, `RubricDraft` schema | Scoped `agents/llm.py`, temperature 0.2, configurable `single` or `per_dimension` synthesis + optional budgeted critic loop (defaults off) |
| `agents/parsing/` | `parse_cv`, `extract_document`, `extract_text_and_links`, `find_links`, `classify`, `merge_links`, `parse_rules`, `structure_profile_detailed`, `structure_profile_with_error`, `profile_quality`, `Profile` schema | Yes, chunked and grounded, with a rule-based fallback |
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
| `extract_document(pdf_path)` | `agents/parsing/extract.py` | PDF or Word file to `Document` (reading-order text, page and offset lines, annotations); OCR for a scanned PDF when an engine is installed |
| `extract_docx(path)` | `agents/parsing/docx_extract.py` | Word file to the same `Document`, with hidden runs marked for the security layer |
| `check_docx(content)`, `is_docx(content)` | `backend/app/docx_safety.py` | Refuse macros, embedded objects, remote templates, DTDs and zip bombs at upload |
| `normalise_profile(profile)`, `canonical_skill`, `normalise_date` | `agents/parsing/normalise.py` | ISO dates, canonical skills and institutions beside the written values |
| `identities(links)` | `agents/parsing/links.py` | The candidate's account on each platform their links name |
| `attach_spans(profile, clean_text)` | `agents/parsing/structure.py` | Each entry's `[start, end)` in `clean_text`, for citation |
| `find_email`, `find_phone`, `find_name`, `find_location` | `agents/parsing/contacts.py` | Text to a contact value, with identifiers refused |
| `find_links`, `classify`, `dedupe_key`, `merge_links` | `agents/parsing/links.py` | Text and annotation URIs to normalised, classified, deduplicated `Link` records; form and CV links to one list |
| `parse_rules(text, document)` | `agents/parsing/sections.py` | Text to a `Profile` from headings and section blocks, with entry source text and page |
| `structure_profile_detailed(text, uris, document)` | `agents/parsing/structure.py` | Text to a `ParseResult`: profile, model/fallback state, chunks, dropped fields and warnings |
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

---

## 5. Information viewpoint

### 5.1 Entity relationship model

The model below is generated from `backend/app/models.py` (SQLAlchemy metadata) and lists all
29 tables. Every table shows its primary key (PK), foreign keys (FK), single column unique keys
(UK) and the columns that carry its state or its main values; the remaining columns are listed
in the model file. For readability the model is drawn in three diagrams; a table that belongs to
one diagram but is referenced in another appears there by name only.

**Diagram A: users, jobs, rubrics, applications, screening and shortlisting**

```mermaid
erDiagram
    users {
        int id PK
        string email UK
        enum role
    }
    sessions {
        int id PK
        string token_hash UK
        int user_id FK
    }
    jobs {
        int id PK
        string title
        enum status
    }
    rubrics {
        int id PK
        int job_id FK
        int version
        enum status
        enum source
    }
    candidates {
        int id PK
        string name
    }
    applications {
        int id PK
        int job_id FK
        int candidate_id FK
        string status_token_hash UK
        enum stage
    }
    profiles {
        int id PK
        int application_id FK, UK
    }
    assessments {
        int id PK
        int application_id FK, UK
        enum status
        int rubric_id FK
        string mode
        float overall_fit
        float coverage
        float fit_adjusted
    }
    verifications {
        int id PK
        int application_id FK, UK
        enum status
        string mode
    }
    evidence_records {
        int id PK
        int application_id FK
        enum verdict
        float confidence
        string claim_id
        string source
    }
    dimension_scores {
        int id PK
        int application_id FK
        int rubric_id FK
        string dimension
        string name
        float weight
        bool must_have
        int level
        float confidence
        string source
    }
    ranking_snapshots {
        int id PK
        int job_id FK
        string mode
    }
    shortlist_decisions {
        int id PK
        int application_id FK
        int job_id FK
        string decision
        int snapshot_id FK
    }

    users ||--o{ sessions : "user_id"

    jobs ||--o{ rubrics : "job_id"

    jobs ||--o{ applications : "job_id"
    candidates ||--o{ applications : "candidate_id"
    applications ||--o| profiles : "application_id"
    applications ||--o| assessments : "application_id"
    rubrics ||--o{ assessments : "rubric_id"
    applications ||--o| verifications : "application_id"
    applications ||--o{ evidence_records : "application_id"
    applications ||--o{ dimension_scores : "application_id"
    rubrics ||--o{ dimension_scores : "rubric_id"
    jobs ||--o{ ranking_snapshots : "job_id"
    applications ||--o{ shortlist_decisions : "application_id"
    jobs ||--o{ shortlist_decisions : "job_id"
    ranking_snapshots ||--o{ shortlist_decisions : "snapshot_id"
```

**Diagram B: interviews and decisions**

```mermaid
erDiagram
    job_interviewers {
        int id PK
        int job_id FK
        int user_id FK
    }
    interview_stages {
        int id PK
        int job_id FK
        string name
    }
    interview_stage_interviewers {
        int id PK
        int stage_id FK
        int user_id FK
    }
    interview_invitations {
        int id PK
        int application_id FK
        int stage_id FK
        string token_hash UK
    }
    interview_kits {
        int id PK
        int application_id FK
        int stage_id FK
        int version
        enum status
        string source
    }
    interview_slots {
        int id PK
        int stage_id FK
        int interviewer_id FK
        datetime starts_at
        datetime ends_at
    }
    interview_bookings {
        int id PK
        int application_id FK
        int stage_id FK
        int invitation_id FK
        int slot_id FK
        int active_slot_id FK, UK
        string active_key UK
        enum status
        datetime starts_at
        datetime ends_at
    }
    scorecards {
        int id PK
        int booking_id FK
        int application_id FK
        int stage_id FK
        int interviewer_id FK
        enum status
        string recommendation
        int kit_id FK
    }
    decisions {
        int id PK
        int application_id FK
        enum outcome
        int proposed_by_id FK
        enum status
        bool against_panel
        int approved_by_id FK
    }
    offers {
        int id PK
        int application_id FK
        int decision_id FK, UK
        datetime response_deadline
        enum status
        string token_hash UK
    }
    candidate_feedback {
        int id PK
        int application_id FK, UK
        int decision_id FK
        enum status
    }
    review_requests {
        int id PK
        int application_id FK, UK
        enum status
        int resolved_by_id FK
        enum outcome
    }
    jobs ||--o{ job_interviewers : "job_id"
    users ||--o{ job_interviewers : "user_id"
    jobs ||--o{ interview_stages : "job_id"
    interview_stages ||--o{ interview_stage_interviewers : "stage_id"
    users ||--o{ interview_stage_interviewers : "user_id"
    applications ||--o{ interview_invitations : "application_id"
    interview_stages ||--o{ interview_invitations : "stage_id"
    applications ||--o{ interview_kits : "application_id"
    interview_stages ||--o{ interview_kits : "stage_id"
    interview_stages ||--o{ interview_slots : "stage_id"
    users ||--o{ interview_slots : "interviewer_id"
    applications ||--o{ interview_bookings : "application_id"
    interview_stages ||--o{ interview_bookings : "stage_id"
    interview_invitations ||--o{ interview_bookings : "invitation_id"
    interview_slots ||--o{ interview_bookings : "slot_id"
    interview_slots ||--o| interview_bookings : "active_slot_id"
    interview_bookings ||--o{ scorecards : "booking_id"
    applications ||--o{ scorecards : "application_id"
    interview_stages ||--o{ scorecards : "stage_id"
    users ||--o{ scorecards : "interviewer_id"
    interview_kits ||--o{ scorecards : "kit_id"
    applications ||--o{ decisions : "application_id"
    users ||--o{ decisions : "proposed_by_id"
    users ||--o{ decisions : "approved_by_id"
    applications ||--o{ offers : "application_id"
    decisions ||--o| offers : "decision_id"
    applications ||--o| candidate_feedback : "application_id"
    decisions ||--o{ candidate_feedback : "decision_id"
    applications ||--o| review_requests : "application_id"
    users ||--o{ review_requests : "resolved_by_id"
```

**Diagram C: fairness, notes, audit and queue**

```mermaid
erDiagram
    demographic_responses {
        int id PK
        int application_id FK, UK
    }
    notes {
        int id PK
        int application_id FK
        int author_id FK
    }
    audit_log {
        int id PK
        int actor_user_id FK
        string action
        string entity_type
        int entity_id
    }
    queue_jobs {
        int id PK
        enum kind
        int target_id
        enum status
        int priority
        int attempts
    }
    applications ||--o| demographic_responses : "application_id"
    applications ||--o{ notes : "application_id"
    users ||--o{ notes : "author_id"
    users ||--o{ audit_log : "actor_user_id"

```

Composite unique constraints, which the diagrams cannot show:

| Table | Unique columns | Meaning |
|---|---|---|
| `rubrics` | `job_id`, `version` | One row per version of a job's rubric |
| `job_interviewers` | `job_id`, `user_id` | An interviewer is assigned to a job once |
| `interview_stage_interviewers` | `stage_id`, `user_id` | An interviewer sits on a stage once |
| `interview_invitations` | `application_id`, `stage_id` | One invitation per candidate and stage |
| `interview_kits` | `application_id`, `stage_id`, `version` | Kit versions per candidate and stage |
| `scorecards` | `booking_id`, `interviewer_id` | One scorecard per interviewer and interview |

Columns that reference another table without a foreign key: `interview_kits.assessment_id`
(the assessment the kit was written from, kept even if the assessment row is reused) and
`interview_bookings.replaced_by_id` (the booking that replaced a rescheduled one).

### 5.2 Tables by stage

| Stage | Table | Role and key rules |
|---|---|---|
| Users | `users` | Staff accounts; email stored in lower case and unique; `role` is `admin`, `recruiter` or `interviewer`; `password_hash` is argon2 |
| | `sessions` | One login; only `token_hash` (SHA-256) is stored; `expires_at` moves with each request |
| 1 Job posting | `jobs` | `status` `draft`, `open`, `closed`; `shortlist_target` (null reads as 5) |
| | `rubrics` | Versions per job; `status` `generating`, `draft`, `approved`, `failed`; `source` `llm`, `fallback`, `manual`; `dimensions` as JSON; approved rows never change |
| 2 Application | `candidates` | Name and email of a person |
| | `applications` | One per candidate and job; `stage` (Section 7.1); consent fields; `status_token_hash` |
| | `profiles` | The parsed profile (`data`, including `parse_status`) and its `links` |
| 3 Screening | `verifications` | One per application; `status`, `mode`, `counts`, `results` by claim id |
| | `evidence_records` | One per claim: `claim_id`, `section`, `verdict`, `confidence`, `verified_by` (list), `verifications` (each verifier result) |
| | `assessments` | One per application; `status`, `mode`, `rubric_version`, `overall_fit`, `coverage`, `fit_adjusted`, `flags` |
| | `dimension_scores` | One per dimension: `level` (1 to 5 or null), `confidence`, `citations` (claim ids), `rationales`, `source` |
| 4 Shortlisting | `ranking_snapshots` | Ranked `items` and `suggested_ids` of a job at one moment, with the `config` used; the latest is current |
| | `shortlist_decisions` | `shortlist`, `reject`, `undo`, `undo_reject` with the reason, the snapshot and whether the candidate was suggested |
| 5 Scheduling | `job_interviewers`, `interview_stages`, `interview_stage_interviewers` | The interview plan |
| | `interview_invitations` | A candidate invited to a stage; `token_hash` of the latest message link; `candidate_reschedules` |
| | `interview_slots` | Interviewer availability in naive UTC |
| | `interview_bookings` | Never deleted; `active_slot_id` and `active_key` are unique and null once the booking ends, so the database allows one live booking per slot and per candidate and stage |
| 6 Interview | `interview_kits` | Versions per candidate and stage; questions as JSON; `dropped` questions; sources of the assessment and verification used |
| | `scorecards` | `ratings` per dimension, `recommendation`, `summary`, `kit_version`, `lint_warnings`, lock and unlock fields |
| 7 Decision | `decisions` | `outcome` `offer`, `reject`, `hold`; `status` `proposed`, `approved`, `returned`, `final`; `packet` snapshot; `against_panel`; proposer and approver ids |
| | `offers` | One per approved offer decision; terms, `letter_text`, `letter_path`, `status` `sent`, `accepted`, `declined`, `withdrawn`, `expired` |
| | `candidate_feedback` | Two strengths and two development areas; `status` `draft` or `approved` |
| | `review_requests` | One per application; `status` `open` or `resolved`; `outcome` `upheld` or `changed` |
| Fairness | `demographic_responses` | One per application; four answers defaulting to `prefer_not`; read only by `backend/app/fairness/` |
| Workspace | `notes` | Team notes; `visibility` is always `team` |
| | `audit_log` | Every action: `actor`, `actor_user_id`, `actor_email`, `action`, `entity_type`, `entity_id`, `detail` |
| Platform | `queue_jobs` | `kind`, `target_id`, `status`, `priority`, `attempts`, `max_attempts`, `last_error`, `payload`; index on status, priority and id |

### 5.3 Storage rules

1. Every enumerated column is a string column with a check constraint (`enum_column` in
   `models.py`, `native_enum=False`), so adding a value changes a constraint in a migration and
   never needs `ALTER TYPE`.
2. Lists of strings that older rows stored as a plain string (`evidence_records.verified_by`) use
   the `StringList` type, which reads a plain string as a one item list.
3. Times are naive UTC. Interview times are converted from and to the viewer's zone at the edges.
4. Files live outside the database: CVs in `data/uploads/`, offer letters in `data/offers/`,
   HTTP and model answer caches in `data/cache/`.
5. The schema is created and changed only by the migrations in `backend/migrations/versions/`;
   `backend/app/migrate.py` (`check_schema_current`) stops the server when the database is not at
   the newest revision.

---

## 6. Interaction viewpoint

### 6.1 Apply, parse, verify, assess and rank

A candidate's application is acknowledged at once; the four steps of screening run as a chain of
queue jobs. Each job adds the next one in the same transaction that marks it done, so a restart
between two steps loses nothing. Parse and assess use the model lane; verify and rank use the
other lane.

```mermaid
sequenceDiagram
    autonumber
    actor C as Candidate
    participant FE as Frontend
    participant API as applications router
    participant Q as queue_jobs
    participant MW as Model worker
    participant OW as Other worker
    participant LLM as Ollama
    participant PUB as Public sources
    participant DB as Database

    C->>FE: Fill in the form, attach the CV (PDF, Word or image), give consent
    FE->>API: POST /api/jobs/{id}/applications (multipart)
    API->>API: Check job open, consent, email, file type from bytes, 5 MB, safety check, duplicate
    API->>DB: Store candidate, application (consent v4, token hash), CV file
    API->>Q: enqueue parse (priority 20)
    API-->>FE: 202 with reference, status token (once), queue position
    MW->>Q: claim_next (model lane)
    MW->>MW: extract_document (pdfplumber or Word reader, OCR if needed, columns, hyphenation, hidden text and injection quarantine)
    MW->>MW: parse_rules: contacts, sections and links (no model)
    MW->>LLM: structure_profile_detailed (clean_text chunks, validated JSON, retry, grounding)
    MW->>DB: finish_parse: profile, links, parse_quality, parse_status
    MW->>Q: mark_done and enqueue verify (same transaction)
    OW->>Q: claim_next (other lane)
    OW->>OW: extract_claims, run_verifiers in VERIFICATION_MODE
    OW->>PUB: HttpClient requests (online mode only)
    OW->>DB: verifications row, request log in audit_log
    OW->>Q: mark_done and enqueue assess if an approved rubric exists
    MW->>Q: claim_next
    MW->>MW: assess_profile: claims, corroborate, merge, blind
    loop each section, each batch of dimensions
        MW->>LLM: blinded prompt (holistic or checklist questions)
        LLM-->>MW: JSON answer, validated, unknown ids dropped
    end
    MW->>MW: features, hybrid adjustment, skill only cap, aggregate
    MW->>DB: evidence_records, dimension_scores, assessment, stage screened
    MW->>Q: mark_done and enqueue rank for the job (priority 30)
    OW->>Q: claim_next
    OW->>OW: build_inputs, rank_candidates (pure)
    OW->>DB: ranking_snapshots row (history kept)
```

When the model is unreachable the parse is stored as `partial` and the section agents use the
keyword fallback; a verification that fails for good still enqueues the assessment
(`_verify_failed` in `handlers.py`).

### 6.2 Interview booking and scorecards

```mermaid
sequenceDiagram
    autonumber
    actor R as Recruiter
    actor I as Interviewer
    actor C as Candidate
    participant API as Backend
    participant Q as queue_jobs
    participant MW as Model worker
    participant LLM as Ollama
    participant DB as Database

    R->>API: POST /api/applications/{id}/interview-invitations (stage)
    API->>API: Candidate must be shortlisted, stage of the same job
    API->>DB: interview_invitations row, token hash, interview_kits version 1 (generating)
    API->>Q: enqueue interview_kit (priority 25)
    API-->>R: Invitation message with the status link (copied and sent by the recruiter)
    MW->>Q: claim_next
    MW->>MW: build_kit_input (blinded: anchors, gaps, claims to check)
    MW->>LLM: generate_kit prompt
    LLM-->>MW: questions as JSON
    MW->>MW: validate, lint_question, cap at 3, top up, template fallback
    MW->>DB: kit ready
    I->>API: POST /api/interview-slots (start, end, zone, split)
    API->>DB: interview_slots in UTC
    C->>API: GET /api/public/applications/status/{token}/slots
    API-->>C: Open slots 12 hours to 14 days ahead
    C->>API: POST .../status/{token}/bookings (slot)
    API->>DB: insert booking with active_slot_id and active_key (unique)
    alt slot still free
        DB-->>API: committed
        API->>DB: sync_stage: shortlisted to interview_scheduled, audit
        API-->>C: 201 booking with ICS link
    else another candidate committed first
        DB-->>API: unique constraint violation
        API-->>C: 409 That slot was just taken
    end
    I->>API: PUT /api/interview-bookings/{id}/scorecard (autosaved draft)
    I->>API: POST .../scorecard/submit
    API->>API: missing_for_submit, lint_scorecard against fairness word lists
    API->>DB: submitted and locked, kit version, lint warnings, audit
    I->>API: GET .../scorecards (others) allowed only after own submission
    API->>DB: sync_stage: interviewed once every panel member of every invited stage submitted
```

### 6.3 Decision and four-eyes offer approval

```mermaid
sequenceDiagram
    autonumber
    actor R as Recruiter (proposer)
    actor A as Admin (another person)
    actor C as Candidate
    participant API as Backend
    participant P as agents/decision/packet.py
    participant DB as Database

    R->>API: GET /api/applications/{id}/decision-packet
    API->>DB: CV levels, submitted scorecards, kit questions, flagged claims
    API->>P: build_packet (pure)
    P-->>API: rows with combined levels, combined_fit, open issues, counts, brief
    API-->>R: Packet
    R->>API: POST /api/applications/{id}/decisions (offer, reason)
    API->>API: Reason of 20 characters or more, panel majority check
    alt against the panel
        API->>API: Needs confirmation and a reason that mentions the panel
    end
    API->>DB: decisions row (proposed, packet snapshot), move interviewed to decision_pending, audit
    A->>API: GET /api/decisions/pending
    A->>API: POST /api/decisions/{id}/approve
    alt approver is the proposer, or not an admin
        API-->>A: 403
    else another admin
        API->>DB: status approved, move decision_pending to offered, audit
    end
    R->>API: POST /api/applications/{id}/offer/preview
    API-->>R: PDF preview (nothing stored)
    R->>API: POST /api/applications/{id}/offer
    API->>DB: offers row, letter PDF in data/offers, token hash
    API-->>R: Offer message with the status link
    C->>API: POST /api/public/applications/status/{token}/offer/accept
    API->>DB: offer accepted, move offered to hired, audit
```

A rejection or a hold is recorded with status `final` and moves the stage at once. An admin who
returns an offer writes a note of at least 10 characters and the candidate goes back to
`interviewed`.

---

## 7. State dynamics viewpoint

### 7.1 Application stage

The stage is `applications.stage`. Moves at shortlisting are fixed in `shortlist_service.py`
(`TRANSITIONS`), moves of the interview stages are computed by `scheduling_service.sync_stage`,
and moves after the interviews are the `MOVES` table of `decision_service.py`; any other move
returns 409. The value `decided` is kept only so that rows written before M8 stay valid.

```mermaid
stateDiagram-v2
    [*] --> applied: application received
    applied --> screened: assessment done
    screened --> shortlisted: shortlist
    screened --> rejected: reject at shortlisting
    shortlisted --> screened: undo
    rejected --> screened: undo rejection, or review changed (no decision yet)
    shortlisted --> interview_scheduled: first booking
    interview_scheduled --> shortlisted: every booking cancelled
    interview_scheduled --> interviewed: every scorecard of every invited stage submitted
    interviewed --> interview_scheduled: new invitation or booking still open
    interviewed --> decision_pending: offer proposed
    decision_pending --> offered: offer approved by another admin
    decision_pending --> interviewed: offer returned
    interviewed --> rejected: rejected after interviews
    interviewed --> on_hold: put on hold
    on_hold --> interviewed: hold released
    offered --> hired: offer accepted
    offered --> offer_declined: offer declined
    offered --> interviewed: offer withdrawn or expired
    rejected --> interviewed: review changed the decision
    hired --> [*]
    offer_declined --> [*]
```

No transition into `rejected` is made by the system on its own: only the staff endpoints for
shortlisting decisions and for decisions after the interviews lead there.

### 7.2 Job queue

```mermaid
stateDiagram-v2
    [*] --> queued: enqueue (or existing active job returned)
    queued --> running: claim_next by the lane worker, highest priority then oldest
    running --> done: handler returned, follow up enqueued in the same transaction
    running --> queued: failure or timeout with an attempt left (reset hook)
    running --> failed: second failure
    running --> cancelled: JobCancelled (target gone)
    running --> queued: restart with an attempt left
    running --> failed: restart with no attempt left (Interrupted by server restart)
    failed --> queued: admin retry
    done --> [*]
    cancelled --> [*]
```

The timeout of a job counts only the time it is running. Python cannot stop a thread, so
`check_deadline()` is called before each model call and each verification step and raises
`JobTimeout` when the limit is passed.

### 7.3 Rubric versions

```mermaid
stateDiagram-v2
    [*] --> generating: generate (version n)
    generating --> draft: model answer valid, or keyword fallback
    generating --> failed: generation failed for good
    failed --> generating: generate again
    draft --> draft: edit (PUT)
    draft --> approved: approve
    approved --> [*]
    approved --> draft_next: revise
    state "draft (version n+1)" as draft_next
    draft_next --> approved_next: approve
    state "approved (version n+1, now current)" as approved_next
```

An approved version is never changed. Scoring uses the highest approved version; several drafts
may exist and only approval decides which becomes current. An assessment records the rubric id and
version it used.

For draft generation (`M2`), `agents/rubric/` runs a deterministic pipeline skeleton (`ingest ->
boilerplate -> receiver -> parser -> guardrails -> schema -> lint`) with optional code-bounded
hybrid extensions controlled via `agents/.env`: `RUBRIC_MODE=per_dimension` for smaller 4B-friendly
per-dimension prompts with per-dimension fallback, `RUBRIC_CRITIC_ENABLED` for a bounded monotonic
critic/revise loop (`critic.py`, backed by shared quality/observability and evidence-capability checks
in `quality.py`), and `RUBRIC_SPARSE_GATE_ENABLED` (`sparsity.py`) to surface non-blocking recruiter
clarification requests via `warnings`. Each draft records a bounded, raw-JD-free `TraceEntry` list
persisted inside `AuditLog.detail["trace"]` by `backend/app/handlers.py:_rubric`.

### 7.4 Other lifecycles

| Object | States and moves |
|---|---|
| Assessment, verification | `pending` to `running` to `done` or `failed`; verification also `skipped` when the mode is `off`; a rerun reuses the row |
| Interview kit | `generating` to `ready` or `failed`; a regeneration or an edit adds a version; a kit is stale when the assessment or verification is newer than the one it was written from |
| Interview booking | `booked` to `rescheduled` (a new row replaces it) or `cancelled`; rows are never deleted |
| Scorecard | `draft` (autosaved) to `submitted` (locked); an admin unlock returns it to `draft` with the reason recorded |
| Decision | `proposed` to `approved` or `returned` for an offer; `final` for a rejection or a hold |
| Offer | `sent` to `accepted`, `declined`, `withdrawn` or `expired` |
| Candidate feedback | `draft` to `approved`; an edit returns it to `draft` |
| Review request | `open` to `resolved` with outcome `upheld` or `changed` |
| Job | `draft` to `open` (needs an approved rubric) to `closed` |

---

## 8. Algorithm viewpoint

This section states the rules that produce every verdict, level, rank and statistic. Constants
are quoted from the code; the file named first in each subsection is the authority.

### 8.1 Claim extraction (`agents/assessment/claims.py`)

`extract_claims(profile, links)` turns the parsed profile into short factual statements, with no
model. Identifiers are stable for the same profile, so citations and verifier results can refer
to them.

| Profile part | Claim id | Kind, section | Text pattern |
|---|---|---|---|
| Education entry *i* | `edu-i` | education, education | "Studied *degree* at *institution* from *start* to *end*, grade *g*." |
| Experience entry *i* | `exp-i` | experience, experience | "Worked as *title* at *organisation* ... Described work: *description*" |
| Project *i* | `proj-i` | project, projects | "Built a project called *name* using *technologies*. Described work: ..." |
| Publication *i* | `pub-i` | publication, credentials | "Published '*title*' in *venue* (*year*)." |
| Certification *i* | `cert-i` | certification, credentials | "Holds the certification '*name*' from *issuer* (*date*)." |
| Skill *name* | `skill-<slug>` | skill, skills | "Lists the skill *name*" |
| Link | `link-<site>[-n]` | link, credentials | "The CV lists a *kind* link: *url*." |

Descriptions are cut to 400 characters (`MAX_DESCRIPTION_CHARS`). Each claim carries its `source`
(`cv`, or `form` for links typed into the application form) and `refs` to related link claims, so a
project with a GitHub link can be checked through that link.

### 8.2 Corroboration from the CV alone (`agents/assessment/corroborate.py`)

One table, `RULES`, decides the first verdict of each claim kind; no other code sets a CV-only
verdict. Confidence values are in `CONFIDENCE`.

| Claim kind | Rule | Verdict, confidence |
|---|---|---|
| skill | Mentioned (whole word) in an experience title or description, or a project description or technology list | `supported` 0.6, or 0.7 when mentioned in more than one claim |
| skill | Not mentioned | `unverifiable` 0.3 |
| education, experience | Nothing in the CV can confirm the entry; dates are checked by the date verifier | `unverifiable` 0.3 |
| project, certification, publication | A link is given | `partly_supported` 0.5 |
| project, certification, publication | No link | `unverifiable` 0.3 |
| link | Existence and content are checked externally | `unverifiable` 0.3 |

No CV-only rule gives `contradicted`. `unverifiable` means "not yet checked", never "false".

### 8.3 Verification and the merge table (`agents/verification/`)

`run_verifiers` runs the verifiers that the mode allows (`off`: none; `offline`: those with
`needs_network = False`, the date and LinkedIn checks; `online`: all, in order). Each verifier
returns a `VerificationResult` or nothing. Any failure inside a check (timeout, refused address,
rate limit, private repository, server error) becomes `unverifiable` with the reason.
`contradicted` requires positive evidence: a DOI whose title overlaps the claim by less than 20%,
a certificate page that names a different holder, impossible dates.

**Step 1: reduce several results to one** (`best_result`, rank contradicted 3, supported 2,
partly supported 1, unverifiable 0, then the highest confidence). A contradiction is never hidden
by a support.

**Step 2: merge with the CV verdict** (`merge`). Rows are the best verifier result, columns the
internal verdict; "=" keeps the internal verdict.

| Verifier result | Internal supported | Internal partly_supported | Internal unverifiable | Internal contradicted |
|---|---|---|---|---|
| contradicted | contradicted | contradicted | contradicted | contradicted |
| supported | supported (external) | supported (external) | supported (external) | supported |
| partly_supported | = | partly_supported | partly_supported | = |
| unverifiable | = | = | = | = |

`verified_by` keeps `cv_internal` and every verifier that ran; `verifications` keeps each result.
`externally_supported` is set when the winning result is `supported` and came from a check that
read an outside source. Verifier flags such as `ownership_check` do not take part in the table;
the aggregation turns them into recruiter flags (Section 8.6).

```mermaid
flowchart LR
    A[CV-only verdict] --> M{merge}
    R1[verifier results] --> B[best_result: contradicted over supported over partly over unverifiable, then confidence] --> M
    M -->|external contradicted| X[contradicted]
    M -->|external supported| S[supported, external]
    M -->|external partly, internal weaker| P[partly_supported]
    M -->|otherwise| K[internal verdict kept]
```

### 8.4 Blinding (`agents/assessment/blind.py`)

Blinding is applied to the claims after corroboration and before any prompt is built. It replaces
every token of the candidate's name (3 characters or more) with "the candidate", removes email
addresses, phone numbers, URLs that contain the name, labelled personal fields (address, date of
birth, age, gender, nationality, marital status, religion, CNIC, passport), photo references,
titles, gender words and pronouns, and maps pronouns to neutral forms ("he", "she" to "they";
object "her" and "him" to "them"; possessive "her" and "his" to "their"). Institution names are
kept. Rationales from the model are checked with `protected_mentions` and `prestige_mentions` and
flagged.

### 8.5 Scoring modes

Each of the five sections (education, experience, projects, skills, credentials) is scored only
against the dimensions whose evidence sources the section can supply (`SECTION_SOURCES`). A model
answer is validated: unknown dimensions and claim ids are dropped, a level with no remaining
citation becomes null, rationales are cut to 2 sentences. An invalid answer is retried once with
the errors; two invalid answers, a timeout or an unreachable model give the keyword fallback.

**Holistic** (`agents/assessment/agents.py`). The model reads the five anchors of each dimension
and picks a level with citations.

**Checklist** (`agents/assessment/checklist.py`). For each dimension and each anchor level
L in {2, 3, 4, 5} the model answers `{"cited": [...], "met": true|false}` for the statement "Does
the evidence show: *anchor L*". Dimensions are sent `CHECKLIST_BATCH_SIZE` at a time (default 2; 0
sends a whole section); a batch that fails is asked again one dimension at a time. Experience
claims carry `duration_months` computed in code. A citation counts only if the claim mentions the
dimension. The level is derived by `checklist_level`:

```
relevant = claims of the section that mention the dimension
if relevant is empty:            level = null
else:
    level = 1
    for L in 2, 3, 4, 5:
        if check[L].met and check[L].cited is not empty: level = L
        else: stop
cited = claims cited by the met levels (all relevant claims when level = 1)
```

**Hybrid** (`agents/assessment/features.py`). Evidence features are counted from the claims
that mention the dimension and are not contradicted: months of jobs whose description mentions it
(the union of the job spans, both end months counted, "present" running to today), projects,
substantial projects (tests, deployment or real users named in the text), coursework or
certificates, and distinct sections. Rule tables give a feature level; the highest wins:

| Measure | Rule (at least, gives level) |
|---|---|
| Months in jobs | 18 gives 4, 6 gives 3, 1 gives 2 |
| Substantial projects | 2 gives 4, 1 gives 3 |
| Any project | 1 gives 2 |
| Coursework or certificate | 1 gives 2 |
| Distinct sections | 3 gives 2 |
| Months 36 or more and 2 or more substantial projects | 5 |
| Only named in a skills list | 1 |

The hybrid level combines the checklist level *c* and the feature level *f*:

```
if c or f is null:        level = c                       ("unchecked")
elif f == c:              level = c, confidence + 0.1      ("agree")
elif |f - c| < 2:         level = c                       ("close")
else:                     level = c + sign(f - c) x 1      ("adjusted", at most one step)
```

Levels from the keyword fallback and levels backed only by contradicted claims are not adjusted.

**Skill only cap** (checklist and hybrid modes, applied after the hybrid adjustment). When every
claim cited for a dimension comes from the skills list, the level is capped at 2 with the note
"only listed as a skill": listing a skill is not evidence of depth.

**Keyword fallback** (`agents/assessment/fallback.py`). Level 3 when a supported claim contains
the dimension's key terms, 2 when only unverifiable claims do, null otherwise; contradicted claims
never count. Confidence is capped at 0.4 (`FALLBACK_CONFIDENCE_CAP`) and the source is
`fallback`.

### 8.6 Aggregation, fit and `fit_adjusted` (`agents/assessment/aggregate.py`)

For each dimension, over all sections that scored it with a valid citation:

```
eligible = levels backed by at least one cited claim that is not contradicted
capped   = min(level, 2) for levels backed only by contradicted claims
level    = max(eligible) if eligible else max(capped) with note "backed only by contradicted claims"
```

Confidence over the cited claims *c*:

```
value(c)   = max(confidence(c), 0.8)  if c is supported by an outside source
           = confidence(c)             otherwise
confidence = mean(value(c))
           - 0.2 if every cited claim is still unverifiable
confidence = max(confidence, 0.1), and at most 0.4 for a fallback level
```

Flags (signals, never rejections): `must_have_gap` for a must-have dimension with null or level 1;
`contradicted_claim` for each contradicted claim; `ownership_check` for a claim whose repository
ownership was not confirmed and that is not supported.

With weights *w_d*, levels *L_d* (null treated as stated) and total weight *W = sum of w_d*:

```
overall_fit  = sum(w_d x L_d over scored d) / sum(w_d over scored d)        (1 to 5, or null)
coverage     = sum(w_d over scored d) / W                                     (0 to 1)
fit_adjusted = sum(w_d x L_d, null counts as 0) / W / 5 x 100                (0 to 100)
```

`fit_adjusted` rewards evidence instead of ignoring gaps: a candidate with one strong dimension and
nothing else does not outrank a candidate with evidence on every dimension.

### 8.7 Uncertainty bands, tiers and tie groups (`agents/ranking/rank.py`)

The module docstring of `rank.py` is the authority and `CONFIG` holds every threshold.

**Effective range of a dimension:**

| Dimension | Range |
|---|---|
| Level *L* with confidence 0.5 or more | [L, L] |
| Level *L* with confidence below 0.5 or not recorded | [L - 1, L + 1], clamped to 0 to 5 |
| Null (no evidence found) | [0, 2] |

**Band:** `low = sum(w_d x range_low_d) / W / 5 x 100` and `high` likewise with the upper ends,
clamped to 0 to 100 and widened if needed to contain `fit_adjusted`.

**Tier** (checked in this order):

| Tier | Condition |
|---|---|
| `insufficient_evidence` | coverage below 0.5 |
| `strong_match` | low 65 or more and no `must_have_gap` flag |
| `possible_match` | high 50 or more |
| `unlikely_match` | otherwise |

**Order:** tier (strong, possible, insufficient, unlikely), then `fit_adjusted` descending, then
coverage descending, then application id. A candidate who could not be read well is placed before
one who was read well and does not fit.

**Tie groups:** walking the ordered list, two neighbours in the same tier whose bands overlap
(`low_a <= high_b` and `low_b <= high_a`) share a group id; a chain of overlaps forms one group.

### 8.8 Weight sensitivity and the suggested shortlist

**Sensitivity.** With a fixed seed (6), the ranking is recomputed 50 times; each run multiplies
every dimension weight by a factor drawn uniformly from [0.85, 1.15] and renormalises the weights
to sum to 1, then recomputes `fit_adjusted`, coverage, the band and the tier of every candidate.
For each candidate the lowest and highest rank seen (including the unperturbed rank) give the
spread; the label is `stable` for a spread of at most 1, `moderate` for at most 3 and `sensitive`
above.

**Explanation.** Top contributors are the three dimensions with the largest `w x L`; separating
dimensions are the two with the largest `|w x (L - L_above)|` against the candidate ranked just
above; gaps, contradicted claims and ownership checks are listed.

**Suggestion** (`suggest`, target *T* = the job's `shortlist_target`, default 5):

```
suggested = 0
for item in ranked order:
    if item has a must-have gap: skip
    if tier is strong_match, or (tier is possible_match and suggested < T):
        mark suggested, suggested += 1, add reasons (and "Check" reasons for flags)
for item in ranked order while suggested < T:
    if item has a gap and tier is possible_match:
        mark consider_with_gaps, suggested += 1, name the gap
```

Every strong match is suggested even beyond the target; insufficient and unlikely candidates are
never suggested.

### 8.9 Decision packet (`agents/decision/packet.py`)

For each rubric dimension with CV level *c* (or null) and the levels *i_1 ... i_n* from submitted
scorecards (not assessed answers excluded):

```
if n = 0:         combined = c                         (null when c is null)
elif c is null:   combined = round(mean(i), 1)
else:             combined = round(0.6 x mean(i) + 0.4 x c, 1)
```

The weights are the settings `decision_interview_weight` (0.6) and `decision_cv_weight` (0.4) and
are shown in the packet. `combined_fit` applies the `fit_adjusted` formula of Section 8.6 to the
combined levels.

Open issues:

| Type | Condition |
|---|---|
| `must_have_gap` | A must-have dimension with null or CV level 1 and no interview level of 3 or more |
| `unaddressed_claim` | A contradicted or ownership check claim that no kit question targeted, or whose question's dimension has no note in any submitted scorecard |
| `interviewers_disagree` | Two interviewers' levels on a dimension differ by 2 or more |
| `bias_lint` | A scorecard's notes or summary matched the fairness word lists |

Panel majority: more `yes` and `strong_yes` than `no` and `strong_no` gives `yes`, the opposite
gives `no`, a tie gives none. A decision is against the panel when it is an offer with majority
`no` or a rejection with majority `yes`; a hold never is.

Brief, built by rule: strengths are the three dimensions with the highest combined level (ties by
weight, then rubric order); concerns are the open issues, then the two lowest combined dimensions
that are not strengths. Every line carries `refs` to its dimension, claim or scorecard.

Candidate feedback (`agents/decision/feedback.py`) takes the two best combined dimensions as
strengths and the two lowest of the rest as development areas, and phrases a strength from the anchor of the combined level and a development area
from the anchor one level above (level 5 stays at 5); `lint_feedback` refuses text with scores,
ranks, levels, names or protected terms.

### 8.10 Interview kit (`agents/interview/kit.py`)

The input is blinded: per dimension of the stage, its anchors, the must-have gap, the claims to
check (unverifiable, partly supported or with an ownership check) and the claims that support the
level; the level itself is not sent. After the model answers (or without it):

1. Drop unknown dimensions and claim ids; replace an unknown purpose.
2. Drop a question that names a protected attribute or a pedigree proxy (the rubric lint lists),
   or that mentions a level, a score or the assessment; note the drop on the kit.
3. Replace a strong answer written in the candidate's voice with one in terms of the anchors.
4. Keep at most 3 questions per dimension; top up a dimension with fewer than 2 from templates.
5. Ensure the required purposes: `fill a gap` when the dimension has a gap or no level,
   `verify a claim` when it has claims to check.

Template fallback: one question per dimension from its anchors plus "Tell me more about *claim*"
for up to two claims to check.

### 8.11 Fairness statistics (`backend/app/fairness/metrics.py`)

The full method, with how to read a flag, is in [docs/fairness.md](fairness.md). All arithmetic
uses exact fractions.

For a step (applied to shortlisted, shortlisted to invited, interviewed to offered, applied to
offered) and one question, each candidate who reached the start of the step and for whom the step
is decided is a record (group, selected). Groups with fewer than 10 records, `prefer_not` and no
answer are excluded from comparison.

```
rate(g)          = selected(g) / considered(g)
impact_ratio(g)  = rate(g) / max over reported groups h of rate(h)
flag             = impact_ratio(g) < 4/5  or  impact_ratio(g) > 5/4        (bounds inside)
```

Fisher's exact test, two sided, for group *g* against all other reported groups, on the table
[[a, b], [c, d]] (selected and not selected in *g*, then in the others), with *n = a + b + c + d*:

```
P(X = x) = C(a + c, x) x C(b + d, (a + b) - x) / C(n, a + b)
p        = sum of P(X = x) over every x with P(X = x) <= P(X = a) x (1 + 1e-7)
marked   = p < 0.05
```

Context per group: mean `fit_adjusted` and mean interview level (mean of the levels in the
candidate's submitted scorecards), each with its count.

Conditional check at shortlisting: the same comparison within the `fit_adjusted` bands [0, 40),
[40, 65) and [65, 100]. Verdict: `no_gap` when the overall comparison has no flag;
`persists_within_bands` when any band has a flag; `explained_by_fit` when flagged overall, at least
one band could be compared and none has a flag; `cannot_tell` when no band has two groups of 10 or
more.

### 8.12 Queue scheduling (`backend/app/queue_service.py`, `backend/app/worker.py`)

`claim_next(kinds)` selects the queued job of the lane's kinds with the highest priority, oldest
first (`ORDER BY priority DESC, id`), and marks it running. Priorities: rubric 30, rank 30,
interview kit 25, parse 20, verify 10, assess 10, expire offers 5. `enqueue` returns the existing
job when one of the same kind and target is queued or running. `mark_done` adds the handler's
follow up job in the same transaction. A failure calls `fail_or_retry`: with an attempt left the
job is queued again and the target reset; otherwise it is failed, the error recorded and the
handler's failure hook run. The model lane has a single worker thread, which is the only caller of
the model server.

### 8.13 CV extraction and parsing (`agents/parsing/`)

The parse job has four layers, in this order. The model is only used by the third.

1. **Extraction** (`text.py`, `extract.py`). pdfplumber words become `Line` objects with a page
   and a character offset. `detect_gutter` finds a two-column page from the gap in word x
   positions; `order_lines` then reads the left column before the right. `strip_repeated_margins`
   removes lines that repeat at the top or bottom of most pages, and `merge_hyphenated` joins a
   word split across a line break. `Document.locate` maps a value back to its page and offset.
   More than 30 pages is refused; no text at all raises `ValueError` and the upload endpoint
   returns 422.
2. **Rules** (`contacts.py`, `sections.py`, `links.py`). Contacts and links are always
   deterministic. `split_sections` uses headings and their aliases, and accepts content on the
   heading line when the rest is not link-like. `_blocks` groups lines into entries using a
   section-specific predicate (a new degree, a new title with a date, a new certificate name)
   and `_page_of` attaches the page. `parse_skills` flattens category labels. `parse_publications`
   keeps a title and the venue line below it in one entry. `parse_certifications` keeps issuer and
   credential lines with the certificate above them and rejects a URL as a credential id. Without
   headings, `parse_rules` reads the whole text and takes only labelled or three-item lines as
   skills, with a warning.
3. **Model** (`structure.py`). The prompt contains `Profile.model_json_schema()`. A CV longer than
   12,000 characters is split into line-aligned chunks with a 400-character overlap, at most 8
   chunks; the result carries a truncation warning if text remains. An invalid answer is retried
   twice with the validation error appended. Chunk profiles are merged without duplicate entries,
   then `ground_profile` removes an entry field whose words do not appear in the CV text (skipped
   for snippets under 200 characters), and `_merge_rules` fills only sections the model left
   empty. Lists are capped (education 10, experience 20, projects 20, publications 50,
   certifications 30, skills 100). If every chunk fails, the rule profile is used and
   `used_fallback` is true.
4. **Reconciliation**. `find_links` is the only source of links: a model link is replaced by the
   deterministic link with the same `dedupe_key` or set to null. A project link is attached from
   its label, path segment or source text; a lone certificate or publication link is attached to
   the lone entry; a certificate link is matched by credential id. `attach_document` adds pages
   and source lines to a profile parsed without the document (the evaluation scripts and tests
   that parse plain text). The parse queue job always passes the document.

`ParseResult.quality()` records `used_fallback`, `model_used`, the chunk count, the fields the
grounding check dropped, warnings, the flag count and types, and link and entry counts. The
handler stores it as `parse_quality` in the profile JSON, beside `clean_text`, `quarantine` and
`parse_flags` from the same `ParseResult`; `finish_parse` scans the form links, adds their flags
and overwrites the link count after merging them. The evaluation set and metrics are in `evaluation/m3/`.

**Additions to the four layers.**

- *Pixel check* (`pixels.py`). After extraction each PDF page is rendered twice with pypdfium2,
  once as it is and once with its text objects removed, and the two images are compared. A word
  under which no pixel changes was never drawn where a reader can see it: zero opacity, the
  invisible render mode, text the colour of its background, or text painted over by a later
  shape. It is marked `render_diff_invisible` and quarantined like any other hidden span. A word
  that does change pixels is marked `rendered`, which clears the weak flags the rectangle
  heuristics raise for text over a photograph or a gradient. Rotated or cropped pages, text inside
  form XObjects and the invisible text layer an OCR tool lays over a scan are skipped, and any
  error leaves the words as they were. `CV_PIXEL_CHECK=off` turns it off.
- *Reading order for right-to-left text* (`text.py`). pdfplumber returns Urdu and Arabic glyphs
  in visual order. `logical_order` reverses the letters of right-to-left words and the order of
  word runs on a right-to-left line, keeping Latin runs and digits as written, and presentation
  forms are folded by NFKC. Urdu section headings, `تاحال`/`جاری` as "present" and the Urdu comma
  as a separator are recognised by `sections.py`.
- *Career breaks* (`sections.py`, `normalise.py`). A stated break (`Career break`, `Sabbatical`,
  `Parental leave`, `Caring for ...`) is read as a `CareerBreak`, never as a job, and a gap of six
  months or more between the education and experience intervals is added as an inferred break
  (`stated: false`). `career_breaks` is program-owned. Breaks are not claims, so nothing scores
  them; M9 reads them to compare outcomes for candidates with and without a break.
- *Reworded injections* (`paraphrase.py`). Beside the fixed patterns, sentences are checked for
  roles: an address to an automated reader, a reference to the candidate, a demanded outcome, an
  override of the criteria and a directive. Combinations of roles give Tier A or B, a sentence is
  checked alone and with its neighbour, and the rules were checked against every CV string in
  the evaluation sets and the M4 fixtures with no false positive.

**Why not Docling or Unstructured.** The proposal named a layout library (Docling or
Unstructured) for extraction. M3 uses pdfplumber and pypdfium2 directly instead. Both libraries
return text blocks with a reading order and a type, which is what a parser needs, but they drop
what the security layer needs: the colour, size, render mode and position of every character,
the filled rectangles and images under it, and the ability to render the page with and without
its text. Without those the hidden-text checks above cannot run, and hidden text is the main
attack on an LLM screener. The layout work the libraries would have done (columns, reading
order, repeated margins, headings by typography, tables as rows) is done by `text.py` and
`sections.py` and measured by `evaluation/m3/`. Docling also brings a deep-learning layout model,
which would double the CPU cost of a parse on the reference laptop. The cost of the choice is
that layouts the rules do not know are read less well than a trained layout model might read
them; the consented real-CV set in `evaluation/m3/consented.py` exists to measure that.

---

## 9. Deployment viewpoint

### 9.1 Local laptop (reference configuration)

Everything runs on one machine. This is the configuration used for development, the evaluation
runs and the demonstrations: a laptop with 8 GB of RAM (7.7 GB usable) and an MX350 GPU, on which
Ollama runs `qwen2.5:3b` mostly on the CPU.

```mermaid
flowchart TB
    subgraph Laptop["Laptop, 8 GB RAM (Windows or Linux)"]
        BROWSER[Browser]
        VITE["Vite dev server :5173 (proxies /api)"]
        subgraph Uvicorn["uvicorn backend.app.main:app :8000"]
            API[FastAPI routers]
            W1[Model worker thread]
            W2[Other worker thread]
        end
        OLLAMA["Ollama :11434, qwen2.5:3b"]
        SQLITE[("cvere.db (SQLite)")]
        DATA[("data/: uploads, offers, cache")]
    end
    NET[(Internet: GitHub, Crossref, arXiv, CV links)]
    BROWSER --> VITE --> API
    API --> SQLITE
    W1 --> SQLITE
    W2 --> SQLITE
    W1 -->|one call at a time| OLLAMA
    API --> DATA
    W2 -.->|VERIFICATION_MODE=online| NET
```

Set up: `ollama pull qwen2.5:3b`; a virtual environment with `backend/requirements.txt`; `.env`
from `.env.example`; `alembic upgrade head`; the first admin with
`python -m backend.app.cli create-user`; `uvicorn backend.app.main:app`; and `npm run dev` in
`frontend/`. The two worker threads start and stop with the API (`JOB_WORKERS=false` starts none).
With `VERIFICATION_MODE=offline` the laptop needs no network connection at all.

### 9.2 Laboratory GPU option

Models of 7B parameters and more do not fit in 8 GB of RAM (issue #21). For them the model server
moves to the laboratory GPU machine; nothing else changes, because the model is reached only
through `LLM_BASE_URL` and `LLM_MODEL`. The model remains self-hosted on the organisation's own
hardware, so no candidate data reaches an external AI service. PostgreSQL 16 is the database for a
shared installation.

```mermaid
flowchart LR
    subgraph App["Application host (laptop or lab server)"]
        FE[Frontend build or dev server]
        BE[uvicorn: API and workers]
        DATA[(data/)]
    end
    subgraph GPU["Laboratory GPU machine"]
        OLL["Ollama, 7B or larger model"]
    end
    PG[("PostgreSQL 16")]
    FE --> BE
    BE -->|LLM_BASE_URL over the lab network| OLL
    BE -->|DATABASE_URL=postgresql+psycopg://...| PG
    BE --> DATA
```

Configuration for this option: `LLM_BASE_URL=http://<gpu-host>:11434`, `LLM_MODEL=<model>`,
`DATABASE_URL=postgresql+psycopg://user:password@host:5432/cvere`, `PUBLIC_BASE_URL` and
`CORS_ORIGINS` set to the address users open, and `COOKIE_SECURE=true` behind HTTPS. Timeouts
(`JOB_TIMEOUT_*`) can be lowered when the GPU answers faster.

### 9.3 Continuous integration

GitHub Actions (`.github/workflows/ci.yml`) runs four jobs on Ubuntu for every pull request to
`main`: `commit-hygiene` (Python 3.13), `backend` (ruff, migrations on SQLite, tests with
coverage), `backend-postgres` (a PostgreSQL 16 service, migrations and the same tests) and
`frontend` (Node 22, `npm test`, `npm run build`). No model server is available in CI; tests stub
model calls and mock HTTP.

---

## 10. Design decisions and rationale

### 10.1 A local model, with deterministic fallbacks

**Decision.** Every model call goes to a self-hosted model through Ollama (`backend/app/llm.py`);
the default is `qwen2.5:3b`. Each model based function has a deterministic fallback: keyword rubric,
regular expression parser, keyword section scoring, template interview kit.

**Rationale.** CVs are personal data. Sending them to an external AI service would move them out of
the organisation's control and make the system depend on a third party's availability, prices and
retention rules. A local model keeps the data on the machine and works offline. A 3B model is
what 8 GB of RAM allows; its weakness (levels clustered at 3 in the first M4 run) was addressed by
design (checklist and hybrid modes, `fit_adjusted`) rather than by a larger external model.
Fallbacks make the pipeline finish even when the model server is down. The parser reads a long CV
in overlapping chunks and removes a model value that is not found in the CV text, so a weak model
cannot invent a degree or a link.

**Alternatives considered.** A hosted model API (rejected for privacy and the project constraint);
a 7B model on the laptop (does not fit; available on the lab GPU, Section 9.2).

### 10.2 Blinding before the model, and names hidden from people by default

**Decision.** The candidate's name, contact details, personal fields, gender words and pronouns
are removed from every prompt (`blind.py`). Institution names are kept, and prompts tell the model
not to judge by prestige. In the user interface, names are hidden in the ranking and on the
candidate page until a recruiter reveals them, and every reveal is audited; interviewers never see
identities. Demographic answers are kept in a separate table that no scoring code may read.

**Rationale.** A model cannot be influenced by what it never receives. Removing institution names
would remove evidence the education dimension needs, so the risk is measured instead by the
institution swap check. The counterfactual blinding check measures the result: 168 of 168 variants
(100%) byte identical. An earlier run (155 of 168) found two defects, a surname inside an
employer name and a claim cut to 400 characters before blinding; both were fixed.

### 10.3 Unverifiable never means false

**Decision.** A verifier that cannot check a claim (failure, block, rate limit, private
repository, page without the expected text, LinkedIn) returns `unverifiable` with a reason.
`contradicted` needs positive evidence that the claim is false. A repository whose contributors do
not include the candidate gives the `ownership_check` flag ("Check with candidate"), not a
contradiction. In scoring, an unverifiable claim still counts, with a confidence penalty of 0.2
only when every cited claim is unverifiable.

**Rationale.** Absence of evidence on the public internet says more about where a person worked
(private repositories, employers' accounts, sites that block automated readers) than about whether
the claim is true. Treating it as false would penalise candidates for things outside their
control and would turn a network error into a rejection. The merge table therefore only lets an
external check raise a verdict or contradict it with evidence, never lower a verdict because it
could not check.

### 10.4 A human in the loop at every decision

**Decision.** The system suggests and explains; people decide. Ranking produces a suggestion with
tiers, ties and bands; shortlisting needs a recruiter's action, with a written reason when it
disagrees with the suggestion. Interview scorecards are independent and locked. An offer needs a
second person with the admin role. A decision against the interviewers' majority needs an explicit
confirmation and a reason. Candidates can ask for a human review of a rejection.

**Rationale.** Hiring decisions affect people's livelihoods and are subject to regulation of
automated decision making. The agents are good at gathering and organising evidence consistently;
they are not accountable. Reasons, snapshots and audit entries make each decision explainable
after the fact, and the four-eyes rule prevents one person from making an offer alone.

### 10.5 No automatic rejection

**Decision.** No component moves a candidate to `rejected`. A must-have gap, a contradicted claim,
low coverage or an unlikely tier is a flag with text such as "A signal for the recruiter, not a
rejection". A must-have gap only prevents a candidate from being suggested automatically; such
candidates are still listed, in "Consider, with gaps" when the target is not met. Null (no
evidence found) is a separate state from level 1, and low coverage gives the tier
`insufficient_evidence`, ordered before `unlikely_match`.

**Rationale.** A CV is an incomplete record. A small model may miss evidence, a parse may drop a
section, and a candidate may simply describe their work modestly. Automatic rejection would make
those errors final and invisible. Keeping every candidate visible, with the reason for their
position, lets a person correct the system.

### 10.6 Fairness data isolated from scoring

**Decision.** Self-identification answers are optional, default to "prefer not to say", live only
in `demographic_responses`, are read only by `backend/app/fairness/`, and are reported only in
aggregate to admins with groups under 10 suppressed. `backend/tests/test_fairness_isolation.py`
fails the build if any scoring, ranking, verification, interview or decision module imports the
model or names its table.

**Rationale.** Monitoring outcomes by group is necessary to detect bias, but the same data must
never become an input to a decision. A static check makes the separation part of the build rather
than a convention.

### 10.7 Uncertainty shown instead of false precision

**Decision.** Rankings carry a band, a tier, tie groups and a stability label; the user interface
offers no sort by a raw score. Levels are integers with confidence; null is distinct from 1.

**Rationale.** With a 3B model, 87% of scored dimensions in the M6 evaluation had a confidence
below 0.5. Presenting ranks 2 to 8 as a strict order would claim a precision the evidence does not
have. Tie groups tell the recruiter where the ranking cannot distinguish candidates.

### 10.8 A persistent job queue with one model caller

**Decision.** All slow work is a row in `queue_jobs`, processed by two worker threads: a model lane
with a single worker and another lane. Priorities let a recruiter's rubric and a candidate's parse
go ahead of slow assessments. Follow up jobs are added in the same transaction that completes a
job.

**Rationale.** The model server handles one request well and several badly on a laptop; one
caller removes the need for a lock. A database table survives restarts without an extra service
such as a message broker, which matters on a single laptop. The real queue check (26 jobs, 34.4
minutes, no failures) showed the priorities working as designed.

### 10.9 Schema by migrations, enums as constrained strings

**Decision.** The schema is created and changed only by Alembic migrations; the server refuses to
start on an older schema; every enum is a string with a check constraint. Tests build their
database by running the migrations, on SQLite and on PostgreSQL 16 in CI.

**Rationale.** Earlier versions patched columns at start-up (issue #19), which was not versioned or
reversible. Running the migrations in every test run tests them continuously. String enums with
constraints behave the same on both databases and avoid `ALTER TYPE`, which PostgreSQL cannot
always run in a transaction.

### 10.10 Pure functions for the rules

**Decision.** Ranking, the decision packet, candidate feedback, the fairness statistics, the merge
table, the checklist rule and the feature rules are pure functions over plain data, with their
thresholds in one place (`CONFIG`, `RULES`, rule tables, settings).

**Rationale.** These rules decide what a recruiter sees. As pure functions they are tested on
constructed inputs at their boundaries (for example the four-fifths bound, the band edges, the tie
chain) and their behaviour can be read in one file. The evaluation harness can rerun them on cached
model answers without calling the model.

---

## 11. Planned extension: dynamic agent orchestration

**Status: designed, not implemented.** This section describes the design of Abdul Rehman
(research brief, December 2026) for the second semester. The system submitted for the Mid Defense
does not contain it; the requirements are FR-89 to FR-96 in the [SRS](srs.md#411-planned-dynamic-agent-orchestration-second-semester-not-in-the-mid-defense-system).
Framework comparisons below are qualitative and not measured; the estimates are provisional.

### 11.1 Problem and idea

The M4 section agents and the M5 verifiers are written for the kinds of evidence the system knows:
CV text, GitHub repositories, DOIs and links. Writing a new agent by hand for every profession
(a designer's portfolio, an environmental engineer's impact report) does not scale. The extension
adds a layer that decides at run time which workers and tools evaluate a candidate's claims. An
agent here is a model together with instructions, tools, state and an execution policy; creating
one needs neither training a new model nor generating executable code.

| Static design (current) | Dynamic design (planned) |
|---|---|
| Fixed agents per kind of evidence | A supervisor writes task specific worker specifications |
| Predetermined tools and paths | Tools chosen from an approved capability registry |
| New code for each profession | Reusable workers adapt to an unfamiliar kind of evidence |

Techniques used: supervisor and workers (ReAct style loops inside each worker [10], lead agent that
plans and replans [13], dynamic groups of expert agents [12]; see the
[literature review](literature-review.md)), plan then execute (a plan is validated before any
external access) and an agent factory that gives each worker its own instructions and permissions.

### 11.2 Architecture

```mermaid
flowchart TD
  A[Approved rubric, parsed CV and links<br/>from M2 and M3] --> B[Supervisor and planner<br/>claims, evidence needs, capabilities]
  B --> C[Agent factory and tool registry<br/>validate specs, resolve permitted tools]
  C --> D1[Worker: repository]
  C --> D2[Worker: visual portfolio]
  C --> D3[Worker: publications]
  C --> D4[Worker: technical document]
  D1 & D2 & D3 & D4 --> E[Tool execution layer<br/>MCP, official APIs, HTTP, browser]
  E --> F[Evidence validator and aggregator<br/>citations, verdicts, limits, bounded replanning]
  F --> G[Shared evidence records<br/>M6 scoring, M7 follow up, human review]
```

Principle: the supervisor *selects* tasks; application code *enforces* permissions, budgets and
output schemas. A worker cannot grant itself a tool or a higher limit.

### 11.3 Components

| Component | Responsibility | Main data |
|---|---|---|
| Supervisor and planner | Reads the approved rubric, the extracted claims and the links; decides which claims need which evidence and capabilities | `ExecutionPlan` |
| Agent factory | Turns each plan item into a worker with task instructions and only the tools the registry allows | `AgentSpec` |
| Tool registry | Stores tool identifier, description, capability tags, schemas, permissions and limits; resolves tools by capability and permission (tags first; a sentence embedding model only if the registry grows) | registry records |
| Workers | Run a bounded loop: choose a tool, observe, decide whether the evidence suffices | worker state |
| Tool execution layer | Calls MCP servers, official APIs, HTTP retrieval and an isolated browser | tool results |
| Evidence validator and aggregator | Checks that every source reference can be retrieved and that verdicts match their evidence; triggers bounded replanning or escalation | evidence records |

`AgentSpec`: goal, claim identifiers, required capabilities, allowed tool identifiers, maximum tool
calls and time limit. `ExecutionPlan`: the list of specs and the replanning limit. Both are
Pydantic models validated against the registry before any worker starts.

### 11.4 Tool discovery and selection

MCP standardises how a tool is discovered (`tools/list`) and called (`tools/call`) on a configured
server; it does not give access to every application, so only registered servers are used. MCP and
APIs are not exclusive: a server may wrap an API or a browser. An official API is preferred to an
untrusted MCP server.

```mermaid
flowchart TD
  G[Evidence goal] --> F[Filter approved tools by capability and permission]
  F --> P[Preferred: MCP server or official API]
  P -->|no sufficient evidence| H[Fallback: HTTP retrieval of a permitted public document]
  H -->|no sufficient evidence| B[Fallback: browser, with accessibility snapshot and screenshot]
  B -->|no sufficient evidence| U[Unverifiable: interview follow up or human review]
```

| Capability | Possible tools |
|---|---|
| Code and repository evidence | GitHub REST API or MCP server |
| Public content and engagement | YouTube Data API, permitted browser access |
| Publications and authorship | Crossref, OpenAlex, ORCID |
| Visual portfolio and documents | Browser screenshots, a vision language model, a PDF reader |
| Scheduling (M7) | Google Calendar API or an approved MCP integration |

The existing M5 checks (GitHub, DOI, link reachability) become the first entries of the registry,
so the current behaviour is the special case of the new design.

### 11.5 Integration with the existing modules

| Module | Change |
|---|---|
| M2, M3 | Unchanged; their outputs (approved rubric, claims, links, clean text) are the input of the supervisor |
| M4, M5 | The workers evaluate and verify the claims assigned to them; the existing section agents and verifiers are the default workers |
| M6 | Consumes validated evidence records as now; confidence must come from calibration against evaluation data, not from the model's own certainty |
| M7 | Receives unresolved claims as interview follow up questions |
| Platform | Runs through the job queue; one caller to the model at a time; a setting turns the extension off |

### 11.6 Worker result and examples

A result holds the claim identifier, a verdict (as in the current evidence model), the retrieved
source and its location, a calibrated confidence, the limitations and an interview follow up flag.

| Profession and claim | Worker and evidence | Limit stated in the result |
|---|---|---|
| Software engineer: experience with FastAPI | Repository worker inspects dependencies and source files through the GitHub API | Code presence does not prove authorship |
| Graphic designer or content creator | Visual worker uses portfolio screenshots and a vision model; public engagement gives context | Engagement is not proof of competence |
| Academic researcher: publications | Publication worker matches titles, dates and author identifiers in Crossref, OpenAlex and ORCID | A matching title with an unmatched author stays unverifiable |
| Environmental engineer: GIS or impact reports | Document worker inspects supplied reports and maps | Technical correctness needs expert review |

### 11.7 Security and fairness

CVs and web pages are untrusted data (see [m3-security.md](m3-security.md)). Read only tool
allowlists; URL and redirect validation with protection against requests to internal addresses;
isolated browser sessions; timeouts and call limits; candidate repository code is never executed.
Personal data is minimised, consent and platform restrictions are respected, and all candidates
for one role are checked against the same approved rubric. Browser access respects the
authentication and consent rules of each site.

### 11.8 Technology choices and rationale

| Layer | Choice |
|---|---|
| Orchestration and schemas | LangGraph with a custom agent factory and Pydantic |
| Model serving | Ollama with a tool capable Qwen model; planning and tool calling must be benchmarked first |
| Visual analysis | A self hosted vision language model (Qwen2.5-VL is one candidate) |
| Tools and retrieval | MCP Python SDK or FastMCP, HTTPX, Playwright MCP |
| Application and operations | The existing FastAPI service and database; Docker, structured logs, pytest |

**Decision.** LangGraph is the primary framework. **Rationale.** It supports a variable fan out of
workers (`Send`), explicit state, conditional routing and checkpoints, which match a bounded plan
that can be replanned. CrewAI is quick for prototypes but needs custom validation; Microsoft Agent
Framework and AutoGen give adaptive coordination at the price of more complexity and more model
calls; Pydantic AI has typed outputs and dynamic toolsets but leaves orchestration to custom
code; the OpenAI Agents SDK needs testing with a self hosted model; custom Python gives full control
but retries, state and tracing must be built. Two frameworks are not combined until a concrete need
arises. **Consequence for M2.** The bounded hybrid rubric generator (trace, time budget, monotonic
guard) is the first step in this direction and keeps its own limits.

### 11.9 Implementation sequence and roadmap

1. Define `AgentSpec` and `ExecutionPlan`.
2. Generate a plan from the approved rubric and claims and validate it against the registry.
3. Instantiate generic workers with their instructions and tools.
4. Dispatch the workers with LangGraph `Send`, run bounded tool loops and collect results.
5. Validate source references, aggregate, replan within limits or escalate.

| Phase | Provisional estimate | Deliverable |
|---|---|---|
| 1 | 2 to 3 days | `AgentSpec`, supervisor, generic worker factory, bounded execution |
| 2 | 3 to 5 days | Tool registry, GitHub and API integration, document reader, MCP client |
| 3 | 3 to 5 days | Browser fallback, isolation, retries and failure handling |
| 4 | 4 to 7 days | Vision language model and visual evidence collection |
| 5 | 5 to 10 days | Integration with the evidence records, unseen domain tests, benchmark |

The estimates depend on the reliability of the local model and on integration effort. The first
demonstration covers software engineering, graphic design and academic research, with
environmental engineering as an unseen domain.

### 11.10 Evaluation plan

Compare four designs: static predefined agents, one agent with all tools, dynamic selection among
predefined agents, and run time worker creation. Measure tool and worker selection accuracy,
verification precision and recall, evidence coverage, generalisation to an unseen domain, latency
and resource use, citation coverage and security failures. These supplement the baselines B0 to B3
of the [baseline verification](baseline-verification.md). The architecture is validated by a bounded
proof of concept before the tool catalogue grows.

### 11.11 Risks

| Risk | Handling |
|---|---|
| A 3B model plans or calls tools unreliably | Benchmark tool capable models first; keep the rule based checks as the fallback worker |
| Latency of many workers on a CPU | Serialise through the queue; limits on workers, calls and time; the extension can be switched off |
| Prompt injection through a web page | Treat pages as data; read only tools; the evidence validator checks sources; a person decides |
| Unreliable confidence | Calibrate against evaluation data before showing it |
| Scope | Proof of concept first; three domains and one unseen domain |
