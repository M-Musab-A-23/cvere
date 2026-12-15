# Project Plan and Progress

**CVere: Beyond Automation: Leveraging Agentic AI to Optimize Talent Acquisition Pipelines**

Final Year Design Project, Bachelor of Software Engineering, SEECS, NUST.
Team: Muhammad Musab Abdullah, Abdul Manan, Abdul Rehman. Advisor: Dr. Syed Imran Ali.
Co-advisor: Prof. Maajid Maqbool. Status on 15 December 2026, three days before the Mid Defense.

## 1. Objective and scope

CVere is a hiring pipeline for one organisation: job posting, application, screening, ranking,
interviews, decision and offer, run on a local language model, with a person making every
decision. The scope and the requirements are in the [SRS](srs.md); the design is in the
[SDS](sds.md). The Mid Defense baseline is the minimum viable system (MVS) described in the
[baseline verification](baseline-verification.md).

## 2. Team and responsibilities

| Member | Responsibility |
|---|---|
| Muhammad Musab Abdullah | Platform and architecture, web application, job queue, M4 section agents, M6 ranking, M10 workspace; implementation of the modules the team designed together; documentation |
| Abdul Manan | M2 dynamic rubric generator, M3 CV parsing, M5 credential verification: design, then improvements on the implemented modules |
| Abdul Rehman | M1 job posting and portal, M7 interviews, M8 decision and offer, M9 fairness: design, then improvements on the implemented modules; the dynamic agent orchestration design |

The modules were designed by the member who owns them. The first implementation of the whole
system was written by Musab so that the pipeline would work end to end early; Manan and Rehman
are now improving the modules they own (for example the M2 hybrid pipeline, the M3 security
layer and the Word document support). The repository history reflects this: 1,053 commits by
Musab, 21 by Manan and 10 by Rehman, from 14 October 2026 to 15 December 2026.

## 3. Progress against the plan

| Milestone | Planned | Status |
|---|---|---|
| Proposal, feature matrix, market check | Semester start | Done |
| Architecture and database schema | October | Done (Alembic migrations on SQLite and PostgreSQL) |
| Stages 1 and 2: jobs, rubric, applications, CV parsing | October to November | Done |
| Stage 3: claims, verification, scoring | November | Done |
| Stages 4 to 7: ranking, interviews, decision, offer | November | Done |
| Fairness monitoring and recruiter workspace | November | Done |
| Evaluation and baselines B0 to B3 | November | Done (12 CV labelled set) |
| Hardening: CV security, Word and image input, Urdu | November to December | Done (M3 security layer merged 11 December) |
| M2 bounded hybrid and ablation | December | Done on a 5 JD live slice; larger run open |
| SRS, SDS, test plan, traceability | December | Done, version 1.1 on 15 December |
| Literature review, baseline verification, this plan | December | Done on 15 December |
| Mid Defense: 15 minute presentation, 5 minutes of questions, demonstration | 18 December | Presentation in preparation; demonstration follows the [demo guide](demo-guide.md) |

## 4. Tools and environment

| Area | Choice |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy, Alembic; SQLite for development, PostgreSQL 16 for deployment |
| Frontend | React, TypeScript, Vite; Vitest and Playwright |
| Model | Ollama with qwen2.5:3b, self hosted; no candidate data leaves the machine |
| CV input | pdfplumber, pypdfium2, defusedxml; an OCR engine is optional |
| Quality | ruff, pytest with coverage, commit hygiene check, gitleaks and dependency audit in CI |
| Collaboration | GitHub with pull requests, required checks and one review |
| Hardware | One laptop with 8 GB of RAM and no GPU is the reference machine |

## 5. Risks

| Risk | Likelihood | Effect | Handling | State |
|---|---|---|---|---|
| The 3B model is slow on a CPU (about 234 s to assess one CV; about 106 s to parse one with the model) | Certain | Long waits | A job queue, a fast rule based path (about 2.5 s per CV to parse), the model only where it adds value | Accepted and documented |
| No real CVs to evaluate on | High | Accuracy figures are optimistic | Evaluation is labelled synthetic data and says so; a consented set of real CVs is planned | Open |
| Prompt injection in CVs | Medium | A manipulated score | Hidden text and instruction removal, a validated model answer, a person decides ([m3-security.md](m3-security.md)) | Reduced, not removed |
| Bias in the model | Medium | Unfair ranking | Blinding of name, institution and pronouns; counterfactual probes; aggregate monitoring | Reduced, measured on synthetic data |
| Evaluators ask for a model that is trained or fine tuned by the team | Medium | Scope | The system works offline with a self hosted model; training is a candidate for the second semester | Open |
| The OCR engine is not bundled | Certain | Scanned CVs and images are refused without it | Documented in the SRS; the refusal message asks for a text based file | Accepted |
| Three members working in one repository | Medium | Conflicts and uneven history | Pull requests, required checks, one review | Controlled |
| Time before the defense | High | Unfinished documents | Documents brought up to date from the code, with the traceability matrix as the check | Done for the deliverables |

## 6. Planned work for the second semester

These items are planned and are not part of the system presented at the Mid Defense.

1. **Dynamic agent orchestration.** A supervisor that decides, from the rubric and the parsed CV,
   how many workers and which tools are needed, and builds them from a registry of capabilities
   (agent factory, MCP and API tools, a browser fallback), designed by Abdul Rehman. It is
   specified as FR-89 to FR-96 and in [SDS section 11](sds.md#11-planned-extension-dynamic-agent-orchestration),
   with a five phase roadmap of 17 to 30 days (provisional). The M2 bounded hybrid pipeline is the first step: it already has a trace,
   a time budget and a guard against worse revisions.
2. **Evaluation on real data.** A consented set of real CVs and postings for M3, M4 and M6; a
   larger M2 ablation (30 JDs, three runs per arm) to measure run to run variance.
3. **Model choice.** A comparison of small local models against qwen2.5:3b on the same labelled
   sets, and a decision on whether training or fine tuning is justified.
4. **Parser coverage.** Legacy `.doc` and RTF input, and a bundled OCR engine.
5. **Deployment.** A hardened Docker deployment, a sandboxed parse worker, and rate limits on the
   public form (listed as residual risks in [security.md](security.md)).

## 7. Deliverables for the Mid Defense

| Deliverable | Where |
|---|---|
| Software Requirements Specification | [srs.md](srs.md) |
| Software Design Specification | [sds.md](sds.md) |
| Literature review | [literature-review.md](literature-review.md) |
| Test plan and traceability matrix | [test-plan.md](test-plan.md), [traceability.md](traceability.md) |
| Baseline implementation verification | [baseline-verification.md](baseline-verification.md) |
| Project plan and progress | this document |
| Working MVS and demonstration | [demo-guide.md](demo-guide.md) |
| Version controlled repository | github.com/M-Musab-A-23/cvere |
