# Demo guide (G2)

A ten-minute walkthrough of CVere on the synthetic demo data, and how to set it up and reset it.

Everything in the demo is invented: the jobs, the 25 candidates, their CVs and GitHub accounts,
the companies they worked at, and the five staff users. `scripts/seed_demo.py` builds it
without calling the model, so it works on any machine, with or without Ollama.

## Before the demo

Seed a database of its own, on the day of the demo: the upcoming interviews are placed in the
week after the moment of seeding.

Linux or macOS:

```bash
bash scripts/setup.sh
export DATABASE_URL=sqlite:///./data/demo.db
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.seed_demo --yes
VERIFICATION_MODE=offline bash scripts/dev.sh
```

Windows (PowerShell):

```powershell
.\scripts\setup.ps1
$env:DATABASE_URL = "sqlite:///./data/demo.db"
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m scripts.seed_demo --yes
$env:VERIFICATION_MODE = "offline"; .\scripts\dev.ps1
```

With Docker (see [docker.md](docker.md)), the app is on http://localhost:8080 instead of 5173:

```bash
docker compose up -d --build
docker compose exec backend python -m scripts.seed_demo --yes
docker compose exec backend cat data/demo_credentials.txt
```

`data/demo_credentials.txt` has the five logins with their generated passwords and, for every
candidate, the demo code used below (B1 to B10, D1 to D8, F1 to F7), the blinded reference staff
see (`CV-000014`), the stage and the candidate's status link. It is the only place the passwords
are written; `data/` is gitignored. Keep it open during the demo. The references below are those
of a fresh database; if they differ, the file is right.

`VERIFICATION_MODE=offline` keeps a "Re-verify" click from asking GitHub about the invented
accounts (it would find nothing). Leave Ollama running if you want to show a live
re-assessment or kit regeneration; nothing else needs it.

| Login                               | Role        | Used for                                       |
|-------------------------------------|-------------|------------------------------------------------|
| admin@demo.cvere.invalid            | admin       | approvals, review requests, fairness           |
| usman.recruiter@demo.cvere.invalid  | recruiter   | owns Junior Backend Engineer and Frontend Developer |
| mehwish.recruiter@demo.cvere.invalid| recruiter   | owns Data Analyst; proposed the pending offer  |
| imran.interviewer@demo.cvere.invalid| interviewer | on every interview panel                       |
| hina.interviewer@demo.cvere.invalid | interviewer | on every interview panel                       |

Use one browser window per person (or a private window), so the logins do not replace each
other.

## The walkthrough (10 minutes)

| Time | Who | Page | What to show and point out |
|------|-----|------|----------------------------|
| 0:00 | nobody (no login) | `/careers` | Three open jobs. Open **Junior Backend Engineer**: the posting lists the assessment criteria, taken from the approved rubric, so candidates know how they will be assessed. |
| 1:00 | Usman | **Dashboard** | Counts per stage for each job. **Needs attention**: a candidate's review request and the flagged candidates not yet decided (must-have gaps, a contradicted claim). |
| 1:45 | Usman | Junior Backend Engineer, **Job and rubric** | The approved rubric: five weighted dimensions, two must-haves, five evidence anchors each. A must-have gap is a signal for the recruiter, never an automatic rejection. |
| 2:30 | Usman | same job, **Ranking** | Candidates are references, not names (blinding; "Show candidate names" is audited). Tiers, the fit with its plausible range, tie groups ("not meaningfully different"), stability under weight changes, the suggested shortlist. Point at the flags: **Check with candidate** on CV-000014 (B5) and **Contradicted** on CV-000023 (B10). Click **Why** on one row. |
| 3:30 | Usman | CV-000023 (B10): **Assessment**, **Verification**, **CV** | Every level cites CV claims; confidence is lower where nothing outside the CV confirms the claim. Verification: the date check found an end date before the start date for one job, so that claim is contradicted and the level does not rest on it alone. The recruiter has not decided yet: the system flags, people decide. |
| 4:30 | Usman | CV-000014 (B5): **Verification**, **Interviews** | The GitHub check found the repository but not her among its contributors: "ownership check", explicitly *not* a contradiction. The interview kit turns this into a question for the interview. Her interview is booked in the coming days. |
| 5:30 | Imran | **My interviews** | Upcoming interviews with the kit ready, past ones with scorecards submitted. Open an upcoming one: the kit questions tied to the rubric anchors. Interviewers see references and only the candidates in the interview stages, never the ranking. |
| 6:30 | Usman | CV-000013 (B4): **Decision**, **Notes** | The decision packet puts the CV evidence beside the interview scores per dimension. The panel is split (strong yes against no) and the team note says so. A decision needs a written reason, and one that goes against the panel's majority must say so. Do not decide; leave it for questions. |
| 7:30 | Nadia (admin) | **Approvals** | The offer for CV-000006 (B2), proposed by Mehwish. An offer needs a second person: an admin who is not the proposer. Approve it live. Then open CV-000003 (B1): the offer was sent, its letter is a PDF, and the candidate accepted (stage *hired*). |
| 8:30 | Nadia | **Review requests**, then B3's status link | CV-000010 (B3) was rejected after the interviews and asked for a human review. Open her status link (from the credentials file) in a private window: the approved feedback (two strengths, two areas to develop) and the pending review. Back as Nadia, the review can be upheld or changed with a written response the candidate sees. |
| 9:15 | candidate (no login) | B6's status link | B6 is invited but has not booked: book one of the open slots live. Back in Imran's **My interviews**, the new interview appears. |
| 9:45 | Nadia | **Fairness** | Voluntary self-identification is kept apart from scoring. With 25 candidates every group is under 10 people, so the report suppresses them ("insufficient sample"); that is the privacy rule working. For a report with numbers, see "Adding the fairness demo" below. |

