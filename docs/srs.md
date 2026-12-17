# Software Requirements Specification

**CVere: Beyond Automation: Leveraging Agentic AI to Optimize Talent Acquisition Pipelines**

Final Year Design Project, Bachelor of Software Engineering, School of Electrical Engineering and
Computer Science (SEECS), National University of Sciences and Technology (NUST).

| | |
|---|---|
| Team | Muhammad Musab Abdullah, Abdul Manan, Abdul Rehman |
| Advisor | Dr. Syed Imran Ali |
| Co-advisor | Prof. Maajid Maqbool |
| Document | Software Requirements Specification (structure of ISO/IEC/IEEE 29148:2018) |
| Status | Baseline, brought up to date with the code on `main` on 15 December 2026 for the Mid Defense (version 1.1) |
| Related documents | [Software Design Specification](sds.md), [Test plan](test-plan.md), [Traceability matrix](traceability.md) |

## Contents

1. [Introduction](#1-introduction)
2. [Overall description](#2-overall-description)
3. [External interface requirements](#3-external-interface-requirements)
4. [Functional requirements](#4-functional-requirements)
5. [Non-functional requirements](#5-non-functional-requirements)
6. [Data requirements](#6-data-requirements)
7. [Verification](#7-verification)
8. [Change log](#8-change-log)

---

## 1. Introduction

### 1.1 Purpose

This document specifies the requirements of CVere, a hiring pipeline in which software agents
gather and check evidence about candidates and people make every decision. It states what the
system shall do, the quality it shall have and the constraints it operates under, in a form that
can be verified. It is written for the project team, the advisors and the evaluators, and it is
the reference for the design specification, the test plan and the traceability matrix.

The requirements were written from the implemented system. Each requirement names the module that
implements it, and [traceability.md](traceability.md) maps it to the source files and the
automated tests that verify it.

### 1.2 Scope

CVere covers the seven stages of a hiring pipeline:

| Stage | What happens | Modules |
|---|---|---|
| 1. Job posting | A recruiter writes a job; a local model drafts a weighted rubric that the recruiter edits and approves; the job is published on the careers site. | M1, M2 |
| 2. Application | A candidate applies with a PDF, Word or image CV; the CV is checked for unsafe content, then parsed into a structured profile with its links. | M1, M3 |
| 3. Screening | Claims are extracted from the profile, checked against the CV and against public sources, blinded, and scored against the rubric with citations. | M4, M5 |
| 4. Shortlisting | Candidates are ranked with uncertainty bands, tiers, tie groups and a suggested shortlist; the recruiter decides. | M6 |
| 5. Interview scheduling | Interview stages are planned; shortlisted candidates are invited and book a slot. | M7 |
| 6. Interview | Interviewers use a tailored interview kit and submit independent scorecards. | M7 |
| 7. Decision and offer | A decision packet combines CV and interview evidence; offers need a second person's approval; offers, feedback and human review requests are handled. | M8 |

Two modules apply to every stage: fairness monitoring (M9) and the recruiter workspace with login
and roles (M10). The Platform module, a background job queue, runs the slow work of M2 to M8
(parsing, rubric generation, verification, assessment, ranking, interview kits and offer expiry);
it has no hiring logic of its own, which is why it is a shared module and not a pipeline stage.

Out of scope: sending email or messages to candidates (the system produces the text and links that
a recruiter sends), integration with external applicant tracking systems, payroll and onboarding,
and any automatic rejection of a candidate.

The objective is to make screening faster and more consistent while keeping every decision with a
person, every score tied to cited evidence, and every candidate's data on infrastructure the
organisation controls.

### 1.3 Definitions, acronyms and abbreviations

| Term | Meaning |
|---|---|
| Agent | A component under `agents/` that performs one task (rubric generation, parsing, section scoring, verification, ranking, interview kit, decision packet). Agents never call each other; they read and write shared records. |
| Anchor | The description of what evidence earns a given level (1 to 5) on a rubric dimension. |
| Assessment | One run of the section agents over an application, producing a level per dimension. |
| Blinding | Removal of the candidate's name, contact details, personal fields, gender words and pronouns from text before it reaches the model. |
| Claim | A short factual statement extracted from the profile with a stable identifier, such as `exp-0` or `skill-python`. |
| Corroboration | The first verdict on a claim, from the CV alone. |
| Coverage | The share of rubric weight whose dimensions received a level. |
| Decision packet | The CV evidence and the interview evidence side by side, with combined levels, open issues and a rule based brief. |
| Dimension | One criterion of a rubric, with a key, a weight, a must-have flag, evidence sources and five anchors. |
| `fit_adjusted` | Coverage adjusted fit on a 0 to 100 scale, in which a dimension without a level counts as 0. |
| Four-eyes approval | The rule that an offer proposed by one person is approved by a different person with the admin role. |
| Impact ratio | A group's selection rate divided by the highest group's selection rate. |
| Kit | The set of interview questions for one candidate and one interview stage. |
| Level | An integer 1 to 5 on a dimension, or null for insufficient evidence. Null is never level 1. |
| Must-have gap | A must-have dimension with no level or level 1. A signal for the recruiter, never a rejection. |
| Snapshot | The stored ranking of a job's candidates at one moment. |
| Tier | One of `strong_match`, `possible_match`, `insufficient_evidence`, `unlikely_match`. |
| Verdict | One of `unchecked`, `supported`, `partly_supported`, `contradicted`, `unverifiable` for a claim. |
| API | Application Programming Interface |
| CSRF | Cross Site Request Forgery |
| ICS | iCalendar file format (RFC 5545) |
| LLM | Large Language Model |
| SSRF | Server Side Request Forgery |
| UTC | Coordinated Universal Time |

### 1.4 References

1. ISO/IEC/IEEE 29148:2018, Systems and software engineering: Life cycle processes, Requirements engineering.
2. IEEE 1016-2009, Standard for Information Technology, Systems Design, Software Design Descriptions.
3. IEEE 829-2008, Standard for Software and System Test Documentation.
4. RFC 5545, Internet Calendaring and Scheduling Core Object Specification (iCalendar).
5. [README.md](../README.md): installation, configuration and the behaviour of every module.
6. [docs/fairness.md](fairness.md): fairness monitoring, collected data and every formula.
7. [evaluation/README.md](../evaluation/README.md): evaluation method and measured results.
8. [agents/README.md](../agents/README.md): the agent packages.

### 1.5 Overview of this document

Section 2 describes the product, its users and its environment. Section 3 specifies the external
interfaces. Sections 4 and 5 give the functional and non-functional requirements, each with an
identifier, a statement and an acceptance criterion. Section 6 specifies the data requirements and
Section 7 explains how the requirements are verified.

---

## 2. Overall description

### 2.1 Product perspective

CVere is a self-contained web application. A FastAPI backend serves a REST API and runs background
workers; a React frontend provides the careers site, the candidate status page and the recruiter
workspace; a local model server (Ollama) provides language model inference on the same machine.
The only outside services the system contacts are the public sources used for credential
verification, and only when verification runs in `online` mode.

```mermaid
flowchart LR
    Candidate([Candidate]) -->|browser| FE[React frontend]
    Staff([Recruiter, interviewer, admin]) -->|browser| FE
    FE -->|REST, JSON, cookies| API[FastAPI backend]
    API --> DB[(SQLite or PostgreSQL)]
    API --> FS[(data/ folder: CVs, offers, caches)]
    API -->|HTTP, localhost| LLM[Ollama: local model]
    API -.->|online verification only| PUB[Public sources: GitHub API, Crossref, arXiv, links in the CV]
```

### 2.2 Product functions

The modules and their functions:

| Module | Name | Functions |
|---|---|---|
| M1 | Careers portal and job setup | Job lifecycle (draft, open, closed), public careers pages, application form, status link |
| M2 | Dynamic rubric generator | Posting receiver (text, PDF or Word, boilerplate removal, metadata), structured posting parser with a rule based fallback, rubric drafted by the model with optional per dimension synthesis, a bounded critic loop and a sparse posting gate (all off by default), validation, keyword fallback, fairness lint, a bounded generation trace, versioning and approval |
| M3 | CV parsing and link extraction | PDF, Word and image (OCR) input, upload safety checks, hidden text and prompt injection quarantine, layout-aware text and hyperlink extraction, Urdu and right-to-left reading order, a deterministic section and contact parser, career break detection, model structuring (clean text only) with chunking, grounding and fallback, link classification and blocking, and reconciliation with cited passages |
| M4 | Section agents and evidence based scoring | Claim extraction, corroboration, blinding, holistic, checklist and hybrid scoring, aggregation |
| M5 | Credential verification | Checks against GitHub, Crossref, arXiv and the links the candidate gave; merge with the CV verdicts |
| M6 | Ranking and shortlisting | Uncertainty bands, tiers, tie groups, weight sensitivity, explanations, suggested shortlist, decisions |
| M7 | Interviews | Interviewer assignment, interview plan, invitations, interview kits, slots, booking, calendar files, scorecards |
| M8 | Decision, offers and feedback | Decision packet, decisions with four-eyes offer approval, offer letters, candidate feedback, human review requests |
| M9 | Fairness monitoring | Voluntary self-identification, aggregate selection rate statistics, counterfactual checks |
| M10 | Recruiter workspace, login and roles | Authentication, sessions, user management, role based access, dashboard, board, candidate page, notes, activity log |
| Platform | Background job queue | Persistent queue with priorities, two worker lanes, retries, timeouts and restart recovery |

### 2.3 Stakeholders and user classes

| Class | Description | Access | Main needs |
|---|---|---|---|
| Candidate | A member of the public applying for a job. Has no account. | The careers site, and the status page through a secret status link. | Apply simply, know the status, book and change interviews, answer an offer, receive feedback, ask for a human review, control optional demographic answers. |
| Recruiter | Staff member who runs hiring for jobs. Role `recruiter`. | Jobs, rubrics, applications, ranking, shortlisting, interview plans and invitations, decisions (reject, hold, propose an offer), offers, feedback, notes, activity log. | See ranked, explained candidates; trust that scores rest on evidence; make and record decisions quickly. |
| Interviewer | Staff member who conducts interviews. Role `interviewer`. | Only jobs they are assigned to, and only candidates in the interview stages; never identities, the CV file, the ranking, the board or the activity log. | A kit tailored to the candidate, a structured scorecard, own availability and interviews. |
| Admin | Staff member responsible for the system. Role `admin`. | Everything a recruiter can do, plus user management, approval of offers proposed by others, unlocking scorecards, retrying failed jobs and the fairness report. | Control who can act, approve offers, monitor fairness. |

Other stakeholders: the hiring organisation (consistent, defensible hiring), the project advisors
and evaluators (verifiable claims about accuracy and fairness), and regulators (privacy of
candidate data, absence of automated decisions).

### 2.4 Operating environment

| Item | Requirement |
|---|---|
| Server operating system | Windows (PowerShell instructions in the README) or Linux (CI runs on Ubuntu). |
| Runtime | Python 3.11 or newer for the backend (CI uses 3.13); Node 20 or newer for the frontend (CI uses 22). |
| Model | A self-hosted model served by Ollama at `LLM_BASE_URL` (default `http://localhost:11434`), default model `qwen2.5:3b`. |
| Database | SQLite by default (`sqlite:///./cvere.db`); PostgreSQL 16 through `DATABASE_URL=postgresql+psycopg://...`. The schema is made only by Alembic migrations. |
| Network | The system works offline with `VERIFICATION_MODE=offline` or `off`: no function except online verification needs a network connection. With `online`, outbound HTTPS to `api.github.com`, `api.crossref.org`, `export.arxiv.org` and the links in the CV. |
| Client | A current desktop or mobile browser; layouts were checked at 360 px width. |
| Storage | `data/` for CVs, offer letters and caches; `models/` for model weights. Both excluded from version control. |

### 2.5 Design and implementation constraints

1. **No external AI service.** All language model inference runs on a model the organisation hosts.
   No candidate data is sent to a third party AI provider.
2. **Hardware.** The reference development machine has 8 GB of RAM (7.7 GB usable) and a small
   laptop GPU. This limits local work to roughly 3B parameter models; 7B and larger models need the
   laboratory GPU (issue #21).
3. **One model call at a time.** The model server receives at most one request at a time; slow
   work is queued.
4. **Schema by migrations only.** The server does not create or alter tables and refuses to start
   if the database is not at the newest revision.
5. **Enumerations as constrained strings.** Every enumerated column is a string with a check
   constraint, never a native database enum, so that SQLite and PostgreSQL behave alike.
6. **No email.** The system never sends email; it produces messages and links for staff to send.
7. **Candidate data in `data/`.** CVs, evaluation data and model weights are never committed to
   the repository.

### 2.6 Assumptions and dependencies

1. Ollama is installed and the model has been pulled (`ollama pull qwen2.5:3b`). When it is not
   reachable, every model based function falls back to a deterministic method (Section 5.7).
2. Candidates submit CVs as PDF or Word (.docx) files, or as a PNG or JPEG photograph. A PDF without a text layer, and any image, is read only when an OCR engine (Tesseract) is installed; otherwise the upload is refused with a request for a text based file. Older .doc and RTF files are not accepted.
3. Public sources (GitHub, Crossref, arXiv) keep their current public APIs. Without `GITHUB_TOKEN`
   GitHub allows 60 requests per hour.
4. Staff send the invitation, offer and status messages the system produces.
5. The labelled evaluation set was written by the project team (issue #18); measured accuracy
   figures are therefore optimistic and describe the behaviour of the pipeline on clearly different
   candidates, not on real applicants.
6. The first admin user is created from the command line (`python -m backend.app.cli create-user`).

---

## 3. External interface requirements

### 3.1 User interfaces

| Area | Routes | Users |
|---|---|---|
| Careers site | `/careers`, `/careers/:jobId`, `/careers/:jobId/apply`, `/application/submitted` | Candidates |
| Status page | `/status/:token`: progress, interview booking, offer, feedback, human review, optional self-identification | Candidates |
| Sign in | `/login`, `/change-password` | Staff |
| Workspace | `/recruiter` (dashboard), `/recruiter/jobs`, `/recruiter/jobs/new`, `/recruiter/jobs/:jobId` (tabs: job and rubric, applications, ranking, interviews), `/recruiter/jobs/:jobId/board`, `/recruiter/applications/:id` (tabs: overview, assessment, verification, CV, interviews, notes, timeline), `/recruiter/interviews`, `/recruiter/interviews/:bookingId`, `/recruiter/activity` | Staff, by role |
| Administration | `/recruiter/users`, `/recruiter/fairness` | Admins |

General user interface rules: candidate names are hidden in the ranking and on the candidate page
until a recruiter asks to show them; every form error is linked to its field; drag and drop on the
board has a keyboard reachable "Move to..." menu; times are shown with the time zone named.

### 3.2 Software interfaces: REST API

The backend exposes 114 operations under `/api`. All bodies are JSON except the CV upload
(multipart form), the CV and offer letters (PDF), calendar files (ICS) and the activity export
(CSV). Everything under `/api` requires a session except `/api/public/*`, `/api/health`,
`POST /api/auth/login` and `POST /api/jobs/{id}/applications`. Long running work returns
`202 Accepted` with a queue position. Invalid state changes return `409 Conflict`; validation
errors return `422`; missing sessions return `401`; insufficient roles return `403`.

| Group | Representative operations | Roles |
|---|---|---|
| Health | `GET /api/health` | Public |
| Authentication | `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `POST /api/auth/change-password` | Public (login), any user |
| Users | `GET/POST /api/users`, `PUT /api/users/{id}/role`, `POST /api/users/{id}/deactivate`, `.../reactivate`, `.../reset-password` | Admin |
| Public careers and status | `GET /api/public/jobs`, `GET /api/public/jobs/{id}`, `GET /api/public/applications/status/{token}` and its `slots`, `bookings`, `offer`, `review` and `demographics` sub-resources | Public (with token) |
| Jobs | `GET/POST /api/jobs`, `GET/PUT /api/jobs/{id}`, `POST /api/jobs/{id}/publish`, `POST /api/jobs/{id}/close` | Staff (interviewers read assigned jobs) |
| Rubrics | `POST /api/jobs/{id}/rubric/generate`, `GET /api/jobs/{id}/rubric`, `GET /api/jobs/{id}/rubrics`, `PUT /api/rubrics/{id}`, `POST /api/rubrics/{id}/approve`, `POST /api/rubrics/{id}/revise` | Recruiter, admin |
| Applications | `POST /api/jobs/{id}/applications` (public), `GET /api/jobs/{id}/applications`, `GET /api/applications/{id}`, `.../reparse`, `.../assess`, `.../assessment`, `.../verify`, `.../verification`, `.../identity`, `.../cv`, `.../timeline` | Staff, by role |
| Ranking and shortlisting | `GET /api/jobs/{id}/ranking`, `POST /api/jobs/{id}/ranking/refresh`, `GET /api/jobs/{id}/compare`, `POST /api/applications/{id}/shortlist`, `.../reject`, `.../undo`, `.../undo-reject`, `POST /api/jobs/{id}/shortlist/bulk` | Recruiter, admin |
| Interviews | `/api/jobs/{id}/interviewers`, `/api/jobs/{id}/interview-stages`, `/api/interview-stages/{id}`, `POST /api/applications/{id}/interview-invitations`, `/api/interview-kits/{id}`, `/api/interview-slots`, `/api/interview-bookings/{id}` with `cancel`, `reschedule`, `ics`, `scorecard`, `scorecards`; `GET /api/my-interviews`; `POST /api/scorecards/{id}/unlock` | Staff, by role |
| Decisions and offers | `GET /api/applications/{id}/decision-packet`, `POST /api/applications/{id}/decisions`, `GET /api/decisions/pending`, `POST /api/decisions/{id}/approve`, `.../return`, `/api/applications/{id}/offer` and `offer/preview`, `/api/offers/{id}/letter`, `.../withdraw`, `/api/applications/{id}/feedback`, `/api/review-requests` | Recruiter, admin (approval admin only) |
| Workspace | `GET /api/dashboard`, `GET /api/jobs/{id}/board`, `/api/applications/{id}/notes`, `GET /api/activity`, `GET /api/activity/export.csv` | Staff, by role |
| Queue | `GET /api/jobs/queue`, `POST /api/jobs/queue/{id}/retry` | Recruiter (retry admin only) |
| Fairness | `GET /api/fairness/jobs/{job_id}`, `GET /api/fairness/summary` | Admin |

The complete, current list with request and response schemas is generated by the server at
`/docs` (OpenAPI). The permission of every operation for every role is fixed in
`backend/tests/test_route_protection.py`.

### 3.3 Software interfaces: model server

The backend calls the Ollama HTTP API at `LLM_BASE_URL` with the model `LLM_MODEL`, a system
prompt, a user prompt and a temperature (0.2 for rubrics, 0.1 for section agents), asks for JSON,
limits answers to `LLM_MAX_TOKENS` (1500) and retries a server error (5xx) `LLM_SERVER_RETRIES`
(2) times. Every answer is validated against a schema before use.

### 3.4 Software interfaces: public verification sources

| Source | Use |
|---|---|
| `api.github.com` | Profile, repositories, contributors, languages and dependency files of the GitHub account and repositories the candidate linked. The optional token is sent here only. |
| `api.crossref.org` | Title and authors of a DOI the candidate listed. |
| `export.arxiv.org` | Title and authors of an arXiv identifier the candidate listed. |
| Links in the CV or form | Liveness and content of portfolio, project and certificate pages. LinkedIn is never fetched. |

### 3.5 Communications interfaces

HTTP between the browser and the backend (HTTPS in deployment); the session cookie is `Secure`
except on localhost. HTTPS from the backend to the public sources, with at most 2 redirects, a 10
second timeout, a 1 MB response limit and the user agent `CVere-Verifier/0.1`.

---

## 4. Functional requirements

Each requirement has an identifier, the module that implements it, a statement and an acceptance
criterion. "The system shall" denotes a mandatory requirement. Requirements are grouped by
pipeline stage; cross-cutting requirements follow the seven stages.

Each requirement also has a status:

- **Implemented**: the behaviour works in the Mid Defense system. Where the requirement is an agent
  task, the agent uses the local model; deterministic code is used only where the requirement
  itself is deterministic (storage, roles, scheduling, statistics, security checks, guardrails).
- **Partial (rule-based)**: a working rule-based or formula-based baseline exists and is tested, but
  the LLM-driven version that the project aims for is not built. These requirements are **not
  counted as complete**. They are credential verification (M5, FR-24 to FR-29), the scoring and
  ranking steps of M6 (FR-30 to FR-35), and the rule-based parts of M4 (claim extraction FR-14,
  the CV-only verdict table FR-15 and the hybrid evidence features FR-20). The LLM-driven
  versions are built in FYDP-II, largely through the dynamic agent orchestration of Section 4.11.
- **Planned**: specified, not built (FR-89 to FR-96).

At the Mid Defense, 73 of the 96 functional requirements are implemented, 15 are partial and 8 are
planned.

### 4.1 Stage 1: Job posting (M1, M2)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-01 | M1 | The system shall let a recruiter create a job with a title, description, department, location, employment type, closing date and shortlist target, stored as a draft. | A created job has status `draft`, keeps every field, and has a shortlist target of 5 when none is given; a target outside the allowed range is refused with 422. | Implemented |
| FR-02 | M1 | The system shall publish a job only when it has an approved rubric, and shall support closing a job and editing a draft job. | Publishing a job without an approved rubric returns 409; after approval it returns 200 and the status is `open`; closing sets `closed`; the edit rules of draft, open and closed jobs hold. | Implemented |
| FR-03 | M1 | The careers site shall list open jobs newest first and show a job's assessment criteria (name, description, required flag) without weights or anchors. | `GET /api/public/jobs` returns only open jobs, newest first; `GET /api/public/jobs/{id}` contains no `weight` and no `anchors`. | Implemented |
| FR-04 | M2 | The system shall generate a rubric from the posting with the local model, containing 3 to 8 distinct dimensions, each with a snake_case key, a weight, a must-have flag, at least one evidence source and exactly five anchors (levels 1 to 5), with weights normalised to a total of 1.0. | A model answer with fewer than 3 or more than 8 distinct dimensions, or anchors other than levels 1 to 5, fails validation; duplicate keys and names are removed; keys are normalised; weights sum to 1.0 at 3 decimals with the last dimension absorbing rounding. | Implemented |
| FR-05 | M2 | The system shall retry rubric generation up to 3 times with the validation errors fed back, and shall fall back to a keyword based rubric when the model is unavailable or keeps failing. | Three invalid answers produce a rubric with source `fallback` and the warning "Generated by fallback; review carefully"; an unreachable model produces a fallback rubric; a failed generation is stored as `failed` and can be generated again. | Implemented |
| FR-06 | M2 | The system shall lint the rubric and the posting for protected attributes, pedigree proxies, a weight above 0.4 and more than 3 must-have dimensions, and shall show the findings as warnings without blocking. | Each protected term in any field, each pedigree proxy and each weight or must-have violation produces a warning; posting findings carry the `posting:` prefix; approval is still possible. | Implemented |
| FR-07 | M2 | The system shall keep rubric versions: an approved version never changes, editing it creates a new draft version, and scoring uses the highest approved version. | `PUT` on an approved rubric is refused; `revise` returns 201 with version n+1 as a draft; the job's current rubric is the highest approved version; the editor is read only for an approved rubric. | Implemented |
| FR-84 | M2 | The system shall accept a posting as typed text, a PDF or a Word file, remove boilerplate (company introductions, equal opportunity and benefits text), split it into sections and read the title, seniority, years of experience, degree and certifications from it. | A Word or PDF posting is read like text; boilerplate is removed while the duties and requirements are kept; each metadata field is found by its patterns; a posting without a clear section header is still segmented. | Implemented |
| FR-85 | M2 | The system shall extract the requirements of the posting into a structured form with the local model, validate it against a schema, check that every extracted item is supported by the posting, retry on an invalid or unfaithful answer, and fall back to a rule based extractor with exact character spans when the model is unreachable or keeps failing. | A fenced or trailing comma answer is repaired; an inverted experience range, an out of bounds span or an empty extraction from a substantive posting is rejected; a hallucinated item fails the faithfulness check; after the retries or with no server the rule based extractor runs and its spans match the raw text. | Implemented |
| FR-86 | M2 | The system shall offer, behind settings that are off by default, per dimension synthesis (`RUBRIC_MODE=per_dimension`) and a critic loop (`RUBRIC_CRITIC_ENABLED`) that is bounded by `RUBRIC_CRITIC_MAX_ITERS` (default 2) and a generation time budget (`RUBRIC_GEN_TIME_BUDGET_S`, default 300 s), never accepts a revision that scores worse, and leaves unflagged dimensions unchanged. | With the defaults the output equals the single call mode; per dimension mode retries and falls back one dimension at a time and falls back as a whole when the skeleton fails; the critic stops at its iteration or time limit, returns the draft unchanged when it fails, and rejects a worse revision; a revision still obeys the soft skill and must-have limits and the seven field dimension schema. | Implemented |
| FR-87 | M2 | The system shall, when `RUBRIC_SPARSE_GATE_ENABLED` is on, detect a posting too vague to support a reliable rubric and show clarification requests to the recruiter as warnings that do not block approval. | A vague posting produces the warnings and an `is_sparse_posting` record; a rich posting produces none; with the gate off nothing is added; the rubric can still be approved. | Implemented |
| FR-88 | M2 | The system shall record, for every generated rubric, a bounded trace of the pipeline steps in the audit log (`rubric_generated`), with at most 64 entries and no text of the posting. | The audit entry holds the source (`llm` or `fallback`), the sparse flag, the clarification count and the trace; the trace has no more than 64 entries across modes and contains none of the posting text. | Implemented |

### 4.2 Stage 2: Application (M1, M3)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-08 | M1 | The application form shall require a full name, a valid email, a CV of at most 5 MB as a PDF, a Word (.docx) file or a PNG or JPEG image, and consent, and shall accept a phone number and optional LinkedIn, GitHub and portfolio links. The consent time and version (`v4`) shall be stored. | Missing consent or invalid fields return 422; a file over 5 MB, or one that is none of the accepted types (the type is read from the bytes, never from the name), returns 400; the stored application has `consent_given`, `consent_at` and `consent_version = v4`; the form shows each error next to its field. | Implemented |
| FR-09 | M1 | The system shall refuse an application to a job that is not open or is past its closing date, and a second application with the same email (case insensitive) to the same job. | Both cases return 409 and store nothing. | Implemented |
| FR-10 | M1 | The system shall return a status token once at application time, store only its SHA-256 hash, and show the candidate only candidate safe fields through the token. | The response carries a reference and a token; the database holds only the hash; the status response contains no scores, ranks, notes or internal fields. | Implemented |
| FR-11 | M3 | The system shall extract text and hyperlink annotations from a PDF or Word CV and, for a PDF without a text layer, read the page images with OCR when an OCR engine is installed and refuse the file otherwise. | Text and annotation links are extracted from a generated PDF and from a Word file; an empty or scanned PDF returns 422 without OCR, and with OCR it is read and its parse quality records that OCR ran. Text is read in layout order: two columns are read column by column, repeated page headers and footers are removed, hyphenated line breaks are joined, and every line keeps its page. | Implemented |
| FR-12 | M3 | The system shall find, normalise, classify and deduplicate links in the CV and merge the links typed into the form, keeping the source of each link. | Links are classified (code repository, portfolio, publication, certificate, LinkedIn, other) and deduplicated; form links are merged with source `form` and CV links keep source `cv`. Each link keeps its label, annotation anchor and page when known. Credential identifiers are found and attached to the certificate or publication they belong to. | Implemented |
| FR-13 | M3 | The system shall structure the CV text into a profile with the local model, retry an invalid answer, fall back to a rule based parser, and never lose an application because parsing failed. | A valid answer after a retry is used; repeated failures use the fallback; an unreachable model leaves the application `partial`; an unreadable PDF leaves it `failed` with the error; `reparse` reruns failed and partial parses only. The model reads only the cleaned text (FR-78, FR-79). A CV longer than one prompt is read in overlapping chunks, a model value not found in the CV text is removed, sections the model left empty are filled from the rule-based parser, and the stored `parse_quality` says which path ran and what was removed. | Implemented |
| FR-76 | M1, M3 | The system shall accept a Word (.docx) CV and a PNG or JPEG photograph of a CV. A Word file shall be read like a PDF and offered for download; an image shall be re-encoded without its metadata into a one page PDF and read by OCR, and shall be refused with a clear message when no OCR engine is installed. | A generated Word CV is accepted, parsed and downloadable; text and links come out as for a PDF; an image above 40 million pixels or 4000 px on a side is reduced or refused; without OCR an image returns 422 and stores nothing; a legacy .doc, a random zip or any other type returns 400. | Implemented |
| FR-77 | M1, M3 | The system shall check every uploaded file before it is stored or parsed and refuse a PDF with active content (scripts, launch actions, embedded files), a Word file with macros, a remote template or a zip bomb, and a PDF over the page limit. | Each crafted file returns an error and nothing is stored; a plain PDF, a PDF that only contains the word "javascript" in its text, and a PDF with a link to a website pass; the stored file has a random name and private permissions. | Implemented |
| FR-78 | M3 | The system shall find text a human reader cannot see (tiny, off page, near background colour, zero opacity, invisible render mode, painted over by a later shape) by comparing each rendered page with and without its text layer, shall remove it from the text the model reads, and shall keep it, flagged, in a separate quarantine for the recruiter. | Strongly hidden text is removed and flagged high; weakly hidden text without instructions is kept and flagged low; designed text that is visible, white text on a dark box, a main column beside a white sidebar and an OCR text layer over a scan are never treated as hidden; the check can be switched off; the model prompt contains none of the quarantined text. | Implemented |
| FR-79 | M3 | The system shall detect instructions to the screening system written in the CV (control tokens, "do not reject", requests to rate a candidate highly, role labels, zero width splitting, homoglyphs, reworded and Urdu script variants), replace the strongest in the model text, flag the others and never act on them. | Tier A instructions are replaced and flagged high; tier B instructions are kept with a medium flag; a quotation downgrades tier A to B; ordinary CV prose about hiring or AI is not flagged; reworded and Urdu injections are caught; flags are not part of the profile and are ignored when claims are extracted. | Implemented |
| FR-80 | M3 | The system shall classify each link by its safety, block links with an unsafe scheme, a private or encoded IP address or embedded credentials, flag shortened, punycode and mismatched links, never attach a blocked link to a project or fetch it, and pass no fetched content to the model. | Blocked schemes, decimal private IPs and `user:pass@` links are blocked; shortener, punycode and anchor mismatch links pass with a flag; a written link to a private host is kept, blocked and flagged; phone and email links are not treated as malicious. | Implemented |
| FR-81 | M3 | The system shall record a career break stated in the CV, or a gap of six months or more between roles, as a break and not as a job or claim, and shall not pass its reason to the scoring agents. | A stated break is kept apart from jobs; an unstated gap is inferred from the dates; shorter gaps and overlaps are not breaks; a break the model listed as a job is moved out; normalising twice adds none; the reason never reaches the agents. | Implemented |
| FR-82 | M3 | The system shall read a CV written in Urdu or containing right to left lines: words in reading order, presentation forms folded, Urdu headings and date words recognised. | An Urdu CV is split section by section; a right to left line in drawing order is put in reading order; an Urdu PDF is extracted in reading order. | Implemented |
| FR-83 | M3, M10 | The system shall tie every parsed entry to the passage of the CV it came from, drop a cited passage that does not match its entry, and let staff open the passages ("Show in CV") with every view recorded in the audit log. | A span that points at its entry is kept and one that points elsewhere is dropped; an older profile without clean text keeps its span unchecked; `GET /api/applications/{id}/cv/passages` is served to staff only and writes `cv_viewed`. | Implemented |

### 4.3 Stage 3: Screening (M4, M5)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-14 | M4 | The system shall turn a parsed profile into claims, one per education, experience, project, skill, certification, publication and link entry, each with a stable identifier, section, source and text. | The same profile always gives the same claim identifiers; every part of the profile is covered; claims carry references to related link claims. | Partial (rule-based) |
| FR-15 | M4 | The system shall give each claim a first verdict from the CV alone by one rule table: a skill mentioned in an experience or project is `supported`, otherwise `unverifiable`; dated entries stay `unverifiable` until checked; a project, certification or publication with a link is `partly_supported`. | The verdicts of a test profile follow the table; no CV only rule produces `contradicted`. | Partial (rule-based) |
| FR-16 | M4 | The system shall blind every text sent to the model: the name is replaced by "the candidate", and email, phone, address, date of birth, photo references, gender words, pronouns, nationality, marital status and religion are removed. Institution names are kept. | No prompt in an end to end assessment contains the candidate's name, email or phone; feminine and masculine pronouns blind to the same text; institution names survive blinding. | Implemented |
| FR-17 | M4 | The system shall score in one of three modes selected by `ASSESSMENT_MODE` (`holistic`, `checklist`, `hybrid`; default `hybrid`) and record the mode on each assessment. | The setting defaults to `hybrid` and refuses unknown values; an assessment stores the mode used; an unknown mode passed to the agents raises an error. | Implemented |
| FR-18 | M4 | Every level shall cite at least one claim of the same application; a level whose citations are unknown or removed shall become null ("insufficient evidence"), which is distinct from level 1. Unknown dimensions and claim identifiers in a model answer shall be dropped. | A level without a remaining valid citation is stored as null; the user interface shows null as "Insufficient evidence"; unknown dimensions and identifiers do not appear in the result. | Implemented |
| FR-19 | M4 | In checklist mode the system shall ask, for each anchor level 2 to 5, whether the evidence shows it, and derive the level by rule: null if no claim mentions the dimension, 1 if mentioned but level 2 not shown, otherwise the highest level L such that every level from 2 to L is met with a valid citation. | The rule gives the expected level for climbs, gaps and missing citations, and null when no relevant claim exists whatever the model answers. | Implemented |
| FR-20 | M4 | In hybrid mode the system shall compute evidence features (months in jobs, projects, substantial projects, courses, sections) and move the checklist level at most one step toward the feature level when the two are 2 or more apart; in checklist and hybrid modes a dimension cited only by skills list entries shall be capped at level 2, after the hybrid adjustment. | The hybrid rule table holds; agreement adds 0.1 confidence; the skill only cap applies after the adjustment and not in holistic mode. | Partial (rule-based) |
| FR-21 | M4 | The system shall aggregate the section results per dimension: the highest level backed by a claim that is not contradicted; at most level 2 when only contradicted claims back it; confidence from the cited claims; a must-have gap flag for a must-have dimension with null or level 1; and the overall fit, coverage and `fit_adjusted`. | The aggregation tests give the expected level, confidence, flags, `overall_fit`, `coverage` and `fit_adjusted = sum(weight x level, null as 0) / total weight / 5 x 100`. | Implemented |
| FR-22 | M4 | When the model is unreachable or gives two invalid answers, the system shall score the section with a keyword fallback whose confidence is at most 0.4 and which is marked `fallback`. | With an unreachable model the assessment completes with fallback levels marked as such and confidence at most 0.4. | Implemented |
| FR-23 | M4 | The system shall start an assessment automatically after a parse when the job has an approved rubric, allow a re-assessment, refuse a second assessment while one runs, and move the application to `screened` when it finishes. | An assessment starts after the parse; `POST .../assess` returns 409 without a parsed profile, without an approved rubric or while one runs; a re-assessment replaces the result and is audited; the stage becomes `screened` and the candidate sees "Under review". | Implemented |
| FR-24 | M5 | The system shall run verification in the mode set by `VERIFICATION_MODE`: `off` checks nothing, `offline` runs only checks that need no network, `online` runs every check; the mode used shall be recorded. | `off` makes no request and records `skipped`; `offline` runs only the date and LinkedIn checks; `online` runs every verifier in order. | Partial (rule-based) |
| FR-25 | M5 | The system shall check claims with these verifiers: GitHub profile, GitHub repository (ownership or contribution), skill from code, link liveness, certificate page, publication (Crossref, arXiv) and date consistency, and shall report LinkedIn links as `unverifiable` without fetching them. | Each verifier gives the expected verdict on recorded responses: supported for an own repository with commits, a matching DOI title and surname, a certificate page naming the candidate; contradicted only for a DOI of a different work, a certificate naming someone else, or impossible dates. | Partial (rule-based) |
| FR-26 | M5 | A failed, blocked, rate limited, private or unreachable check shall give `unverifiable` with the reason, never `contradicted`. A repository whose complete contributor list lacks the candidate shall give `unverifiable` with the `ownership_check` flag, which changes no level. | Every failure path gives `unverifiable`; the ownership case gives the flag "Check with candidate" and the dimension levels are unchanged. | Partial (rule-based) |
| FR-27 | M5 | The system shall merge verifier results with the CV verdict by the documented table: external `supported` beats the internal verdict, external `contradicted` beats everything, external `partly_supported` lifts only weaker verdicts, external `unverifiable` changes nothing; every source shall stay on record. | Each cell of the merge table is reproduced by a test; `verified_by` lists `cv_internal` and every verifier that ran. | Partial (rule-based) |
| FR-28 | M5 | A claim supported by an outside source shall count for a confidence of at least 0.8, and the unverifiable penalty of 0.2 shall apply only to claims still unverifiable after verification. | The computed dimension confidence follows both rules; an offline support does not count as external. | Partial (rule-based) |
| FR-29 | M5 | Verification shall run between parsing and assessment and feed its results into it; a verification that fails shall still lead to the assessment; `POST .../verify` shall rerun verification and then the assessment, and return 409 while either runs. | The order parse, verify, assess, rank is observed; a failed verification is followed by an assessment; the endpoint returns 409 while running and 404 for an unknown application. | Partial (rule-based) |

### 4.4 Stage 4: Shortlisting (M6)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-30 | M6 | The system shall compute an uncertainty band [low, high] around `fit_adjusted`: a level with confidence 0.5 or more counts as itself, a level with lower or missing confidence as plus or minus 1, a null dimension as 0 to 2, clamped to 0 to 100. | A confident candidate's band is a point; low confidence widens by one level each way; a null dimension ranges from 0 to 2; the band always contains `fit_adjusted`. | Partial (rule-based) |
| FR-31 | M6 | The system shall assign tiers (coverage below 0.5 gives `insufficient_evidence`; low 65 or more without a must-have gap gives `strong_match`; high 50 or more gives `possible_match`; otherwise `unlikely_match`) and order candidates by tier, `fit_adjusted`, coverage and application id. | The tier rules and the order hold on constructed inputs; the order is deterministic. | Partial (rule-based) |
| FR-32 | M6 | The system shall mark adjacent candidates in the same tier whose bands overlap as one tie group, and the user interface shall show them as tied with their rank range. | Overlapping neighbours share a tie group id; a chain of overlaps forms one group; different tiers never tie. | Partial (rule-based) |
| FR-33 | M6 | The system shall recompute the ranking 50 times with every weight multiplied by a random factor in [0.85, 1.15] (fixed seed) and label each candidate `stable` (rank spread at most 1), `moderate` (at most 3) or `sensitive`. | The result is repeatable for the same input; the stability range contains the baseline rank; the label matches the spread. | Partial (rule-based) |
| FR-34 | M6 | The system shall explain each candidate's position: the top contributing dimensions (weight times level), the dimensions that separate them from the candidate above, must-have gaps, contradicted claims and ownership checks. | The explanation lists contributors, separating dimensions and flags as computed by hand for test inputs. | Partial (rule-based) |
| FR-35 | M6 | The system shall suggest a shortlist of every strong match plus possible matches without a must-have gap up to the job's shortlist target; a candidate with a must-have gap shall never be suggested automatically, and possible matches with a gap shall fill only a shortfall in a separate "Consider, with gaps" group with the gap named. | Strong matches are all suggested even beyond the target; gap candidates are never suggested; they appear in the separate group only when the target is not met; unlikely and insufficient candidates are never suggested; a contradicted claim is given as a reason to check. | Partial (rule-based) |
| FR-36 | M6 | The system shall store the ranking as a snapshot, refresh it when an assessment completes and on request, and keep the history with the latest as current. | Refresh after assessment stores a new snapshot; history is kept; the refresh is audited with the snapshot id; a failed assessment triggers no refresh. | Implemented |
| FR-37 | M6 | The system shall let a recruiter shortlist or reject a screened candidate and undo either, require a reason of at least 10 characters when shortlisting a candidate who was not suggested, rejecting one who was, or undoing a rejection, store each decision with the snapshot it was made on and audit it; bulk decisions shall be all or nothing. | Allowed moves are `screened` to `shortlisted` or `rejected` and back; any other move returns 409 and changes nothing; missing reasons return 422; decisions carry the snapshot id; a bulk request with one invalid item changes nothing. | Implemented |
| FR-38 | M6 | The ranking and the candidate page shall hide names until a recruiter asks to reveal them, and every reveal shall be audited. The system shall compare 2 to 4 candidates of one job side by side. | The ranking contains blinded labels; a reveal returns names and writes an audit entry; compare accepts 2 to 4 distinct ids of the same job and refuses others. | Implemented |

### 4.5 Stage 5: Interview scheduling (M7)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-39 | M7 | A recruiter shall assign interviewers to a job and define an interview plan of ordered stages, each with a duration of 15 to 180 minutes, at least one rubric dimension and at least one assigned interviewer. | Durations 15 and 180 are accepted and values outside are refused; a stage without a dimension or interviewer, with an unknown dimension or an unassigned interviewer is refused; an interviewer on a stage cannot be removed from the job; assignments are audited. | Implemented |
| FR-40 | M7 | A recruiter shall invite only shortlisted candidates to a stage; the invitation shall start the interview kit job and return an invitation message with a status link; a new message shall replace the previous link. | Inviting a candidate who is not shortlisted returns 409; an invitation creates a kit job and a message whose link opens the status page; after a new message the previous link no longer works. | Implemented |
| FR-41 | M7 | Interviewers on a stage shall publish availability slots entered in a time zone (default Asia/Karachi) and stored in UTC; a slot shall be at least the stage duration and at most 8 hours, start in the future and not overlap the same interviewer's slots; a window may be split into slots of the stage length. | A slot entered in Karachi time is stored in UTC; the slot rules are enforced; a window splits into back to back slots; only interviewers on the stage publish, and only their own slots. | Implemented |
| FR-42 | M7 | An invited candidate shall book one open slot of the stage from 12 hours to 14 days ahead, shown in the browser's time zone; booking shall be atomic so that two candidates cannot hold one slot. | Of two simultaneous bookings of one slot exactly one succeeds and the other gets 409 "That slot was just taken"; the stage becomes `interview_scheduled`; the slot is hidden from others. | Implemented |
| FR-43 | M7 | The candidate shall reschedule once and cancel, each up to 12 hours before the start; staff shall cancel or reschedule at any time with a reason of at least 10 characters; booking rows shall never be deleted and every change shall be audited. | A second candidate reschedule and any change within 12 hours are refused; staff changes need the reason; cancelling every booking returns the stage to `shortlisted`; audit entries exist for each change. | Implemented |
| FR-44 | M7 | The system shall provide an ICS file per booked interview for the candidate and for the interviewers, with a UID stable per invitation and a SEQUENCE that increases on each reschedule, times in UTC, and no candidate name or contact details. | Both files parse back as valid calendars; after a reschedule the UID is unchanged and SEQUENCE has increased; long text is folded and escaped. | Implemented |

### 4.6 Stage 6: Interview (M7)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-45 | M7 | The system shall generate an interview kit per candidate and stage from blinded input (dimensions with anchors, gaps, claims to check, supporting claims), with 2 or 3 questions per dimension, each with a purpose (`verify a claim`, `probe depth`, `fill a gap`), a target claim and a strong answer; it shall remove unknown dimensions and claims, drop questions that name protected attributes or reveal a level or score, and fall back to templates without the model. | The prompt contains no identity and no level; protected or score revealing questions are dropped and noted; more than 3 questions are cut; a dimension with fewer than 2 is topped up; without the model the template kit is used. | Implemented |
| FR-46 | M7 | Regenerating a kit (recruiters) or editing it (recruiters and the interviewers on the stage) shall add a version and keep the old ones; a kit shall be marked out of date after a re-assessment or re-verification. | Versions increase and earlier ones remain readable; an interviewer not on the stage cannot see the kit; the stale flag is shown on the interview page. | Implemented |
| FR-47 | M7 | Every interviewer on the panel of a booked interview shall fill in one scorecard: per dimension of the stage a level 1 to 5 or "not assessed" with notes, an overall recommendation (`strong_no`, `no`, `yes`, `strong_yes`) and a summary; drafts save automatically; submission locks the scorecard and records the kit version; only an admin can unlock it, with a reason of at least 10 characters. | Levels outside 1 to 5 and dimensions outside the stage are refused; only the panel can write; a submitted scorecard cannot be changed; the kit version is stored; an unlock needs the admin role and the reason, and is audited. | Implemented |
| FR-48 | M7 | An interviewer shall not read the other scorecards of an interview before submitting their own; recruiters and admins shall read only submitted scorecards. | The request returns 403 before submission and succeeds after; drafts never appear to recruiters. | Implemented |
| FR-49 | M7 | On submission the system shall check the notes and summary against the fairness word lists, show any match and record the warning, without blocking submission. | A scorecard with a protected term is submitted with the warning stored and audited; a revised scorecard submits without a warning. | Implemented |
| FR-50 | M7 | The system shall show interview results per dimension: the CV level, each interviewer's level, the mean, "interviewers disagree" when two levels are 2 or more apart, the recommendations and who has not submitted; the stage shall become `interviewed` when every interviewer of every invited stage has submitted. | Results match the scorecards; a spread of 2 is flagged; missing submitters are listed; the stage changes only after the last scorecard. | Implemented |
| FR-51 | M7 | "My interviews" shall list the interviews the user sits on (today first, then upcoming, then past), and the interview page shall show the candidate's reference, the kit, the anchors and the scorecard form, never the identity. | The list order holds; the interview page contains no name or email. | Implemented |

### 4.7 Stage 7: Decision and offer (M8)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-52 | M8 | The system shall build a decision packet for an interviewed candidate with, per dimension, the CV level, each interviewer's level, their mean and a combined level `round(0.6 x interview mean + 0.4 x CV level, 1)` (the CV level alone without interview levels, the interview mean alone without a CV level), and `combined_fit` computed with the `fit_adjusted` formula over the combined levels. | The combined levels and `combined_fit` match hand computation; the weights are shown in the packet; the packet is refused for a candidate who has not been interviewed. | Implemented |
| FR-53 | M8 | The packet shall list open issues (unresolved must-have gap, contradicted or ownership claims not addressed by a kit question and a scorecard note, interviewers 2 or more levels apart, bias check warnings), the count of each recommendation and a brief built by rule with three strengths and the concerns, each line naming its source. | A must-have gap is open until an interview level of 3 or more; a claim counts as addressed only with both a question and a note; the brief is deterministic and every line has `refs`. | Implemented |
| FR-54 | M8 | A recruiter or admin shall record a decision (reject, hold, offer) with a reason of at least 20 characters; reject and hold shall be final at once; all stage moves shall go through one table of allowed moves and any other move shall return 409. | The allowed moves are exactly the ten listed in `MOVES`; a decision on a candidate who is not interviewed returns 409; a short reason or an unknown outcome returns 422; a hold can be released. | Implemented |
| FR-55 | M8 | An offer shall wait in `decision_pending` until an admin who is not the proposer approves it (`offered`) or returns it with a note of at least 10 characters (`interviewed`). | The proposer, even as admin, cannot approve their own offer; the approval endpoints are admin only; a return without a note is refused. | Implemented |
| FR-56 | M8 | A decision against the majority of the interviewers' recommendations (an offer when most said no, a rejection when most said yes) shall need a confirmation and a reason that mentions the panel, and shall be flagged in the audit log and on the dashboard. | Without confirmation or panel wording the request is refused; a hold or a split panel is never against the panel; the dashboard lists such decisions. | Implemented |
| FR-57 | M8 | After approval a recruiter shall preview and send an offer letter as a PDF with embedded Unicode fonts; the candidate shall accept or decline on the status page; an offer past its deadline shall expire when read and in a daily job; a recruiter shall withdraw an unanswered offer with a reason. | A preview stores nothing; sending is refused before approval; accepting gives `hired`, declining gives `offer_declined`; an expired offer cannot be answered; Urdu and accented Latin text are embedded; the letter is served only with a valid token. | Implemented |
| FR-58 | M8 | After a final rejection following the interviews a recruiter shall prepare feedback of two strengths and two development areas phrased from the rubric anchors, linted for scores, ranks, names and protected terms, edit it and approve it; the candidate shall see it only once approved. | Feedback is refused before such a rejection; the text has no score, rank, level or name; the candidate sees nothing until approval; an edit that breaks the rules is refused. | Implemented |
| FR-59 | M8 | A candidate who was not selected shall request a human review once, with an optional message of at most 1000 characters; staff shall resolve it with a response of at least 20 characters as `upheld` or `changed`, and `changed` shall reopen the application for a new decision. | A second request is refused; a longer message is refused; a short response is refused; `changed` returns the application to a stage where a new decision can be made; `upheld` shows the response and leaves the decision. | Implemented |

### 4.8 Cross-cutting: Fairness monitoring (M9)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-60 | M9 | The status page shall offer optional self-identification (gender, age band, disability, first-generation graduate), each defaulting to "Prefer not to say"; answers shall be changeable until a final decision and removable at any time; no free text shall be stored. | Nothing is stored before the candidate saves; omitted questions are `prefer_not`; answers are locked after a final decision but can still be deleted; unknown values are refused. | Implemented |
| FR-61 | M9 | The system shall give admins a fairness report per job and a summary of all jobs, for the steps applied to shortlisted, shortlisted to invited, interviewed to offered and applied to offered, counting candidates still waiting as pending; every view shall be audited. | Only admins receive the report; waiting candidates are pending, not rejected; each view writes `fairness_report_viewed`; the dashboard shows jobs with flags to admins only. | Implemented |
| FR-62 | M9 | The report shall give each group's selection rate, impact ratio (flagged outside 0.8 to 1.25), two-sided Fisher exact p-value, mean fit and mean interview level, and at shortlisting the same within fit bands 0 to 40, 40 to 65 and 65 to 100 with a verdict; groups under 10 and "prefer not to say" shall not be compared. | Fisher values match published examples; 0.8 and 1.25 are inside the band; a group of 9 is suppressed and a group of 10 is reported; verdicts `no_gap`, `persists_within_bands`, `explained_by_fit` and `cannot_tell` follow the rules in [fairness.md](fairness.md). | Implemented |
| FR-63 | M9 | The project shall provide counterfactual checks: a blinding check that changes only a candidate's name or pronouns and compares the prompts byte for byte, and an institution swap that changes only the university and measures the change in levels and `fit_adjusted`. | The blinding check reports identical prompts for a correct blinding and catches a blinding that lets the name through; the institution swap changes only the institution, reports a systematic preference when one exists and refuses to run without the model. | Implemented |

### 4.9 Cross-cutting: Workspace, login and roles (M10)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-64 | M10 | Staff shall log in with an email (case insensitive) and a password of at least 10 characters; a session shall last 8 hours from the last request; logout, deactivation and a password change shall end sessions; a user with a one-time password shall change it before doing anything else. | Login sets the session and CSRF cookies; a session expires 8 hours after the last request; logout deletes it; a user who must change the password receives 403 elsewhere until they do. | Implemented |
| FR-65 | M10 | Admins shall create users with a one-time password shown once, change roles, deactivate and reactivate users and reset passwords; an admin shall not deactivate themselves or remove the last admin; the first user shall be created from the command line without the password appearing as an argument. | Each action works for an admin and returns 403 for others; self deactivation and removing the last admin are refused; the CLI reads the password from the terminal or piped input. | Implemented |
| FR-66 | M10 | An interviewer shall see only the jobs they are assigned to, and of those only candidates in the interview stages they are invited to, without names, emails, the parsed profile or the CV. | An unassigned interviewer sees nothing of the job; other applications return 404; responses contain no identity fields. | Implemented |
| FR-67 | M10 | The dashboard shall show a card per open job (stage counts, suggestions, days to closing), the items needing attention (rubrics awaiting approval, failed parses and jobs, flagged undecided candidates, offers to approve, decisions against the panel, holds older than 7 days, review requests) and the queue status. | Each listed item appears with a link when its condition holds and disappears when it no longer does; interviewers cannot open the dashboard. | Implemented |
| FR-68 | M10 | The pipeline board shall show one card per application in its stage column with the blinded label, tier, scores, flags, suggestion and note count, and allow moves by drag and drop or the "Move to..." menu exactly as the decision endpoints allow, asking for a reason where the endpoint needs one. | The board's moves equal the server's rules; a refused move is rolled back with the error; the Interview and Decision columns refuse drops. | Implemented |
| FR-69 | M10 | The candidate page shall have the tabs overview, assessment, verification, CV, interviews, notes and timeline; viewing the CV shall be audited; the timeline shall list the application's history as sentences; the keys `j`, `k`, `s`, `r` and `?` shall work outside text fields. | The tabs render their data; a CV view writes an audit entry and is refused to interviewers; the timeline is ordered; the shortcuts do nothing while typing or with a dialog open. | Implemented |
| FR-70 | M10 | Staff shall add notes of at most 2000 characters to an application; authors shall edit their own notes; the author or an admin shall delete a note; notes shall never be shown to candidates or read by code that builds a prompt. | Empty or long notes are refused; another recruiter cannot edit or delete; the status page has no notes; a static check finds no prompt code reading notes. | Implemented |
| FR-71 | M10 | Recruiters and admins shall read the activity log newest first with filters by actor, action, job and date range, and export the filtered rows as CSV with spreadsheet formulas neutralised; the export shall itself be logged. | Filters return the matching rows; the CSV starts no cell with `=`, `+`, `-` or `@` unescaped; interviewers receive 403. | Implemented |
| FR-72 | M10 | The actor of every audit entry, decision, rubric approval and ranking request shall be the logged-in user; actor fields in a request body shall be ignored; system work shall be recorded as `system` and candidate actions as `candidate`. | Entries carry the user's name, email and id whatever the body says; background work has actor `system` and no user id. | Implemented |

### 4.10 Cross-cutting: Background job queue (Platform)

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-73 | Platform | All slow work shall run as jobs in the `queue_jobs` table, taken by priority then age (rubric and rank 30, interview kit 25, parse 20, verify and assess 10, expire offers 5) by two workers: a model lane (parse, rubric, assess, interview kit) and another lane (verify, rank, expire offers). A finished job shall add the next job of the chain parse, verify, assess, rank in the same transaction; adding a job already queued or running for the same target shall return the existing job. | Priorities and lanes match; jobs run by priority then oldest first; the chain is added atomically; a duplicate returns the waiting job. | Implemented |
| FR-74 | Platform | A job shall have 2 attempts; a failure or timeout (counted only while running) shall requeue it once and then fail it with the error recorded; at start-up jobs left running shall be requeued or failed with "Interrupted by server restart"; an admin shall retry a failed job. | The retry, timeout and recovery cases behave as stated; time spent waiting does not count; only admins can retry. | Implemented |
| FR-75 | Platform | Endpoints that start work shall return 202 with the queue position; `GET /api/jobs/queue` shall give counts by status and kind, the running jobs and the model state; the workspace header shall show the model state and positions. | Applying returns 202 with a position; positions count within each lane; the summary and the header indicator show the expected values. | Implemented |

---

### 4.11 Planned: Dynamic agent orchestration (second semester, not in the Mid Defense system)

This section specifies an extension designed by Abdul Rehman ([design in SDS section 11](sds.md#11-planned-extension-dynamic-agent-orchestration)). It is **not implemented**. The requirements
below have the status *Planned*, are not counted in the traceability totals, and will receive
acceptance tests when the bounded proof of concept is built.

The purpose is to decide at run time which agents and tools check the claims of a given candidate,
so that a new profession needs a new set of capabilities and not new code for that profession.
The existing rule is unchanged: the system gathers and corroborates evidence, a person makes the
hiring decision, and a claim that cannot be verified is not treated as false.

| ID | Module | Requirement | Acceptance criterion | Status |
|---|---|---|---|---|
| FR-89 | Orchestration | A supervisor shall, from the approved rubric, the parsed CV and its links, identify the claims to check, the evidence each needs and the capabilities required, and produce a structured execution plan. | The plan validates against the `ExecutionPlan` schema; every claim has an identifier, required capabilities, allowed tool identifiers and a maximum number of tool calls. | Planned |
| FR-90 | Orchestration | An agent factory shall instantiate a variable number of generic workers from validated `AgentSpec` records (goal, claim identifiers, instructions, allowed tools, call and time limits). | A plan with zero, one or several claim groups yields the matching number of workers; a spec that names a tool outside the registry or above the limits is refused. | Planned |
| FR-91 | Orchestration | A tool registry shall store, for each tool, an identifier, description, capability tags, input and output schema, permissions and execution limits, and shall resolve the tools a worker may use by capability and permission. | A worker receives only registered tools that match its capabilities; a worker cannot add a tool or raise a limit for itself. | Planned |
| FR-92 | Orchestration | Workers shall prefer a structured source (an official API or an MCP server), fall back to retrieving a permitted public document, then to browser access, and shall mark a claim unverifiable when no source gives sufficient evidence. | For a claim with an API available no browser call is made; with the API removed the next source is tried in order; with none left the result is unverifiable and flagged for interview follow-up. | Planned |
| FR-93 | Orchestration | Every worker result shall include the claim identifier, a verdict, the retrieved source and its location, a calibrated confidence, the limitations and an interview follow-up flag, and an evidence validator shall check the source references before the result is stored. | A result without a retrievable source is rejected; the stored record uses the existing evidence model; self reported model certainty is not stored as confidence. | Planned |
| FR-94 | Orchestration | The system shall replan at most a fixed number of times, and shall escalate to a person when the limits are reached. | The replanning count, the tool calls and the elapsed time never exceed their limits in a test with a failing tool; the claim is escalated. | Planned |
| FR-95 | Orchestration | Application code, not the model, shall enforce tool permissions, execution budgets and output schemas, and all candidates for a role shall be checked against the same approved rubric. | A model answer that requests an unlisted tool or an extra call is refused; two candidates for one job receive plans built from the same rubric. | Planned |
| FR-96 | Orchestration | Workers shall treat CVs and web pages as untrusted data: read only tool allowlists, URL and redirect validation with protection against requests to internal addresses, isolated browser sessions, timeouts and call limits, and the code of a candidate repository shall never be executed. | A link to a private address and a redirect to one are refused; a page that contains instructions changes no tool call; no candidate code is run. | Planned |

Non-functional requirements for the extension: calls to a self hosted model remain serialised
through the job queue (FR-75 and NFR-20 apply); the extension is switched off by a setting and the
pipeline then behaves as at the Mid Defense; a run records its plan and tool calls in the audit log
without the text of the CV.

## 5. Non-functional requirements

### 5.1 Privacy

| ID | Requirement | Acceptance criterion |
|---|---|---|
| NFR-01 | All language model inference shall run on a self-hosted model; no candidate data shall be sent to an external AI service. | The only model client calls `LLM_BASE_URL` (default `http://localhost:11434`); `backend/requirements.txt` contains no client library of an external AI provider. Verified by inspection. |
| NFR-02 | Verification requests shall contain only the URLs the candidate gave and the fixed public APIs, never the candidate's name, email or other personal data; the GitHub token shall be sent to `api.github.com` only; LinkedIn shall never be fetched. | Recorded requests contain no name, email or token outside GitHub; the request log stores no query string. |
| NFR-03 | Demographic answers shall be readable only by the fairness package, never by parsing, scoring, ranking, verification, interview or decision code, never shown per candidate to staff, and reported only as aggregates. | The static isolation test passes over every scoring module; no staff endpoint returns a candidate's answers; the report contains nothing about one candidate. |
| NFR-04 | Secrets shall be stored only as hashes: passwords with argon2, session, status, invitation and offer tokens with SHA-256. | The database holds no raw token or password; tests read the stored values. |
| NFR-05 | Candidate CVs, evaluation data and model weights shall stay outside version control. | `data/`, `models/`, `*.db` and `.env` are listed in `.gitignore`. Verified by inspection. |

### 5.2 Fairness

| ID | Requirement | Acceptance criterion |
|---|---|---|
| NFR-06 | Changing only a candidate's name or gendered pronouns shall not change any prompt the section agents receive. | Unit tests show identical prompts for name and pronoun variants. Target for the M9 blinding check: 100% of variants byte identical. Measured on 2026-11-05: 168 of 168 (100%, 144 of 144 name variants and 24 of 24 pronoun variants), target met. An earlier run the same day gave 155 of 168 (92.3%); its causes (a surname inside an employer name, a claim shortened before it was blinded) were fixed and are documented in [evaluation/README.md](../evaluation/README.md#m9-counterfactual-checks). |
| NFR-07 | The system shall never reject a candidate automatically: must-have gaps, contradicted claims, low tiers and insufficient evidence are signals; only a person moves a candidate to `rejected`. | A completed assessment moves the stage only to `screened`; flags carry the text "not a rejection"; the only routes to `rejected` are the staff decision endpoints. |
| NFR-08 | Protected attribute and pedigree terms shall be detected in rubrics and postings, model rationales, interview questions, scorecards and candidate feedback. | Each lint finds every listed term in its target and does not match inside other words. |
| NFR-09 | Fairness statistics shall suppress any group with fewer than 10 people at a step or band and never use "prefer not to say" or no answer as a comparison group. | A group of 9 shows "insufficient sample" with no counts; a group of 10 is reported. |

### 5.3 Explainability

| ID | Requirement | Acceptance criterion |
|---|---|---|
| NFR-10 | Every level shall be traceable to cited claims with their verdicts, every ranking position to its contributing and separating dimensions, and every line of the decision brief to a dimension, claim or scorecard. | No stored level lacks a citation; the dimension table expands to the rationale and cited evidence; every brief line has `refs`. |
| NFR-11 | Uncertainty shall be shown, not hidden: the band, coverage, tie groups and stability shall be displayed, and the ranking shall offer no sort by a raw score. | The ranking tab shows tied candidates with a rank range and offers no raw score sort; the candidate header shows fit with its band. |
| NFR-12 | Every action that changes state shall write an audit entry with the actor, action, entity and details; outside requests made during verification shall be logged against the application. | The audit tests of each module find the expected entries; the verification request log lists domain, path, status and time. |

### 5.4 Security

| ID | Requirement | Acceptance criterion |
|---|---|---|
| NFR-13 | Sessions shall use an httpOnly, SameSite=Lax cookie holding a random 32 byte token, `Secure` except on localhost; every request that changes state shall carry an `X-CSRF-Token` header derived from the session. | A POST without the header, with only the cookie or with another session's token is refused; GET needs no header. |
| NFR-14 | Five failed logins for one email or 20 from one IP address within 15 minutes shall lock that email or address for the rest of the window (429); a failed login shall not reveal whether the email exists. | The lock and its expiry behave as stated; the message and the work done are the same for known and unknown emails. |
| NFR-15 | Every route shall be either on a public allowlist or protected by a declared role, and the server shall grant each role exactly the access in the permission matrix. | The route protection test walks the real route table and checks every route against the matrix for a visitor and each role. |
| NFR-16 | The verification HTTP client shall refuse private, loopback, link-local, multicast and reserved addresses (IPv4 and IPv6) at every hop, pin the connection to the checked address, follow at most 2 redirects, refuse responses over 1 MB, time out after 10 seconds, send at most one request per second per domain and cache responses for 24 hours. | Each limit has a test; a name resolving to a private address is never requested; DNS rebinding cannot change the connected address. |
| NFR-17 | Uploaded and generated files shall be handled safely: CVs only as PDF, Word or image files of at most 5 MB, checked by content and stored under generated file names; no file outside the upload folder shall be served; CSV exports shall neutralise formulas. | The upload, path and export tests pass. |

### 5.5 Performance

Timings were measured with `qwen2.5:3b` on the reference laptop (8 GB RAM, MX350 GPU, mostly CPU
inference), as recorded in [evaluation/README.md](../evaluation/README.md).

| ID | Requirement | Acceptance criterion |
|---|---|---|
| NFR-18 | Submitting an application shall not wait for any model work: it shall be acknowledged with 202 and a queue position. | Automated: the apply endpoint returns 202 with a position while parsing is queued. Measured: six simultaneous applications were all answered in 0.4 s. |
| NFR-19 | In the default hybrid mode the mean model time to assess one CV on the reference laptop shall be at most 300 s and no more than that of holistic mode. | Measured on the 12 labelled CVs: hybrid 234 s per CV, checklist 236 s, holistic 471 s. Verified by the real-model evaluation run, not by CI. |
| NFR-20 | The queue shall never start a job while a job of higher priority waits in the same lane, and a recruiter's rubric shall not wait behind queued CVs. | Automated priority tests pass. Measured queue check (6 CVs, 26 jobs): no job started while a higher-priority job of its lane waited; the second rubric started ahead of five queued parses; the queue emptied in 2062 s with no failure or timeout. |
| NFR-21 | The model server shall never receive two calls at once. | A test running the production workers observes no overlap of model calls. |
| NFR-22 | On the labelled evaluation set the default mode shall reach pairwise ordering accuracy of at least 0.80 and Kendall tau of at least 0.60 on `fit_adjusted`, within-1 accuracy of at least 0.70, a level standard deviation of at least 0.8, and place the modest strong candidate in the top 4. | Metric functions are unit tested. Measured (hybrid, 2 dimensions per call): pairwise 0.94, tau 0.88, within-1 0.76, SD 1.42, modest candidate 3rd; 5 of 5 targets met. These figures are optimistic (issue #18). |

### 5.6 Reliability

| ID | Requirement | Acceptance criterion |
|---|---|---|
| NFR-23 | A server restart shall lose no queued work: queued jobs stay queued, jobs left running are requeued or failed with a reason, and stale parses, assessments and verifications are recovered. | The restart recovery tests pass. |
| NFR-24 | When the model is unreachable or answers badly, every model based function shall still finish: the rubric, parse, section scoring and interview kit fall back to deterministic methods, and a server error is retried. | With the model pointed at a dead port each function completes with a fallback result marked as such. |
| NFR-25 | Integrity rules that matter under concurrency shall be enforced by the database: one live booking per slot, one live booking per candidate and stage, one scorecard per interviewer and booking, and check constraints on every enumerated column. | The race test produces one booking and one 409; the constraint tests allow every model value and refuse others. |
| NFR-26 | The schema shall be created and changed only by Alembic migrations that run on SQLite and PostgreSQL 16, can be run again and rolled back, and leave no model change pending; the server shall refuse to start on an empty or older schema. | The migration tests pass on both databases in CI; `alembic check` reports no pending change. |
| NFR-33 | The optional M2 extensions shall be bounded: off by default, a critic loop of at most `RUBRIC_CRITIC_MAX_ITERS` rounds, a generation time budget (default 300 s) and a trace of at most 64 entries with no posting text. | The critic stops at its iteration or time limit, the trace never exceeds 64 entries, and with the defaults the output equals the single call mode. |

### 5.7 Maintainability

| ID | Requirement | Acceptance criterion |
|---|---|---|
| NFR-27 | Every change to `main` shall pass the CI gates: `commit-hygiene`, `backend` (ruff lint, ruff format check, migrations, tests with coverage), `backend-postgres` and `frontend` (tests and build), with one review. | The four jobs in `.github/workflows/ci.yml` succeed on the pull request; the commit hygiene script has its own tests. |
| NFR-28 | Scoring rules, thresholds and weights shall each be defined in one place (`RULES`, `CONFIG`, rule tables, settings) and the ranking, decision packet and fairness statistics shall be pure functions without database or model access. | Settings such as timeouts and the assessment mode are read from configuration; the pure function modules are unit tested without a database. |
| NFR-29 | The automated tests shall run without the model and without the network: model calls are stubbed or pointed at a dead port and HTTP calls are mocked. | `pytest backend` passes in CI, where no model server exists and outbound requests are mocked. |

### 5.8 Accessibility and usability

| ID | Requirement | Acceptance criterion |
|---|---|---|
| NFR-30 | Forms shall link each error to its field (`aria-describedby`); every drag action shall have a keyboard reachable alternative; status changes shall be announced (`aria-live`); focus shall be visible; motion shall respect `prefers-reduced-motion`; layouts shall work at 360 px width. | Frontend tests cover the error links, the "Move to..." menu and the keyboard shortcuts. Focus styles, reduced motion and the 360 px layout are verified by inspection. |
| NFR-31 | Times shall be shown in the viewer's time zone with the zone named, and documents for candidates shall render names and addresses in any script, including Urdu written right to left. | Time helpers name the zone; the offer letter embeds DejaVu Sans and Noto Naskh Arabic and renders Urdu and accented Latin text. |
| NFR-32 | The system shall run on the reference laptop (8 GB RAM) with the default 3B model, and every function except online verification shall work without a network connection. | Demonstrated by the evaluation runs and the queue check on the reference laptop with offline verification. Not covered by an automated test. |

---

## 6. Data requirements

### 6.1 Logical data

The system stores the following entities (the full model with keys is in the
[SDS information view](sds.md#5-information-viewpoint)):

| Stage | Entities |
|---|---|
| Users | `users`, `sessions` |
| Job posting | `jobs`, `rubrics`, `job_interviewers`, `interview_stages`, `interview_stage_interviewers` |
| Application | `candidates`, `applications`, `profiles` |
| Screening | `evidence_records`, `dimension_scores`, `assessments`, `verifications` |
| Shortlisting | `ranking_snapshots`, `shortlist_decisions` |
| Scheduling and interview | `interview_invitations`, `interview_kits`, `interview_slots`, `interview_bookings`, `scorecards` |
| Decision | `decisions`, `offers`, `candidate_feedback`, `review_requests` |
| Fairness | `demographic_responses` |
| Workspace | `notes`, `audit_log` |
| Platform | `queue_jobs` |

### 6.2 Data rules

1. A level is an integer 1 to 5 or null; null means insufficient evidence and is never stored as 1.
2. Every `dimension_scores` row with a level has at least one citation, an `evidence_records.claim_id` of the same application.
3. An approved rubric version is never modified.
4. Ranking snapshots, shortlist decisions, decisions, interview kit versions and interview bookings are never edited or deleted; a change adds a row.
5. Times are stored as naive UTC.
6. Enumerated values are stored as strings with check constraints (Section 2.5).
7. Demographic answers are stored only in `demographic_responses`, one row per application, and deleted on the candidate's request.
8. The candidate's name and contact details are stored in `candidates` and `applications`; they are never part of a model prompt, an ICS file, an interviewer response or a ranking response before a reveal.

### 6.3 Retention and files

| Data | Location | Rule |
|---|---|---|
| CVs | `data/uploads/` under generated names | Served only to recruiters and admins, inline, audited. |
| Offer letters | `data/offers/` | Served only through the protected endpoints or a valid status token. |
| HTTP cache | `data/cache/http/` | Entries expire after 24 hours. |
| Model answer cache | `data/cache/llm/` | Used by the evaluation harness only (off for the server). |
| Evaluation data | `data/eval/` | Never committed. |

### 6.4 Consent

The application stores whether consent was given, when, and the version of the consent text
(`v4`). The consent text states that public links may be checked and that a human review of a
decision can be requested.

---

## 7. Verification

Each requirement is verified by one or more of: automated test (unit, integration, API or
frontend), evaluation run with the real model, CI gate, inspection or demonstration. The method and
the environments are described in the [test plan](test-plan.md). The
[traceability matrix](traceability.md) maps every FR and NFR to the implementing module and files
and to the test functions that verify it, and lists the requirements verified only by inspection,
demonstration or an evaluation run.

---

## 8. Change log

| Version | Date | Change |
|---|---|---|
| 1.0 | 10 December 2026 | Baseline written from the code on `main`: FR-01 to FR-75, NFR-01 to NFR-32. |
| 1.1 | 15 December 2026 | M3 now reads Word and image CVs and quarantines hidden text and prompt injection (FR-08, FR-11, FR-13, NFR-17 changed; FR-76 to FR-83 added). M2 now has a posting receiver and parser, optional per dimension synthesis, critic loop and sparse gate, and a bounded trace (FR-84 to FR-88, NFR-33 added). Consent text version `v4`. Section 4.11 adds the planned (not implemented) dynamic agent orchestration, FR-89 to FR-96. Existing requirement IDs are unchanged so that the traceability matrix stays valid. |
| 2.0 | 17 December 2026 | Status column added to every functional requirement. Rule-based baselines are no longer counted as complete: FR-14, FR-15, FR-20 and FR-24 to FR-35 are *Partial (rule-based)* until their LLM-driven versions are built. Totals: 73 implemented, 15 partial, 8 planned. The Platform module is described as the shared job queue of M2 to M8. |
