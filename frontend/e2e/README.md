# End-to-end suite

Playwright tests that run the whole hiring pipeline in a real browser (Chromium), against the real backend and a fake model server. No model is needed and nothing leaves the machine.

## What runs

`npx playwright test` (from `frontend/`) starts `tests/e2e_stack.py` first, which:

1. makes a fresh working directory, `frontend/e2e/.stack/`, with an empty SQLite database brought up with `alembic upgrade head`;
2. creates the accounts in `e2e/users.json` with the CLI (`python -m backend.app.cli create-user`): two admins, a recruiter and two interviewers;
3. starts the fake model server, `tests/fake_ollama/server.py`, on port 11435;
4. starts the backend on port 8765 with `LLM_BASE_URL` pointing to the fake server and `VERIFICATION_MODE=off`;
5. starts the Vite dev server on port 5174, forwarding `/api` to that backend.

When the run ends, Playwright stops the script and the script stops every server it started. Your own `.env`, database and dev servers on 8000 and 5173 are not touched.

The fake model server recognises each agent from its system prompt and answers from the fixtures in `tests/fake_ollama/fixtures/`: the rubric, a CV profile per candidate name, the checklist and holistic levels, and the interview kit questions.

## Scenarios

The files run in order, one at a time, and share one job and two candidates (`.stack/state.json` carries ids and status links from one file to the next), so run the whole suite rather than one file.

