# CVere

*Pronounced "severe".* An evidence-verifying, multiagent hiring pipeline: job posting, application, screening, shortlisting, interview scheduling, interview, and decision. AI agents gather and check the evidence; people make every decision. All models are self-hosted.

Final Year Design Project, BESE, SEECS, NUST.
Team: Muhammad Musab Abdullah, Abdul Manan, Abdul Rehman.
Advisor: Dr. Syed Imran Ali. Co-Advisor: Prof. Maajid Maqbool.

## Repository layout

```
agents/       rubric generator, section agents, ranking, verification
backend/      FastAPI app, database models, pipeline stages
frontend/     React app: careers page, candidate portal, recruiter workspace
evaluation/   labelled sets, scoring calibration, baselines B0 to B3, fairness probes, counterfactual checks
docs/         SRS, SDS, test plan
```

## Documentation

| Document | Contents |
|---|---|
| [Software Requirements Specification](docs/srs.md) | Scope, users, operating environment and constraints; 75 functional and 32 non-functional requirements with acceptance criteria; interfaces and data requirements (ISO/IEC/IEEE 29148 structure) |
| [Software Design Specification](docs/sds.md) | Context, composition, logical, information (entity relationship model), interaction, state, algorithm and deployment views, and the design decisions (IEEE 1016 viewpoints) |
| [Test plan](docs/test-plan.md) | Test levels, environments, entry and exit criteria, the current test counts, risks and known limitations (IEEE 829 structure) |
| [Traceability matrix](docs/traceability.md) | Every requirement mapped to its module, files and verifying tests |
| [Fairness monitoring](docs/fairness.md) | What is collected, who is counted, every formula and how to read a flag |
| [Evaluation](evaluation/README.md) | The labelled sets, the scoring modes compared, the baselines and fairness probes, ranking, verification, queue and counterfactual results |
| [Running with Docker](docs/docker.md) | PostgreSQL, Ollama, the API and the web app with docker compose, on the CPU or a GPU |
| [Demo guide](docs/demo-guide.md) | Loading the synthetic demo data and walking through the app |
| [Agents](agents/README.md) | The agent packages and their modules |

## Module status

All ten modules are implemented, with backend and frontend tests; the real-model checks are in [evaluation/README.md](evaluation/README.md).

| Module | Contents |
|---|---|
| M1 | Careers portal, job setup, application form, status link |
| M2 | Dynamic rubric generator |
| M3 | CV parsing and link extraction |
| M4 | Section agents and evidence-based scoring (holistic, checklist, hybrid) |
| M5 | Credential verification |
| M6 | Ranking and shortlisting |
| M7 | Interviews: plan, scheduling, scorecards |
| M8 | Decision packet, decisions with four-eyes offer approval, offers, candidate feedback, human review |
| M9 | Fairness monitoring and counterfactual checks |
| M10 | Recruiter workspace, login and roles |

Also in place: privacy and data retention (consent text v4, export and deletion, daily sweep), the security controls, Docker and setup scripts, and an end-to-end browser suite in CI.

## Quick start

The setup script checks Python 3.13 and Node 22, creates `.venv`, installs the backend and
frontend packages, copies `.env.example` to `.env` if there is none, migrates the database and
checks that Ollama answers and has the model (it prints the `ollama pull` command if not). It is
safe to run again. The dev script starts the backend and the frontend together; Ctrl+C stops both.

```powershell
.\scripts\setup.ps1      # Windows (if scripts are blocked: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1)
.\scripts\dev.ps1
```

```bash
bash scripts/setup.sh    # Linux or macOS
bash scripts/dev.sh
```

Then create the first user (below), or load the synthetic demo data: see the
[demo guide](docs/demo-guide.md). To run everything in containers instead (PostgreSQL, Ollama,
the API and the web app), see [Running with Docker](docs/docker.md).

## Getting started by hand (Windows, PowerShell)

Requirements: Python 3.13, Node 22, and [Ollama](https://ollama.com) for the local model. (CI
tests on Python 3.13 and Node 22.)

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
alembic upgrade head
uvicorn backend.app.main:app --reload
```

API docs: http://localhost:8000/docs

**Create the first user.** Nothing is seeded (unless you load the demo data with `python -m scripts.seed_demo --yes`, see the [demo guide](docs/demo-guide.md)), and everything except the careers site needs a login:

```powershell
python -m backend.app.cli create-user --email you@example.com --name "Your Name" --role admin
```

The command asks for the password (at least 10 characters) on the terminal, or reads two lines from piped input in a script, and never takes it as an argument. Roles are `admin`, `recruiter` and `interviewer`. After that an admin creates the other users in the app, under **Users**.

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

The end-to-end suite (Playwright, the whole pipeline in a browser against the backend and a fake model server) is `cd frontend; npm run e2e`; [frontend/e2e/README.md](frontend/e2e/README.md) explains it.

## Development workflow

- Branch from an up-to-date `main` and name branches `feature/<topic>`, `fix/<topic>` or `chore/<topic>`.
- Lint and format check, from the repository root with the virtual environment active:

  ```powershell
  pip install -r backend\requirements-dev.txt
  ruff check .
  ruff format --check .   # run `ruff format .` to fix
  ```

- Tests, with coverage:

  ```powershell
  pytest backend -q --cov=backend/app --cov=agents
  ```

- Frontend build: `cd frontend; npm ci; npm run build`.
- Text and icons: no emoji, and no text symbols standing in for icons (ticks, crosses, arrows, bullets) in the UI, docs, code comments or commit messages. Draw icons with `<Icon name="..." />` from `frontend/src/components/ui/Icon.tsx` (lucide-react, sizes 16, 18, 20 and 24, one stroke width, named as in Figma). An icon-only button needs an `aria-label`; an icon beside text is decorative. `frontend/src/noEmoji.test.ts` fails the frontend tests when a forbidden character appears.
- Open a pull request against `main`. The `commit-hygiene`, `backend`, `frontend` and `e2e` CI checks must pass and 1 review is required before merging. `commit-hygiene` (`scripts/commit_hygiene.py`) fails if a commit message or the pull request description has a `Co-authored-by:` trailer, tool attribution text or a tool session link; reword the commits (`git rebase`) and edit the description to fix it; an edit of the description runs the check again. Commit messages, pull request text, code and docs must not name AI coding tools: `commit-hygiene` fails on such a name in a commit or the description, and `scripts/tool_names_check.py` fails on one in any tracked file outside `evaluation/`. `docker-build` (`.github/workflows/docker.yml`) builds both images, starts them with docker compose and seeds the demo on PostgreSQL; `setup-scripts` (`.github/workflows/scripts.yml`) runs the setup scripts on Ubuntu and Windows when they or the dependency files change.

## Database

The schema is made and changed only by [Alembic](https://alembic.sqlalchemy.org) migrations in `backend/migrations/`. The database URL is `DATABASE_URL` in `.env` (SQLite by default; for PostgreSQL use `postgresql+psycopg://user:password@host:5432/cvere`). The server does not create or alter tables, and it refuses to start if the database is not at the newest revision.