### What is where

| Code | Reference | Job | Stage | Shows |
|------|-----------|-----|-------|-------|
| B1 | CV-000003 | Backend | hired | strong match, verified repository, offer accepted |
| B2 | CV-000006 | Backend | decision_pending | offer waiting for an admin |
| B3 | CV-000010 | Backend | rejected | feedback approved, open review request |
| B4 | CV-000013 | Backend | interviewed | split panel, team note, decision packet |
| B5 | CV-000014 | Backend | interview_scheduled | ownership check, kit question, booking this week |
| B6 | CV-000017 | Backend | shortlisted | invited, open slots to book live |
| B7 | CV-000021 | Backend | screened | must-have gap (no SQL evidence) |
| B10 | CV-000023 | Backend | screened | contradicted date |
| D4 | CV-000009 | Data Analyst | on_hold | split panel, on hold |
| D6 | CV-000016 | Data Analyst | screened | insufficient evidence (low coverage) |
| F2 | CV-000007 | Frontend | interview_scheduled | strong match, booking this week |
| F4 | CV-000011 | Frontend | screened | must-have at level 1 |

The rest fill out the rankings: rejections at shortlisting with reasons (B8, B9, D7, F6), further
bookings this week (D2, D3), a shortlisted candidate not yet invited (D5), another invited one
(F3), interview rejections with feedback (D1, F1) and candidates still to decide.

### Questions that come up

- *Did the model score these?* No. The demo levels were set by the seed script and run through
  the real aggregation, ranking, kit, packet and feedback code; each assessment says so in its
  notes. Click **Re-assess** with Ollama running to show a live assessment of the same CV.
- *Where do the "online" verification results come from?* They are recorded results written by
  the seed (each says so); no request was made. The date checks are real.
- *Can a recruiter see self-identification answers?* No: only aggregates, for admins, with
  groups under 10 suppressed.

## Resetting the demo

The demo is meant to be thrown away. To start again, delete the demo database, migrate and seed.
The seed refuses to write into a database that already has the demo (it says so and writes
nothing), and refuses a database with real jobs unless `--force` is given.

Linux or macOS (with `DATABASE_URL=sqlite:///./data/demo.db` as above):

```bash
rm -f data/demo.db
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.seed_demo --yes
```

Windows:

```powershell
Remove-Item data\demo.db -ErrorAction SilentlyContinue
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m scripts.seed_demo --yes
```

Docker (this deletes the whole Docker database, the uploads and the downloaded model):

```bash
docker compose down -v
docker compose up -d
docker compose exec backend python -m scripts.seed_demo --yes
```

To keep the downloaded model, remove only the database volume instead:
`docker compose down`, `docker volume rm cvere_pgdata cvere_cvere-data` (the prefix is the
name of the folder the compose file is in; `docker volume ls` lists them), then `up -d` and seed.

Each run writes new passwords and status links to `data/demo_credentials.txt`. The demo CVs are
in `data/uploads/synthetic-demo/` and are overwritten by the next seed; offer letters are in
`data/offers/`.

### Adding the fairness demo

`scripts/seed_fairness_demo.py` adds a fourth job with 66 synthetic applications that shows the
fairness report with real numbers and a flag. It can share the demo database; it sees the G2
jobs as non-demo jobs, so give it `--force`:

```bash
.venv/bin/python -m scripts.seed_fairness_demo --yes --force
```

[fairness.md](fairness.md) explains how to read the report.