| File | Scenario |
|---|---|
| `01-recruiter` | log in, create a job, generate the rubric, edit a weight, approve, publish |
| `02-candidate` | careers list, the job's assessment criteria, the apply form's validation errors, apply with a generated PDF, the status link |
| `03-self-id` | the status page's self-ID section saves, updates and removes answers |
| `04-pipeline` | parse, assessment and ranking through the queue; tiers in the Ranking tab; shortlisting, with a reason for the candidate who was not suggested; the board (both candidates in the Shortlisted lane) and the candidate page |
| `05-interviews` | assign interviewers, define a stage, invite, publish availability, the candidates book on the status page, two independent scorecards, the disagreement flag |
| `06-decision` | propose an offer, the proposer cannot approve it, another admin approves, the offer is sent and accepted; a rejection with feedback, a human review request and its resolution |
| `07-permissions` | an interviewer cannot open staff pages or their data; logging out returns to `/login`; every old `/recruiter/...` address is replaced with the same page under `/app/...`, with its query string |
| `08-fairness-report` | the admin's fairness monitor |
| `09-privacy` | security headers on the API; a candidate downloads their data, deletes the application before any decision (withdrawn) and the status link stops working |
| `10-auth-pages` | `/login` and `/register` switch with the links and the back button, the hidden form is inert, axe on both states, reduced motion is instant, a real sign-in reaches the workspace, the 429 and network messages, the request access mailto link, the mobile segmented control |
| `11-home` | the hero headline fits two lines from 768px up, the 3D scene loads lazily from its own chunk with the pixel ratio capped and the loop paused off screen and in a hidden tab, the pinned six-step story, the static fallbacks (phone, tablet, reduced motion, data saver, low-end), a click that leaves the page does not start the 3D scene, and the page transitions (the exit and enter animations as they start, then nothing left behind) including the `/login` and `/register` exemption |
| `13-app-shell` | the sidebar for the admin, recruiter and interviewer roles, keyboard use of the sidebar, the skip link focuses the main panel and the panel scrolls with the keyboard, the drawer at 390px (Escape, focus trap, focus return), icons only at 1024px, axe on `/app` at 1440 and 390, no sideways scroll at 390, 768, 1280 and 1440 |
| `14-board` | two new candidates reach the Screened lane; a drag with the mouse shortlists one and shows a toast with Undo; while a Shortlisted card is dragged, Screened is allowed (active when hovered) and the other lanes are blocked with the reason, and the chip names the lanes; the toast names both lanes; a move with the keyboard alone (Space, arrow, Space); the Move to menu; a rejection needs a reason, cancelling keeps the card, and undoing a rejection asks for its reason again; a drop the server does not allow does nothing; `/app/pipeline` opens the board of the latest open job or shows the empty state; a keyboard move shows the same states and announcements; the scroll buttons reveal Decision at 1440; the sidebar needs no scrollbar at 1920x1080 and 1440x900; axe at 1440 and 390 and while dragging; no sideways page scroll at 390, 768, 1280 and 1440 while the lanes scroll in their own container |
| `15-candidate` | a candidate opens from the board by its code with the identity hidden; the old `/app/applications/:id` address redirects and keeps `?tab=`; tabs switch with the mouse and with the arrow keys, Home and End, and an unknown tab falls back to Overview; J and K move through the ranking and keep the tab; Show identity and Hide identity; a rejection from the header needs a reason, and reopening asks for one; an interviewer sees only the four interviewer tabs; the CV tab shows the claims by section and keeps the PDF behind the identity; a note appears at the top of Notes and on the Timeline; the Decision tab says what is needed; axe on all eight tabs at 1440 and 390; no sideways page scroll at 390, 768, 1280 and 1440 |
| `16-responsive` | every route as a visitor, an admin, a recruiter and an interviewer at 390, 768, 1280, 1440 and 1920x930: no sideways page scroll, axe at 390 and 1440, every button in the page at least 40px tall on a phone; nothing overlaps the top bar |
| `17-jobs` | a second job: field checks with the focus on the first, the rubric generated, a must-have and a level edited and saved, approved in a dialog, published; the jobs list status filter and search; blind codes and sorting in Applications; the ranking by tier with bands and a comparison of two; axe and no sideways scroll on every jobs page at 1440 and 390 |
| `18-interviews-pages` | My interviews by day with the scorecard status; the interview page with the others' scorecards hidden until one's own is submitted; a slot published, an overlap and a past time refused, the slot removed; a recruiter edits a stage; axe and no sideways scroll at 1440 and 390 |
| `19-approvals-reviews` | the proposer of an offer cannot approve it; a second admin approves and the sidebar count drops; returning needs a note; a review request is resolved with a response and its count drops (the lists and counts are stood in for, since 06 decides this group's candidates on the real server) |
| `20-admin` | a user created with the one-time password copied once, then deactivated and reactivated with confirmations; data retention asks before a sweep; the activity log marks an identity reveal; the fairness page warns about a small sample; axe and no sideways scroll at 1440 and 390 |
| `21-polish` | every staff page in the same padded panel, with axe; the fairness explainer opened from the keyboard; the dashboard stage counts not overlapping at 1280 and 390; an unknown /app address shown inside the workspace; the CV security panel, its badges and the board marker from mocked parse flags, with axe |

Every main page (careers, job, apply, status, login, dashboard, ranking, board, candidate page, interviews, decision tab, approvals, review requests, fairness) is checked with [axe](https://github.com/dequelabs/axe-core) for WCAG 2.1 A and AA; a serious or critical violation fails the test. All violations, of any impact, are attached to the HTML report. axe runs only once the page has settled: the fonts are loaded, no animation or transition is running, pending or paused, and nothing has been added to or removed from the page for two checks in a row (`waitUntilSettled` in `support/helpers.js`), so it reads the colours of the page and not of a frame of its entrance. After signing in, the helpers wait for the workspace itself, not only for the address.

## Run it on Windows (PowerShell)

Requirements: Python 3.11 or newer and Node 20 or newer, as for development. Ollama is not needed.

From the repository root, once:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd frontend
npm install
npx playwright install chromium
```

Then, from `frontend\` with the virtual environment active:

```powershell
npm run e2e
```

The `python` on the path must be the one with the backend's packages (the active virtual environment). To use another one, set it first: `$env:E2E_PYTHON = "C:\path\to\python.exe"`.

Useful variants:

```powershell
npx playwright test --headed        # watch the browser
npx playwright test --ui            # Playwright's UI mode
npx playwright show-report          # the HTML report of the last run
```

If a port is taken, set `E2E_WEB_PORT`, `E2E_API_PORT` or `E2E_FAKE_PORT` before running. To start the stack on its own, for instance to look around in a browser at http://localhost:5174, run `python tests\e2e_stack.py` from the repository root and stop it with Ctrl+C; the accounts are in `e2e\users.json`.

On Linux and macOS the same commands work (`source .venv/bin/activate`; the default interpreter there is `python3`).

## When a test fails

- `frontend/test-results/` has a trace (`npx playwright show-trace <path>\trace.zip`), a screenshot and the page's accessibility tree for each failed test.
- `frontend/playwright-report/` is the HTML report.
- `frontend/e2e/.stack/` has `backend.log`, `fake_ollama.log` and `vite.log`.

In CI (`.github/workflows/e2e.yml`, job `e2e`) the same three are uploaded as the `e2e-results` artifact when the suite fails.