- Set up or update a database: `alembic upgrade head`.
- Change a model, then create the migration and read it before committing it: `alembic revision --autogenerate -m "describe the change"`. `alembic check` must then report no pending changes (CI runs it). Every enum is a string column with a check constraint (`native_enum=False`), so adding a value means editing the Python enum and the constraint in the migration, never an `ALTER TYPE`.
- **Existing development databases must be deleted once before the first `alembic upgrade head`** (`cvere.db` by default). They were made by `create_all` and column patching, and the baseline migration cannot adopt them. Applications and rubrics in a development database are lost; uploaded CVs in `data/uploads` stay on disk.
- The tests build their own throwaway database by running the migrations (SQLite file `test_cvere.db`, or the database named by `TEST_DATABASE_URL`, whose name must contain "test" because it is emptied first). Running the migrations instead of `create_all` means every test run also tests the migrations, on SQLite and on PostgreSQL.

## Login, roles and the workspace

Everything under `/api` needs a login except `/api/public/*`, `/api/health`, `POST /api/auth/login` and the candidate's `POST /api/jobs/{id}/applications`.

- **Passwords** are hashed with argon2 and must have 10 characters or more. A user made by an admin gets a generated one-time password, shown once, which must be changed at the first login. A user can change their own password under **Password**; that ends their other sessions.
- **Sessions** are rows in the `sessions` table. The browser holds a random 32-byte token in an httpOnly, SameSite=Lax cookie (Secure unless the request is to localhost; `COOKIE_SECURE=true|false` forces it) and the table keeps only its SHA-256. A session lasts 8 hours from the last request. Logout, deactivating the user and changing the password delete sessions.
- **CSRF**: a second cookie, `cvere_csrf`, is readable by the page, which sends it back in an `X-CSRF-Token` header on every request that changes something. The token is derived from the session token, so one session's token does not work for another.
- **Rate limit**: 5 failed logins for one email in 15 minutes lock that email for the rest of the window (429), and 20 failed logins from one IP address in 15 minutes, for any emails, lock that address the same way (a successful login does not reset the per-IP count). The address is the one the connection came from; forwarded headers are not trusted. A failed login says "Incorrect email or password" whether or not the email exists, and takes the same work.
- **Roles**: `admin` does everything, including users; `recruiter` does jobs, rubrics, applications, ranking, shortlisting and notes; `interviewer` sees only the jobs they are assigned to (recruiters and admins assign them in the job's Interviews tab), and of those only the candidates in the interview stages, and writes notes. Interviewers cannot see identities, the CV file, the ranking, the board or the activity log.
- **Every route declares who may use it** with `require_role(...)` (`auth.anyone`, `auth.staff`, `auth.admin_only`). `backend/tests/test_route_protection.py` walks the real route table and fails for a route that is neither in its public allowlist nor protected, and checks the permission matrix against the server for a visitor and each role. A new route has to be added to that matrix.
- **Who did it**: the actor of every audit entry, decision, rubric approval and ranking request is the logged-in user (name, email and user id). `decided_by`, `approved_by`, `edited_by` and `actor` in a request body are still accepted and ignored. System work is recorded as `system`, a candidate's own actions as `candidate`.
- **Notes** on an application are for the team (`visibility` is always `team`). They are never returned by a public endpoint and no code that builds a prompt reads them. Authors edit their own notes; the author or an admin deletes one.

The workspace is at `/recruiter`: a dashboard (open jobs, what needs attention, the queue), a pipeline board per job (`/recruiter/jobs/:id/board`, drag a card or use its "Move to..." menu), one candidate page (`/recruiter/applications/:id`; keys `j` and `k` for the next and previous candidate in the ranking, `s` shortlist, `r` reject, `?` for the list), the activity log (`/recruiter/activity`, CSV export) and, for admins, `/recruiter/users`.

## Background jobs

Everything slow runs as a job in the `queue_jobs` table (kinds `parse`, `rubric`, `verify`, `assess`, `rank`, `interview_kit`, and the daily `expire_offers` and `retention_sweep`; statuses `queued`, `running`, `done`, `failed`, `cancelled`). The endpoints that start work add a job and return 202, as before. Two worker threads start with the API and stop with it:

- the **model worker** takes `parse`, `rubric` and `assess` jobs, one at a time, so the model server never gets two calls at once (there is no lock; there is only one caller);
- the **other worker** takes `verify`, `rank`, `expire_offers` and `retention_sweep` jobs, which never call the model, beside it.

A worker takes the queued job with the highest priority, oldest first: `rubric` and `rank` (30), then `parse` (20), then `verify` and `assess` (10). So a candidate's CV is acknowledged before the slow checks of earlier candidates, and a recruiter waiting on a rubric is not stuck behind a batch of CVs.

- The pipeline is a chain: parse, then verify, then assess, then rank. A finished job adds the next one in the same database transaction that marks it done.
- A job has 2 attempts. A failure or a timeout puts it back in the queue; the second failure fails it for good and records the failure on the application or rubric. A verification that fails for good still leads to the assessment.
- The timeout counts only the time a job is running, never the time it waited. The defaults are parse 15 minutes, rubric 15, assess 15, verify 5 and rank 2, and `JOB_TIMEOUT_PARSE`, `JOB_TIMEOUT_RUBRIC`, `JOB_TIMEOUT_ASSESS`, `JOB_TIMEOUT_VERIFY` and `JOB_TIMEOUT_RANK` (seconds) change them. Python cannot stop a running thread, so the check is made before each model call and each verification step.
- At start-up, jobs left "running" by a stop go back to the queue if they have attempts left, otherwise they fail with "Interrupted by server restart".
- Adding a job whose kind and target is already queued or running returns the existing job.
- `GET /api/jobs/queue` (recruiter) gives counts by status and by kind, the running jobs with their elapsed seconds, and `model` (`busy`, `queued`, `running`). Application and rubric responses have `job_status` (`queued` or `running`) and `queue_position` (1 is next, within the worker that will take it); the recruiter header shows "Model busy: 3 jobs queued" and a pending CV shows "Queued, position 4".
- `JOB_WORKERS=false` starts no workers (the tests do this and run the queue themselves).

## CV parsing

The `parse` queue job turns the stored CV (PDF or Word) into a `Profile` and the links that verification, assessment and ranking use. Work is split so that the model only structures: every fact that can be read deterministically is read without it.

- **Input formats** (`extract.py`, `docx_extract.py`, `ocr.py`). The file type is read from the bytes, never the name. A PDF is checked by `pdf_safety.py`; a Word `.docx` by `docx_safety.py`, which refuses macros, ActiveX and embedded objects, remote templates, DTDs and zip bombs. A Word file is read into the same `Document` a PDF gives (body, tables as `a | b | c` rows, text boxes, headers, footers, hyperlinks), so nothing after extraction has a second code path. A PDF with no text layer is read by OCR when an engine is installed (RapidOCR or Tesseract, optional; `CV_OCR=off` disables it) and marked `ocr` in the quality record; without an engine it is refused with 422 and a request for a text-based file.
- **Text and hyperlinks** (`agents/parsing/extract.py`, `text.py`). pdfplumber words are grouped into lines, two-column pages are read column by column, repeated page headers and footers are dropped, hyphenated line breaks are joined, and each word keeps its page, offset, size, weight and colour. Words are read with a gap tolerance tuned per page so tight kerning does not glue `Computer Science` into one token. Hyperlink annotations keep the URI, the text drawn over it and the page.
- **Layout** (`sections.py`, `contacts.py`). Typography is used where text alone is ambiguous: the name is the largest name-like line near the top of page 1 (wherever a sidebar or photo puts it), and bold or larger lines are heading candidates, so a decorated or unusual heading (`▌EXPERIENCE`, `ACADEMIC BACKGROUND`, `LICENSES & CERTIFICATIONS`) still starts its section. Sections the profile has no field for (Volunteering, Leadership, Research Grants) are kept under their heading in `extra_sections`.
- **Contacts** (`contacts.py`, `gazetteer.py`). Email, phone, name and location are deterministic. A phone must survive the checks for national identity numbers, student roll numbers and date ranges. The location is a labelled one, or a listed city or country in a header contact segment (an envelope, phone and house icon before `a@b.com`, `+92 ...` and `Hyderabad, Pakistan`, `House 12, Street 4, Islamabad`), never a place in the education section.
- **Sections** (`sections.py`). Headings and their common aliases, including `Education: BSc ...` written on the heading line, split the text. Education, experience, projects, skills (including `Languages:` and `Frameworks:` categories), publications, certifications, awards, languages and interests are read in multi-line blocks. Dates are read in the forms CVs use (`29 Jun 2026`, `09/2021`, `Sept'14`, `Summer 2018`, `2018-19`, `till date`). A degree and its institution are split whatever separates them (`—`, `|`, a comma, `from`, or nothing at all in a table row, where a listed institution is found by name). Unicode bullets (triangles, hollow circles, check marks, squares and arrows) start entries and split skills, numbered publications lose their `[1]` and author list, a certificate keeps its level (`- Associate`), a dated `Role, Employer, dates` line is a job even when the role has no known title word (`HR Generalist`), an institution written above its degree stays in one entry, a short role line without a title keyword (for example `Community Service`) is kept, bulleted descriptions never become new projects, and skill category labels of any length are flattened. URLs and link labels (`Links`, `Click here for my resume`) are never treated as skills. Every entry keeps the text it was read from and, when the PDF was opened, its page. A CV with no headings is read as a whole with a warning, and only lines that look like skills are taken as skills.
- **Links** (`links.py`). Links are found in the text and in annotations, normalised, classified as code repository (including Hugging Face, Kaggle, Colab, Replit), portfolio, publication, certificate, LinkedIn or other, and deduplicated. A platform written bare (`GitHub.com`, `DeepLearning.AI`) is a company name, not a link. Form links are merged with CV links and each keeps its source, label, anchor and page. A certificate is tied to the annotation drawn on its own line, so three certificates do not all inherit the first one's link. `identities` records the candidate's account on each platform (a form link wins; two different accounts leave the platform out rather than guess).
- **Normalised values and provenance** (`normalise.py`, `structure.py`). Beside every value as written the program stores a comparable form: `start_iso`/`end_iso`/`is_current` on education and experience, `institution_canonical`, `date_iso` on certificates and `skills_normalised` (`JS`, `javascript` and `JavaScript` are one skill). Every entry has `span`, its `[start, end)` in `clean_text`, and `origin` (`rules`, `model` or `both`). These fields are program-owned: they are removed from the model's schema and from every model answer. `extract_claims` passes them to M4 and M5 in each claim's `meta`, so date checks read `Sept'14` correctly and a claim can be highlighted in the CV it came from.
- **Model structuring** (`structure.py`). The model gets a fixed JSON schema and a CV split into overlapping 12,000-character chunks (up to 8), so a long CV is not cut off after page 1. An invalid answer is retried with the validation error; a value the model returns must be traceable to the text or it is removed and listed in `dropped_fields`. Lists are capped, duplicates removed, and the deterministic layer always wins: contacts, links, credential identifiers and any section the model left empty come from `contacts`, `links` and `sections`. After a model answer the rule profile is reconciled with it: entries the model skipped are restored with their full source block, missing identifying fields are filled from the rule entry, a model location must appear in the contact header, a grade must be a real grade (not `Ongoing`), a certificate date must contain a year and a credential id must look like an identifier (not the word `Certificate`), a certificate name that is only a URL is dropped, awards, languages and interests come only from their CV sections (the model cannot invent an absent section), the headline comes from the header role line, and a project's technologies must appear in that project's own text, never in the global skills list. Model-supplied warnings are ignored.
- **Hidden text and injections** (`security.py`, `pixels.py`, `paraphrase.py`). Before anything is parsed, each PDF page is rendered with and without its text and compared, so text a reader cannot see (white on white, zero opacity, invisible render mode, painted over) is quarantined and never reaches the model. Visible instructions to the screener are caught by fixed English and Urdu patterns and by a role check for reworded ones, and replaced in `clean_text`. Details and limits are in `docs/m3-security.md`.
- **Image CVs** (`backend/app/image_cv.py`). A PNG or JPEG upload is re-encoded without its metadata into a one-page PDF and read by OCR when an engine is installed; without one it is refused with a request for a text-based PDF or a Word file.
- **Urdu and right-to-left text** (`text.py`). Right-to-left words are put back into reading order, presentation forms are folded, and Urdu headings, "present" words and separators are recognised.
- **Career breaks** (`sections.py`, `normalise.py`). A stated break (`Career break`, `Sabbatical`, `Parental leave`) is stored in `career_breaks`, not as a job, and a gap of six months or more is added as an inferred break. Breaks are never claims or scored; the fairness report compares candidates with and without one.
- **Where a claim came from**. A claim keeps its `span` in `clean_text` only when the text there is that entry's; M4 cites it as `cv:start-end` and the recruiter's CV tab shows the passage with the cited text highlighted (`GET /api/applications/{id}/cv/passages`, staff only, audited as `cv_viewed`). M5 takes the GitHub account from `identities`.
- **Failure behaviour**. Without the model the rule-based parser builds the whole profile and the status is `partial`; a PDF that cannot be read leaves the application `failed` with the reason. `reparse` reruns failed and partial parses only. Neither case loses the application.
- **Quality record**. Every parse stores `parse_quality` beside the profile: whether the model or the fallback ran, whether OCR read the file, the warning list, the links and entry counts, and the fields the grounding check removed. It is returned with the application profile and replaced on reparse.

The evaluation harness and its labelled set are in `evaluation/m3/`; `evaluation/README.md` gives the results.

## Scoring modes

`ASSESSMENT_MODE` in `.env` selects how the section agents turn evidence into levels: `holistic` (the model picks a level), `checklist` (the model answers yes/no questions about each level and code derives the level) or `hybrid` (checklist, checked against counts and durations taken from the claims). `CHECKLIST_BATCH_SIZE` sets how many dimensions share one model call. Each assessment records the mode it used. The comparison of the modes is in `evaluation/README.md`.

In `checklist` and `hybrid` mode a dimension whose cited claims are all entries of the skills list (no experience, project, certification or publication behind it) is capped at level 2 and gets the note "only listed as a skill": listing a skill is not evidence of depth. The cap is applied after the hybrid adjustment, so the features cannot lift it back.

## Ranking and shortlisting

When an assessment finishes, the job's candidates are ranked again and the result is stored as a snapshot (history is kept; the latest is current). The ranking is a suggestion for the recruiter, not a decision:

- Each candidate gets an uncertainty band around `fit_adjusted`: a level with confidence below 0.5 counts as +/-1 and a dimension with no evidence as 0 to 2. The rule is in the docstring of `agents/ranking/rank.py`, and the thresholds are in its `CONFIG`.
- Tiers come from the band and the flags: `strong_match`, `possible_match`, `insufficient_evidence` (coverage below 50%) and `unlikely_match`. Candidates whose bands overlap within a tier are shown as tied, not as 4th and 5th.
- The rank is also recomputed 50 times with every rubric weight changed by up to 15%; the candidate's stability is `stable`, `moderate` or `sensitive`.
- The suggested shortlist is every strong match plus possible matches up to the job's `shortlist_target` (default 5). A candidate with a must-have gap is never suggested automatically: when the candidates without gaps do not fill the target, possible matches with a gap are listed in a separate "Consider, with gaps" group below the suggestions (Ranking tab and board), each with the gap named. Anyone with a contradicted-claim flag is suggested only with that flag listed as something to check.
- Stages: `applied`, `screened` (assessment done), then the recruiter moves a candidate to `shortlisted` or `rejected`. A shortlisted candidate can go back to `screened` (undo), and a rejected one too (undo rejection, which always needs a written reason of at least 10 characters; the candidate is shown as "Under review" again). Other moves return 409. Shortlisting someone who was not suggested, or rejecting someone who was, needs a written reason of at least 10 characters. Every decision is stored with the snapshot it was made on and written to the audit log.
- Names are hidden in the Ranking tab unless the recruiter chooses to show them; that is recorded.

## Interviews

M7 takes shortlisted candidates through interviews. Interview evidence is shown next to the CV-based assessment and never merged into it; the assessment and the ranking do not change (the M8 decision packet combines them).

**Interviewers and the plan** (job page, Interviews tab). A recruiter or admin assigns interviewers to the job, then defines the interview plan: stages in order (for example "Technical", "Team fit"), each with a duration of 15 to 180 minutes, the rubric dimensions it covers (at least one; the dimensions whose evidence sources include "interview" are chosen to start with) and the interviewers who sit on it (at least one, all assigned to the job). An interviewer who sits on a stage cannot be taken off the job until they are taken off the stage.

**Invitations and interview kits.** A recruiter invites a shortlisted candidate to a stage from the candidate page. That starts the candidate's interview kit (queue job `interview_kit`, model lane, priority 25, timeout `JOB_TIMEOUT_INTERVIEW_KIT`) and shows an invitation message to copy and send (nothing is emailed), with a status link to `PUBLIC_BASE_URL/status/<token>`. Only the hash of that token is kept, so asking for the message again makes a new link and the previous message's link stops working; the link given when the candidate applied keeps working.

The kit (`agents/interview/kit.py`) gets, blinded (no name or contact details), the stage's dimensions with their anchors and, per dimension, the candidate's level and confidence, the must-have gap, the claims to check (unverifiable, partly supported or with an ownership check) and the claims that support the level. The level itself is not put in the prompt. The model returns 2 or 3 questions per dimension, each with a purpose (`verify a claim`, `probe depth`, `fill a gap`), the claim it targets and what a strong answer shows in terms of the anchors. Then, whatever the source: unknown dimensions and claim ids are removed; a question that names a protected attribute or a pedigree proxy (the rubric fairness lint's word lists) or mentions a level, a score or the assessment is dropped and the drop is noted on the kit; at most 3 questions per dimension, and a dimension left with fewer than 2 is topped up from the templates. Without the model (or with an unusable answer) the kit is made from templates: one question per dimension from its anchors (`fill a gap` when the dimension has a must-have gap or no level), plus "Tell me more about <claim>" for up to two claims to check. A kit can be regenerated (recruiters) and edited (recruiters, and the interviewers on the stage); both add a version and the old versions are kept. Interviewers see a candidate who is shortlisted only once the candidate is invited to a stage, and see the kits of the stages they sit on only.

**Scheduling.** Interviewers publish availability as slots for a stage they sit on (`POST /api/interview-slots`: start, end and a time zone, Asia/Karachi by default; `split` cuts a window into back-to-back slots of the stage's length). Times are stored in UTC and shown to interviewers in Asia/Karachi with the zone named. A slot is at least the stage's duration, at most 8 hours, starts in the future and does not overlap another slot of the same interviewer. Once invited, the candidate's status page shows "Book your interview" with the open slots of the stage from 12 hours to 14 days ahead, in the browser's time zone with the zone named.

- Booking is atomic. `interview_bookings.active_slot_id` (the slot while the booking is live, null once it ends) is unique, and so is `active_key` (one live booking per candidate and stage). When two candidates race for one slot, the second insert fails on the constraint and gets 409 "That slot was just taken"; the page then reloads the slots.
- The candidate can reschedule once and cancel, each up to 12 hours before the start. Recruiters can cancel or reschedule any interview at any time with a reason of at least 10 characters. Booking rows are never deleted: a reschedule ends the old row and adds a new one. Every change is in the audit log.
- Each booked interview has an `.ics` file (RFC 5545: UID stable per invitation with a SEQUENCE that goes up on each reschedule, DTSTAMP, DTSTART and DTEND in UTC, summary "Interview: <job title> (<stage>)"), one for the candidate from the status page and one for the interviewers on the panel. Neither carries the candidate's name or contact details; the interviewer copy names the candidate by reference only.
- Nothing is emailed. The recruiter copies the invitation message from the candidate page and sends it.
- Stages: `shortlisted` -> `interview_scheduled` (first booking) -> `interviewed` (every interviewer on the panel of every invited stage has submitted a scorecard). Cancelling every booking returns the candidate to `shortlisted`. The candidate sees "Interview" from the invitation on. On the board the Interview column holds both, with the sub-labels "Scheduled" and "Interviewed"; nothing is dragged into it.

**Scorecards.** Every interviewer on the panel of a booked interview fills in one scorecard: per dimension the stage covers, a level 1 to 5 read against the dimension's anchors (shown beside the form) or "not assessed", with notes; an overall recommendation (`strong_no`, `no`, `yes`, `strong_yes`); and a summary. Drafts save automatically; submitting locks the scorecard and records the kit version the interviewer had. Only an admin can unlock one, with a reason of at least 10 characters.

- Independence: an interviewer cannot read the other scorecards of an interview until their own is submitted (403 before that). Recruiters and admins read every submitted scorecard, never drafts.
- Bias guard: on submission the notes and the summary are checked with the rubric fairness lint's word lists. A match is shown to the interviewer with a request to revise; they may revise or submit anyway, and either way the warning is recorded (on the scorecard and in the audit log). It never blocks.
- Interview results (candidate page, Interviews tab): per dimension, the CV-based level beside each interviewer's level and their mean, the spread between interviewers ("interviewers disagree" when two levels are 2 or more apart), the recommendations and who has not submitted yet. The CV-based assessment and the M6 ranking are not changed; the M8 decision packet combines them.
- Every scorecard action is audited (`scorecard_started`, `scorecard_draft_saved`, `scorecard_lint_warning`, `scorecard_submitted`, `scorecard_unlocked`); the timeline leaves out the autosaves.

**My interviews** (`/recruiter/interviews`, every role): the interviews the user sits on, today's first, then the upcoming ones, then the past, each linking to its interview page. The interview page shows the candidate's reference (never the identity), the stage, the kit questions with their purposes and the claims they target, the dimension anchors and the scorecard form side by side. Interviewers also publish their availability there.

## Decisions, offers and feedback

After the interviews a recruiter or admin opens the **decision packet** (`GET /api/applications/{id}/decision-packet`, `agents/decision/packet.py`): per rubric dimension the CV level, each interviewer's level and their mean, and a combined level, `round(0.6 x interview mean + 0.4 x CV level, 1)` (the CV level alone without interview levels, the interview mean alone without a CV level). The weights are the settings `decision_interview_weight` and `decision_cv_weight`. `combined_fit` is the assessment's `fit_adjusted` formula over the combined levels. The packet also lists open issues (an unresolved must-have gap, contradicted or ownership-check claims no kit question and scorecard note addressed, interviewers 2 or more levels apart, bias-check warnings), the count of each recommendation, and a brief built by rule without a model; every line names its dimension, claim or scorecard.

Decisions (`decision_service.py`): reject and hold are final at once; an offer waits in `decision_pending` for an admin who is not the proposer, who approves it (`offered`) or returns it with a note (back to `interviewed`). A decision against the majority of the interviewers' recommendations needs a confirmation and a reason that mentions the panel, and is flagged in the audit log and on the dashboard. All stage moves go through one table (`MOVES`); any other move is a 409.

The offer (`offer_service.py`) is a PDF made with fpdf2 from `backend/app/templates/offer_letter.txt`, with embedded Unicode fonts (`backend/app/fonts/`: DejaVu Sans, and Noto Naskh Arabic for Urdu and other Arabic-script text, shaped right to left with HarfBuzz), previewed before it is sent and stored under `data/offers/`. Nothing is emailed: the app shows a message with the candidate's status link. The candidate accepts or declines on the status page; an offer past its deadline expires when read and in the daily `expire_offers` queue job; a recruiter can withdraw an unanswered offer with a reason. A withdrawn or expired offer returns the candidate to `interviewed`.

After a final rejection a recruiter can prepare feedback (two strengths, two development areas, phrased from the rubric anchors, linted for scores, ranks, names and protected terms), edit it and approve it; the candidate sees it only once approved. A candidate who was not selected can ask once for a human review (up to 1000 characters); staff resolve it with a response of at least 20 characters, and "changed" reopens the application for a new decision. The consent version is `v4`, whose wording matches this and also states the retention period and the data rights (see Privacy and data retention).

## Fairness monitoring

M9 checks whether candidates from different groups move through the pipeline at similar rates, without demographic data ever reaching scoring ([docs/fairness.md](docs/fairness.md) has every formula and how to read a flag).

- After applying, the status page has an optional section, *Help us check our process is fair*: gender, age band, disability and first-generation graduate, each defaulting to *Prefer not to say*. The answers are in their own table (`demographic_responses`), can be changed until a final decision and removed at any time, and are never shown per candidate to staff. `backend/tests/test_fairness_isolation.py` fails if anything under `agents/` or the scoring, ranking, interview or decision code reads them.
- Admins see `/recruiter/fairness` (`GET /api/fairness/jobs/{job_id}`, `GET /api/fairness/summary`): per step (applied to shortlisted, shortlisted to invited, interviewed to offered, applied to offered) and question, each group's selection rate, impact ratio (flagged outside 0.8 to 1.25), Fisher's exact p-value, mean fit and mean interview level, and at shortlisting the same within fit bands. Groups under 10 are suppressed everywhere. Jobs with flags are listed under *Needs attention* for admins.
- Counterfactual checks in `evaluation/m9/` (blinding by name and pronouns; university swap with the model) and a synthetic demo, `scripts/seed_fairness_demo.py`.

## Credential verification

After a CV is parsed, the claims in it (projects, skills, certifications, publications, links, dates) are checked against public sources, and the results are merged into the evidence before the assessment runs. The order is: parse, claims, verification, assessment, re-ranking.

`VERIFICATION_MODE` in `.env` is `off`, `offline` or `online` (`.env.example` says `online`; the tests run with `off`):

- `off`: nothing is checked; the verification step is shown as "skipped".
- `offline`: only checks that need no network run (the date checks, and the LinkedIn rule below).
- `online`: also the checks below. Each application records the mode that was used and the UI shows it.

Rules that hold for every check:

- Only links the candidate gave (in the CV or the form) are fetched, plus these fixed public APIs: `api.github.com`, `api.crossref.org` and `export.arxiv.org`. There is no crawling and no searching for the candidate elsewhere. LinkedIn is never fetched: a LinkedIn link is always "unverifiable" with the reason "LinkedIn cannot be checked automatically".
- A check that fails, is blocked, rate limited, private or unreachable gives "unverifiable" with the reason. It never gives "contradicted". "Contradicted" needs positive evidence that the claim itself is false: a DOI that belongs to a clearly different work, a certificate page naming a different person, impossible dates. A repository whose complete contributor list does not contain the candidate is not that: the work may sit under another account. It is "unverifiable" with the reason "Ownership not confirmed: candidate is not listed as owner or contributor", and the assessment gets the flag `ownership_check`, shown as "Check with candidate" in the ranking and on the application page. The flag changes no dimension level or confidence beyond the normal unverifiable treatment.
- Nothing about the candidate is sent in a request: the requests contain the URLs from the CV and the GitHub token (only to `api.github.com`). The candidate's name is used locally to read certificate pages and author lists.
- Every outside request is written to the audit log against the application (domain, path without the query string, status, time, which check asked). `GET /api/applications/{id}/verification` returns it with the per-claim results.
- One shared HTTP client: 10 second timeout, at most 2 redirects, responses over 1 MB refused, user agent `CVere-Verifier/0.1`, at most one request per second per domain, and a 24 hour response cache in `data/cache/http/`. Links to private or local addresses are never fetched: a host name is resolved once per hop, every address it resolves to must be public (not private, loopback, link-local, multicast or reserved, IPv4 or IPv6), and the connection is made to that exact address with the original Host header and TLS server name, so DNS rebinding cannot swap the address after the check. Every redirect hop is checked the same way.

| Check | Claims | What it does |
|---|---|---|
| `github_profile` | link to a GitHub profile | account exists, creation date, public repositories, languages by size over the non-fork repositories. Supported with at least one non-fork repository, partly supported if it has none |
| `github_repo` | project with a `github.com/<owner>/<repo>` link | repository exists and is public; the candidate owns it or is a contributor with at least one commit; languages; last push. Never contradicted: when the contributor list is complete (fewer than 100) and does not contain the candidate, the result is unverifiable with the `ownership_check` flag |
| `skill_from_code` | skill (after a GitHub profile was found) | language used in the candidate's repositories, or the framework named in `requirements.txt`, `pyproject.toml` or `package.json` of the 5 most recently pushed. Absence never contradicts |
| `link_liveness` | portfolio and project links that are not on GitHub, LinkedIn, doi.org or arxiv.org (DOI and arXiv links belong to `publication`) | page answers 200 and its title or first 5 KB mention the project name |
| `certificate` | certification with a link | page contains the certification (60% of its words) and the candidate's name (reordering and initials handled); contradicted only if it clearly names someone else as the holder. Coursera and Credly verification pages have their own name patterns |
| `publication` | publication with a DOI or arXiv id | Crossref or arXiv: title overlap of at least 70% and the candidate's surname among the authors; contradicted if the DOI belongs to a work with under 20% overlap |
| `date_consistency` | education and experience | the date checks that used to live in `corroborate.py` (offline) |

Results are merged with the CV-only verdict by one table, documented in `agents/verification/merge.py`: external supported beats internal, external contradicted beats everything, and an external "unverifiable" never lowers an internal "supported" or "partly_supported". Each claim keeps every source (`verified_by` is a list, `verifications` holds each result).

Confidence: a claim that an outside source supported counts for at least 0.8 when a dimension's confidence is worked out, and the 0.2 unverifiable penalty applies only to claims that are still unverifiable after verification. `POST /api/applications/{id}/verify` runs the checks again and then the assessment (409 while a verification or an assessment is running). Set `GITHUB_TOKEN` to raise GitHub's request limit from 60 to 5000 per hour; without it the limits in the response headers are respected and the affected claims become unverifiable. Applications made before M5 have no verification until it is requested; `evidence_records.verified_by` holds a plain string there, which reads as a one-item list.

The apply form's consent text mentions the checks, and the stored consent version is `v4`.

## Privacy and data retention

[docs/privacy.md](docs/privacy.md) has the details: what is collected and why, where it is stored, who sees it, the anonymisation rules and how the design relates to data protection principles.

- **Retention**: `RETENTION_DAYS_AFTER_CLOSE` (default 180). The daily `retention_sweep` job anonymises the applications of jobs closed longer ago than that, except hired candidates', whose applications an admin archives. It deletes the CV and offer letter files and the self-ID answers, replaces the name, email, phone, links and profile text with "[removed]", and keeps the anonymised assessment numbers, decisions and audit entries (staff emails kept, candidate identifiers removed). Every sweep writes an audit summary; a dry run lists what would go.
- **Candidates**, from the status page: *Download my data* (a JSON copy, with a list of what is left out and why) and *Delete my application* (withdrawn and anonymised before a final decision, anonymised after it). Both are confirmed and audited; the status link stops working after a deletion.
- **Admins**: `/recruiter/retention` shows the policy, the next sweep, a dry-run preview, Run now, the hired candidates to archive and the history (`GET /api/retention`, `GET /api/retention/preview`, `POST /api/retention/run`, `POST /api/retention/applications/{id}/archive`).

## Data handling

Candidate CVs and evaluation data live in `data/` and model weights in `models/`. Both are excluded from git and must never be committed.

## Home page: 3D scene, scroll story and page transitions

The public home page (`frontend/src/pages/home/`) has a 3D hero and a pinned six-step scroll story (Parse, Assess, Verify, Blind, Rank, Decide). Both are an enhancement over static art and follow a performance budget:

- **Own chunk.** The scene (`scene/SceneCanvas.tsx`) and three.js load through one `import()` in `LazyScene.tsx` and are never in the main bundle. `scene/chunking.test.ts` fails if something imports three.js or `SceneCanvas` statically. Fetching starts only after the page has loaded, on the visitor's first movement (pointer, wheel, scroll, key or touch) or six seconds after load, and when the browser is idle, so creating the renderer never holds up a page that is already readable. Whether WebGL exists is read from the API, not by creating a context during the first render.
- **Who gets it.** `scene/capability.ts` decides: not for reduced motion, not below 1024px (hero) or 1280px (story), not on a touch device, not with data saver, not on a low-end device (under 4 GB of memory or 4 cores, when reported), not without WebGL. Everyone else gets the static SVG art (the stacked cards, or the illustrated rows at wide widths) and never downloads the 3D code. A lost context or a failed start falls back to the same static art.
- **Render cost.** The pixel ratio is capped at 1.5, the loop stops when the canvas is off screen or the tab is hidden (`data-rendering` on the canvas holder shows it), the story stops once it has caught up with the scroll position, and there are no textures or model files: every shape is basic geometry. The cards are real HTML placed in 3D with the same camera (CSS 3D, `scene/SceneSlots.tsx`), so their text is sharp; discs, connectors and score bars are WebGL. The canvas is allowed to bleed past its column, and the scene checks that every pose fits inside it (`data-fit`). The camera floats slowly and follows the pointer a little (neither under reduced motion). Poses for the six steps are plain data in `scene/poses.ts`.
- **Page transitions** (`components/PageTransition.tsx`, timings from `src/motion.ts`): the old page fades and blurs out in 240ms, then the new page's blocks rise in 60ms apart. `/login` and `/register` are one screen: no page transition between them, only the blade slide. Reduced motion gets an opacity-only fade.

## Signed-out visitors

The app asks the server who is signed in (`/api/auth/me`) only when the readable `cvere_csrf` cookie is present, which is set at login and removed at logout. A visitor to a public page with no cookie makes no such call and sees no 401 in the console; an expired session (cookie still there) still gets the 401 and is sent to sign in.

## Routes

Every page, who can open it, and where the old addresses go. The workspace lives under `/app`; it needs a login, and some pages need a role (the server checks the same roles on every API call).

### Public

| Route | Page | Who |
|---|---|---|
| `/` | Home | Everyone |
| `/careers` | Open roles | Everyone |
| `/careers/:jobId` | One job with its assessment criteria | Everyone |
| `/careers/:jobId/apply` | Application form | Everyone |
| `/application/submitted` | Confirmation with the status link | Everyone |
| `/status/:token` | The candidate's status page: interviews, offer, feedback, data rights, human review | The holder of the link |
| `/login`, `/register` | Sign in, and request access (one page, two states) | Everyone |
| `/change-password` | Change password (forced at the first sign-in) | Signed in |

### Workspace

| Route | Page | Admin | Recruiter | Interviewer |
|---|---|---|---|---|
| `/app` | Dashboard | yes | yes | sent to `/app/jobs` |
| `/app/jobs` | Jobs list | yes | yes | assigned jobs only |
| `/app/jobs/new` | New job | yes | yes | no |
| `/app/jobs/:jobId` | Job, with tabs Overview, Rubric, Applications, Ranking, Interviews (`?tab=`; an unknown tab opens Overview) | yes | yes | Applications tab only |
| `/app/jobs/:jobId/board` | Pipeline board of a job | yes | yes | no |
| `/app/pipeline` | Board of the latest open job | yes | yes | no |
| `/app/candidates/:applicationId` | Candidate, with tabs Overview, Assessment, Verification, CV, Interviews, Decision, Notes, Timeline (`?tab=`) | yes | yes | Assessment, Verification, Interviews, Notes |
| `/app/interviews` | My interviews and availability | yes | yes | yes |
| `/app/interviews/:bookingId` | One interview: kit and scorecard | yes | yes | yes, on the panel |
| `/app/reviews` | Review requests | yes | yes | no |
| `/app/activity` | Activity log | yes | yes | no |
| `/app/approvals` | Offers waiting for a second admin | yes | no | no |
| `/app/users` | Users | yes | no | no |
| `/app/fairness` | Fairness monitor | yes | no | no |
| `/app/retention` | Data retention | yes | no | no |

### Old addresses

The workspace moved from `/recruiter` to `/app`. Every old address is replaced with the same page under `/app`, keeping its parameters, query string and hash, and the history entry is replaced so Back does not return to the old address (`frontend/src/components/LegacyRedirect.tsx`).

| Old | New |
|---|---|
| `/recruiter` | `/app` |
| `/recruiter/jobs`, `/recruiter/jobs/new`, `/recruiter/jobs/:jobId`, `/recruiter/jobs/:jobId/board` | the same under `/app/jobs` |
| `/recruiter/applications/:id` and `/app/applications/:id` | `/app/candidates/:id` |
| `/recruiter/interviews`, `/recruiter/interviews/:bookingId` | `/app/interviews`, `/app/interviews/:bookingId` |
| `/recruiter/activity`, `/recruiter/reviews`, `/recruiter/approvals`, `/recruiter/users`, `/recruiter/fairness`, `/recruiter/retention` | the same under `/app` |

Demo flow: sign in, create a job, generate and approve its rubric, publish it, then apply from `/careers`.

## Frontend design system

The pages follow one design system (Figma file `RmKLCnP1zhlLmVw1Y9EiQk`); the code is its source of truth.

- **Tokens.** Colours, type, spacing, radii, shadows, blur and motion are CSS variables in `frontend/src/styles/tokens.css`, exposed to Tailwind in `tailwind.config.js`. Components use tokens, never raw colours.
- **Two colour modes.** Text and borders default to the on-dark mode for the gradient page and the glass panel. `.glass-card` (the light raised card) switches them to the on-card mode, so text on a card is ink and text on the panel is light. Status tones: success, info, warning, danger (only for destructive actions and real failures such as a contradicted claim) and neutral. Unverifiable and insufficient evidence are always neutral.
- **Surfaces.** The workspace is `AppShell`: a glass sidebar, the top bar and one glass panel that scrolls inside itself. Wide tables scroll sideways inside a focusable `ScrollArea` with a faded edge, never the page.
- **Buttons.** Primary (a solid pill), Secondary (glass outline), Ghost and Danger, from `components/ui/Button.tsx` only; no gradients, glows or shadows; at most one primary per area; at least 40px tall on phones. An icon-only button is an `IconButton` with an `aria-label`.
- **Icons.** lucide-react through `components/ui/Icon.tsx`, at 16, 18, 20 or 24px. An icon beside text is decorative; an icon alone needs a label.
- **Motion.** Durations and easings come from `frontend/src/motion.ts` only. Pages leave with a fade and blur (240ms) and their blocks enter 60ms apart; active pills slide on one spring. Reduced motion gets opacity only.
- **Text.** No emoji and no text symbols standing in for icons, anywhere; `src/noEmoji.test.ts` enforces it. Candidates are shown by code (CV-000012) until a person reveals the identity, which the server records.
- **Guards.** `src/legacyGuard.test.ts` fails if a page comes back under `src/pages/recruiter` or `src/pages/admin`, or if anything imports the old components or stylesheets. The staff workspace is loaded in its own chunks (`src/staffPages.js`), so a visitor to the public site never downloads it.

## End-to-end groups

The Playwright files share one database that starts empty, so every group starts with `01`. Run one group per command from `frontend/`, after stopping anything listening on ports 5173, 4173 and 8000:

```powershell
npx playwright test e2e/01-recruiter.spec.js e2e/02-candidate.spec.js e2e/03-self-id.spec.js e2e/04-pipeline.spec.js e2e/14-board.spec.js e2e/15-candidate.spec.js e2e/17-jobs.spec.js --reporter=line
npx playwright test e2e/01-recruiter.spec.js e2e/02-candidate.spec.js e2e/03-self-id.spec.js e2e/04-pipeline.spec.js e2e/05-interviews.spec.js e2e/06-decision.spec.js e2e/07-permissions.spec.js e2e/08-fairness-report.spec.js e2e/09-privacy.spec.js e2e/18-interviews-pages.spec.js e2e/19-approvals-reviews.spec.js --reporter=line
npx playwright test e2e/01-recruiter.spec.js e2e/10-auth-pages.spec.js e2e/11-home.spec.js e2e/12-public-console.spec.js e2e/13-app-shell.spec.js e2e/20-admin.spec.js --reporter=line
npx playwright test e2e/01-recruiter.spec.js e2e/02-candidate.spec.js e2e/03-self-id.spec.js e2e/04-pipeline.spec.js e2e/16-responsive.spec.js --reporter=line
```

| Group | Files | Covers |
|---|---|---|
| a | 01 to 04, 14, 15, 17, 21 | job, application, pipeline, board, candidate page, jobs pages, polish and CV security |
| b | 01 to 09, 18, 19 | interviews, decisions, permissions, fairness, privacy, interview pages, approvals and reviews |
| c | 01, 10 to 13, 20 | sign-in pages, home, public console, app shell, admin pages |
| d | 01 to 04, 16 | every route as each role at 390, 768, 1280, 1440 and 1920x930 |

The frontend unit tests run with `npm test` from `frontend/`; on Windows, run them from the path with an uppercase drive letter (`D:\...`), or the suites fail to load.
