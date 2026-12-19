import config  # noqa: F401  (sets the paths)
import meta
import stats
from common import *
from docgen import DIAG, Doc, build_with_toc


def status_word(status):
    s = status.lower()
    return "Done" if s.startswith("impl") else ("Partial" if s.startswith("partial") else "Planned")


def make(pages):
    d = Doc("Software Requirements Specification", "SRS")
    d.cover(
        "Software Requirements Specification (SRS)",
        DATE,
        [("DOCUMENT", "Software Requirements Specification\nVersion 2.0")] + COVER,
    )
    d.toc_placeholder()
    # ---------- version history
    d.heading("Version history")
    d.table(
        ["Version", "Date", "Author", "Change"],
        [
            [
                "0.1",
                "FYDP-I proposal",
                "Team",
                "Problem, objectives and modules M1 to M10 defined in the proposal",
            ],
            [
                "1.0",
                "5 Nov 2026",
                "M. Musab Abdullah",
                "First SRS written from the implemented system: FR-01 to FR-75, NFR-01 to NFR-32",
            ],
            [
                "1.1",
                "7 Nov 2026",
                "M. Musab Abdullah",
                "NFR-06 (blinding) recorded as met after the blinding check",
            ],
            [
                "1.2",
                "1 Dec 2026",
                "Abdul Rehman",
                "M3 parsing requirements updated (sections, links, reconciliation)",
            ],
            [
                "1.3",
                "15 Dec 2026",
                "M. Musab Abdullah",
                "Word and image CVs and the CV security layer (FR-76 to FR-83); M2 receiver, parser, bounded hybrid and trace (FR-84 to FR-88, NFR-33); planned orchestration (FR-89 to FR-96)",
            ],
            [
                "2.0",
                "17 Dec 2026",
                "Team",
                "After the advisors' review: priorities, stakeholder sources, objectives, use cases and test case links added to every requirement; module key, module summary and counts; constraints table; literature review moved into this document. Every FR now has a status: rule-based baselines (FR-14, FR-15, FR-20, FR-24 to FR-35) are Partial and not counted as done; v1.0 to v2.0 comparison; clickable contents",
            ],
        ],
        [0.6, 1.0, 1.3, 3.6],
        "SRS version history (taken from the repository history of docs/srs.md)",
        align="ccll",
    )
    # ---------- 1
    d.page_break()
    d.heading("1. Introduction")
    d.heading("1.1 Purpose", 2)
    d.p(
        "This document specifies what CVere shall do and the quality it shall have. Every requirement has an identifier, a priority, a stakeholder source, an objective, a use case and the test cases that verify it. It is the reference for the Software Design Specification (SDS) and the Test Plan."
    )
    d.heading("1.2 Scope", 2)
    d.p(
        "CVere is a hiring pipeline for one organisation. Software agents gather and check evidence about candidates; people make every decision. It runs on the organisation's own machine with a local language model."
    )
    d.table(
        ["Stage", "What happens", "Modules"],
        [
            [
                "1. Job posting",
                "Recruiter writes a job; the local model drafts a weighted rubric; the recruiter edits and approves it; the job is published.",
                "M1, M2",
            ],
            [
                "2. Application",
                "Candidate applies with a PDF, Word or image CV; the file is checked, then parsed into a profile with links.",
                "M1, M3",
            ],
            [
                "3. Screening",
                "Claims are extracted, checked against public sources, blinded and scored against the rubric with citations.",
                "M4, M5",
            ],
            [
                "4. Shortlisting",
                "Candidates ranked with uncertainty bands, tiers and a suggested shortlist; the recruiter decides.",
                "M6",
            ],
            [
                "5. Scheduling",
                "Interview stages planned; shortlisted candidates invited; slots booked.",
                "M7",
            ],
            [
                "6. Interview",
                "Interviewers use a tailored kit and submit independent scorecards.",
                "M7",
            ],
            [
                "7. Decision and offer",
                "Decision packet; four-eyes offer approval; offer letter, feedback and human review.",
                "M8",
            ],
            [
                "All stages",
                "Fairness monitoring; recruiter workspace, login and roles; background job queue.",
                "M9, M10, Platform",
            ],
        ],
        [1.3, 4.4, 0.9],
        "Pipeline stages in scope",
    )
    d.p(
        "The modules are referred to by their codes (M1 to M10, Platform, Orchestration) in the rest of this document, the SDS and the Test Plan:",
        size=10.5,
    )
    d.table(
        ["Code", "Module", "What it does", "Stage"],
        [[mid, name, meta.MODULE_DESC[mid], stage] for mid, name, _, stage in meta.MODULES],
        [0.95, 1.85, 3.25, 0.55],
        "Module key: what M1 to M10, Platform and Orchestration stand for",
        align="cllc",
        first_bold=True,
    )
    d.p(
        "**Why Platform is a module of its own:** the job queue does not belong to one stage. M2 to M8 hand their slow work to it (parsing, rubric generation, verification, assessment, ranking, interview kits and offer expiry), and it calls them back; it holds no hiring logic. Making it a shared module keeps retries, timeouts and restart recovery in one place (FR-73 to FR-75) instead of repeating them in every module.",
        size=10.5,
    )
    d.p(
        "**Out of scope:** sending email (the system produces the text and links), integration with other applicant tracking systems, payroll and onboarding, and any automatic rejection of a candidate.",
        size=10.5,
    )
    d.heading("1.3 Objectives", 2)
    cnt = collections.Counter()
    for k, v in meta.FRMETA.items():
        cnt[v[2]] += 1
    for k, v in meta.NFROBJ.items():
        cnt[v] += 1
    d.table(
        ["ID", "Objective", "Requirements"],
        [[o, t, str(cnt[o])] for o, t in meta.OBJECTIVES],
        [0.7, 4.9, 1.0],
        "Project objectives and the number of requirements traced to each",
        align="clc",
    )
    d.heading("1.4 Definitions and abbreviations", 2)
    d.table(
        ["Term", "Meaning"],
        [
            [
                "Agent",
                "A package under agents/ that does one task (rubric, parsing, scoring, verification, ranking, interview kit, decision packet)",
            ],
            [
                "Rubric, dimension, anchor",
                "Job criteria: 3 to 8 weighted dimensions, each with five anchors describing levels 1 to 5",
            ],
            [
                "Claim, verdict",
                "A factual statement from the CV; its verdict is supported, partly supported, contradicted, unverifiable or unchecked",
            ],
            [
                "Level, null",
                "Score 1 to 5 on a dimension; null means insufficient evidence and is never level 1",
            ],
            [
                "fit_adjusted, coverage",
                "Coverage adjusted fit on 0 to 100; coverage is the rubric weight that received a level",
            ],
            [
                "Blinding",
                "Removing name, contact details, gender words and pronouns before text reaches the model",
            ],
            [
                "Four-eyes approval",
                "An offer proposed by one person is approved by a different admin",
            ],
            [
                "Impact ratio",
                "A group's selection rate divided by the highest group's rate (four-fifths rule)",
            ],
            ["MVS", "Minimum viable system: the system demonstrated at the Mid Defense"],
            [
                "FR, NFR, UC, TC",
                "Functional requirement, non-functional requirement, use case, test case",
            ],
            [
                "LLM, OCR, SSRF, CSRF",
                "Large language model; optical character recognition; server side request forgery; cross site request forgery",
            ],
        ],
        [1.7, 4.9],
        "Definitions",
    )
    d.heading("1.5 References", 2)
    d.bullets(
        [
            "ISO/IEC/IEEE 29148:2018 Requirements engineering (structure of this SRS)",
            "IEEE 1016-2009 Software design descriptions (structure of the SDS)",
            "IEEE 829-2008 Software and system test documentation (structure of the Test Plan)",
            "CVere Software Design Specification v2.0 and Test Plan v2.0 (this submission)",
            "Repository github.com/M-Musab-A-23/cvere: docs/traceability.md lists every test function per requirement",
        ],
        size=10.5,
    )
    # ---------- 2
    d.heading("2. Overall description")
    d.heading("2.1 Product perspective", 2)
    d.p(
        "CVere is a self-contained web application: a React frontend, a FastAPI backend with background workers, a database and a local model server (Ollama). The only outside services are the public sources used to verify credentials, and only in online verification mode."
    )
    d.figure(
        DIAG + "context.png",
        "System context: users, CVere and the systems it uses",
        width=6.46,
        max_h=6.0,
    )
    d.heading("2.2 Modules", 2)
    pm = stats.per_module()
    nfr_mod = stats.nfr_by_module()
    tot = stats.totals()
    rows = []
    for mid, name, owner, stage in meta.MODULES:
        v = pm[mid]
        pr = collections.Counter(meta.FRMETA[i][0] for i in v["ids"])
        rows.append(
            [
                mid,
                name,
                owner.replace("Muhammad ", "M. "),
                str(v["fr"]),
                str(len(nfr_mod.get(mid, []))),
                f"{pr['M']} / {pr['S']} / {pr['C']}",
                str(v["impl"]),
                str(v["partial"]) if v["partial"] else "-",
                str(v["planned"]) if v["planned"] else "-",
            ]
        )
    rows.append(
        [
            "",
            "Total",
            "",
            str(tot["fr"]),
            "33",
            "",
            str(tot["impl"]),
            str(tot["partial"]),
            str(tot["planned"]),
        ]
    )
    d.table(
        [
            "ID",
            "Module",
            "Owner",
            "FR",
            "NFR",
            "M/S/C",
            "Done",
            "Partial",
            "Planned",
        ],
        rows,
        [0.8, 1.75, 1.3, 0.4, 0.45, 0.75, 0.5, 0.55, 0.6],
        "Modules, owners, requirement counts and FR status at the Mid Defense",
        align="cllcccccc",
        first_bold=True,
    )
    d.p(
        f"**M/S/C:** Must / Should / Could. **Done** counts only requirements that work as specified. **Partial** requirements have a tested rule-based or formula-based baseline, but the LLM-driven version the project aims for is not built, so they are not counted as complete (Section 4.0). An NFR can apply to several modules, so the NFR column adds up to more than 33. In total {tot['impl']} of {tot['fr']} FRs are done, {tot['partial']} are partial and {tot['planned']} are planned; all 33 NFRs are verified.",
        size=10,
    )
    v1 = stats.v1_by_module()
    rows = []
    for mid, name, *_ in meta.MODULES:
        a, b = v1[mid], pm[mid]["fr"]
        rows.append(
            [mid, name, str(a), str(b), f"+{b - a}" if b > a else "-", str(pm[mid]["impl"])]
        )
    rows.append(["", "Total FR", "75", str(tot["fr"]), f"+{tot['fr'] - 75}", str(tot["impl"])])
    rows.append(["", "Total NFR", "32", "33", "+1", "33"])
    d.table(
        ["ID", "Module", "FR in v1.0", "FR in v2.0", "Change", "Done in v2.0"],
        rows,
        [0.9, 2.6, 0.8, 0.8, 0.7, 0.85],
        "Requirements in SRS version 1.0 (5 Nov 2026) and version 2.0 (this document)",
        align="clcccc",
        first_bold=True,
    )
    d.p(
        f"Version 1.0 had 75 FRs and 32 NFRs and counted every FR as implemented. Version 2.0 adds the Word and image CV and CV security requirements (M1 and M3, FR-76 to FR-83), the M2 receiver, parser, bounded hybrid and trace (FR-84 to FR-88, NFR-33) and the planned orchestration (FR-89 to FR-96). It also stops counting rule-based baselines as done: {tot['partial']} FRs of M4, M5 and M6 that version 1.0 counted as implemented are now Partial. So the requirements grew from 75 to {tot['fr']} FRs while the number done went from 75 to {tot['impl']}.",
        size=10,
    )
    d.p(
        "Owners designed their modules; the first implementation of the whole pipeline was written by Muhammad Musab Abdullah so that it ran end to end early, and each owner is now improving their modules (for example the M2 hybrid generator by Abdul Manan and the M3 security layer by Abdul Rehman).",
        size=10,
    )
    d.figure(DIAG + "chart_fr_per_module.png", "Functional requirements per module", width=6.0)
    d.heading("2.3 Stakeholders and user classes", 2)
    d.table(
        ["Stakeholder", "Role in CVere", "Main needs"],
        [
            [
                "Candidate",
                "Member of the public, no account; careers site and a secret status link",
                "Apply simply, know the status, book interviews, answer an offer, get feedback, ask for a human review",
            ],
            [
                "Recruiter",
                "Staff who run hiring",
                "Ranked, explained candidates; control of every decision",
            ],
            [
                "Interviewer",
                "Staff on interview panels; only their stages, never identities",
                "A kit tailored to the candidate; independent scorecards",
            ],
            [
                "Admin",
                "Responsible for the system",
                "Users, offer approval, fairness report, retries",
            ],
            [
                "Advisor",
                "Dr. Syed Imran Ali, Prof. Maajid Maqbool",
                "Full pipeline from posting to offer; credential verification; verifiable claims",
            ],
            [
                "Evaluation committee",
                "FYDP evaluators",
                "Offline system on a self hosted model; measured results",
            ],
            [
                "Fairness and legal",
                "Hiring organisation, regulators",
                "No automated decisions, privacy of candidate data, monitored outcomes",
            ],
        ],
        [1.3, 2.4, 2.9],
        "Stakeholders and user classes",
    )
    d.heading("2.4 Operating environment and constraints", 2)
    d.table(
        ["Item", "Requirement or constraint"],
        [
            [
                "Runtime",
                "Python 3.11 or newer (CI 3.13); Node 20 or newer (CI 22); Windows or Linux",
            ],
            [
                "Model",
                "Self hosted Ollama, default qwen2.5:3b; one call at a time; no external AI service",
            ],
            [
                "Database",
                "SQLite by default or PostgreSQL 16; schema only by Alembic migrations; enumerations as checked strings",
            ],
            [
                "Hardware",
                "Reference laptop with 8 GB RAM; models larger than about 3B need the lab GPU",
            ],
            [
                "Network",
                "Works offline (verification off or offline); online verification reaches GitHub, Crossref, arXiv only",
            ],
            [
                "Storage",
                "CVs, offers, caches and model weights under data/ and models/, never in version control",
            ],
            ["Client", "Current desktop or mobile browser; layouts checked at 360 px"],
        ],
        [1.3, 5.3],
        "Operating environment and design constraints",
    )
    d.heading("2.5 Assumptions and dependencies", 2)
    d.bullets(
        [
            "Ollama is installed and the model pulled; when it is not reachable every model based function falls back to a rule based method.",
            "Scanned PDFs and images are read only when an OCR engine (Tesseract) is installed; otherwise the upload is refused with a clear message.",
            "GitHub, Crossref and arXiv keep their public APIs (GitHub allows 60 requests an hour without a token).",
            "The labelled evaluation sets are synthetic and written by the team, so accuracy figures describe the pipeline on clearly different candidates, not real applicants.",
        ],
        size=10.5,
    )
    # ---------- 3
    d.heading("3. Requirements overview")
    d.heading("3.1 How the requirements were derived and validated", 2)
    d.table(
        ["Source", "How input was gathered", "Examples"],
        [
            [
                "Advisor",
                "Proposal and progress meetings",
                "Full pipeline to offer (FR-39 to FR-59); credential verification named generically (FR-24 to FR-29)",
            ],
            [
                "Evaluation committee",
                "Proposal defense feedback",
                "Offline, self hosted model (NFR-01, NFR-32); every model function has a fallback (NFR-24)",
            ],
            [
                "Recruiters (user class)",
                "Hiring workflow analysis; an HR professional consulted on the product",
                "Ranking with reasons, shortlist control, workspace (FR-30 to FR-38, FR-67 to FR-71)",
            ],
            [
                "Candidates (user class)",
                "Apply flow and status needs",
                "Word and image CVs (FR-76), status page (FR-10), booking (FR-42), review (FR-59)",
            ],
            [
                "Fairness and legal",
                "Literature on hiring bias; four-fifths rule",
                "Blinding (FR-16), no automatic rejection (NFR-07), fairness report (FR-61, FR-62)",
            ],
            [
                "Security review",
                "Threat model of CV uploads and prompt injection",
                "FR-77 to FR-80, NFR-13 to NFR-17",
            ],
        ],
        [1.4, 2.1, 3.1],
        "Sources of the requirements",
    )
    d.p(
        "**Validation.** Requirements were reviewed with the advisors at each milestone, each has a measurable acceptance criterion (turned into test cases in the Test Plan), and 117 of the 121 requirements of the MVS (88 FRs, of which 15 are partial, and 33 NFRs) are checked by automated tests that run on every change; the other 4 by inspection, demonstration or evaluation.",
        size=10.5,
    )
    d.heading("3.2 Prioritisation", 2)
    d.p(
        "Priorities follow MoSCoW: **Must** (the MVS cannot be demonstrated or would be unsafe without it), **Should** (important, a workaround exists), **Could** (optional, off by default or a convenience).",
        size=10.5,
    )
    fr_pr = collections.Counter(v[0] for v in meta.FRMETA.values())
    nf_pr = collections.Counter(meta.NFRPRI.values())
    d.table(
        ["Type", "Total", "Must", "Should", "Could", "Done", "Partial", "Planned"],
        [
            [
                "Functional",
                str(len(meta.FRMETA)),
                str(fr_pr["M"]),
                str(fr_pr["S"]),
                str(fr_pr["C"]),
                str(stats.totals()["impl"]),
                str(stats.totals()["partial"]),
                str(stats.totals()["planned"]),
            ],
            [
                "Non-functional",
                "33",
                str(nf_pr["M"]),
                str(nf_pr["S"]),
                str(nf_pr.get("C", 0)),
                "33",
                "0",
                "0",
            ],
            [
                "Total",
                "129",
                str(fr_pr["M"] + nf_pr["M"]),
                str(fr_pr["S"] + nf_pr["S"]),
                str(fr_pr["C"] + nf_pr.get("C", 0)),
                str(stats.totals()["impl"] + 33),
                str(stats.totals()["partial"]),
                str(stats.totals()["planned"]),
            ],
        ],
        [1.3, 0.65, 0.65, 0.65, 0.65, 0.7, 0.7, 0.7],
        "Requirements by type, priority and status",
        align="lccccccc",
        first_bold=True,
    )
    # ---------- 4 FR
    d.heading("4. Functional requirements")
    d.p(
        "Grouped by module. **Pri.**: M = Must, S = Should, C = Could. **TC**: the test cases in the Test Plan that verify the requirement; their acceptance conditions are listed there. **Status**: Done, Partial or Planned, as defined in Section 4.0.",
        size=10,
    )
    d.heading("4.0 Requirement status: what counts as done", 2)
    d.bullets(
        [
            "**Done:** the requirement works as specified. Where it is an agent task, the agent uses the local model. Deterministic code counts as done only where the requirement itself is deterministic: storage, roles, scheduling, statistics, security checks and guardrails.",
            "**Partial (rule-based):** a rule-based or formula-based baseline works and its tests pass, but the LLM-driven version the project aims for is not built. Partial requirements are **not counted as complete**.",
            "**Planned:** specified for FYDP-II, not built (FR-89 to FR-96).",
        ],
        size=10.5,
    )
    d.table(
        ["ID", "Module", "What runs today (rule-based)", "LLM-driven version (FYDP-II)"],
        [[k, D[k]["module"], a, b] for k, (a, b) in meta.PARTIAL.items()],
        [0.55, 0.5, 2.6, 2.95],
        f"The {len(meta.PARTIAL)} partial requirements and the version that will complete them",
        size=9,
        align="ccll",
        first_bold=True,
    )
    for mid, name, owner, stage in meta.MODULES:
        ids = fr_ids(mid)
        d.heading(f"4.{meta.MODULES.index((mid, name, owner, stage)) + 1} {mid}: {name}", 2)
        rows = [
            [
                k,
                strip_md(D[k]["text"])
                .replace("The system shall ", "Shall ")
                .replace("the system shall ", "shall "),
                meta.FRMETA[k][0],
                src(meta.FRMETA[k][1]),
                f"{meta.FRMETA[k][2]}\n{UC_OF.get(k, '')}".strip(),
                tc_range(k),
                status_word(D[k]["status"]),
            ]
            for k in ids
        ]
        d.table(
            ["ID", "Requirement", "Pri.", "Source", "Obj. / UC", "TC", "Status"],
            rows,
            [0.6, 2.6, 0.45, 0.85, 0.65, 0.85, 0.7],
            f"{mid} functional requirements ({len(ids)}){' : planned for FYDP-II' if mid == 'Orchestration' else ''}",
            size=8.5,
            align="clclclc",
            first_bold=True,
        )
    # ---------- 5 NFR
    d.heading("5. Non-functional requirements")
    d.p(
        "Each NFR has a measurable acceptance criterion. All 33 are verified for the MVS (Test Plan, Section 6).",
        size=10,
    )
    for i, cat in enumerate(CATS):
        ids = nfr_ids(cat)
        d.heading(f"5.{i + 1} {cat}", 2)
        rows = [
            [
                k,
                strip_md(D[k]["text"]),
                strip_md(D[k]["accept"]),
                meta.NFRPRI[k][0],
                src(meta.NFRSRC[k]),
                tc_range(k),
            ]
            for k in ids
        ]
        d.table(
            ["ID", "Requirement", "Measure (acceptance)", "Pri.", "Source", "TC"],
            rows,
            [0.55, 2.45, 2.3, 0.35, 0.75, 0.75],
            f"{cat} requirements",
            size=8.5,
            align="cllccl",
            first_bold=True,
        )
    # ---------- 6 constraints
    d.heading("6. Security, privacy, legal and ethical constraints")
    d.table(
        ["Constraint", "Requirements", "How it is validated"],
        [
            [
                "No candidate data to an external AI service",
                "NFR-01, NFR-32",
                "Inspection of the model client and dependencies; runs offline on the reference laptop",
            ],
            [
                "No automated hiring decision; a person decides",
                "NFR-07, FR-37, FR-54, FR-55",
                "Tests prove no code path rejects; offers need a second admin",
            ],
            [
                "Identity hidden from the model and by default from people",
                "FR-16, FR-38, NFR-06",
                "Blinding check: 168 of 168 prompts byte identical after name and pronoun swaps",
            ],
            [
                "Demographic data used only for aggregate monitoring",
                "FR-60, NFR-03, NFR-09",
                "Static test: no scoring, ranking or decision code reads the table; groups under 10 suppressed",
            ],
            [
                "Consent and data rights",
                "FR-08 (consent v4), privacy endpoints",
                "Consent stored with time and version; export and deletion tested",
            ],
            [
                "Untrusted CV content cannot steer the model",
                "FR-77 to FR-80",
                "36 M3 test cases; synthetic stress set of 15 CVs; documented limits",
            ],
            [
                "Account and session security",
                "NFR-04, NFR-13 to NFR-15",
                "Hashing, CSRF, rate limits and a permission matrix tested on every route",
            ],
            [
                "Outbound requests safe",
                "NFR-02, NFR-16",
                "SSRF protection on every redirect hop; no personal data in requests",
            ],
        ],
        [2.2, 1.5, 2.9],
        "Constraints and their validation",
    )
    # ---------- 7 interfaces
    d.heading("7. External interfaces")
    d.table(
        ["Interface", "Description"],
        [
            [
                "User interfaces",
                "Careers site and status page (candidates); sign in; recruiter workspace: dashboard, jobs and rubric, applications, ranking, board, candidate page, interviews, approvals; admin: users, fairness, activity",
            ],
            [
                "REST API",
                "114 operations under /api, JSON; 202 with queue position for slow work; 409 invalid state, 422 validation, 401 no session, 403 role; OpenAPI at /docs",
            ],
            [
                "Model server",
                "Ollama HTTP API at LLM_BASE_URL; JSON answers validated against a schema; 2 retries on 5xx",
            ],
            [
                "Public sources",
                "api.github.com, api.crossref.org, export.arxiv.org and the candidate's links (LinkedIn never fetched); 10 s timeout, 1 MB limit, 2 redirects",
            ],
            [
                "Files",
                "CV upload (PDF, Word, PNG, JPEG), offer letter PDF, ICS calendar files, CSV export",
            ],
        ],
        [1.4, 5.2],
        "External interfaces",
    )
    # ---------- 8 traceability
    d.heading("8. Traceability summary")
    d.p(
        "Objectives trace to requirements (Sections 4 and 5), requirements to use cases (SDS Section 3), design components (SDS Sections 2 and 9) and test cases (Test Plan Sections 5 to 7). The full requirement to test function matrix is docs/traceability.md in the repository.",
        size=10.5,
    )
    rows = []
    sds_sec = {
        "M1": "3, 4, 5.1",
        "M2": "5.2",
        "M3": "5.3",
        "M4": "5.4, 6",
        "M5": "5.5, 6",
        "M6": "6",
        "M7": "5.6",
        "M8": "5.6",
        "M9": "6, 7",
        "M10": "4, 7",
        "Platform": "5.7",
        "Orchestration": "10",
    }
    code = {
        "M1": "routers/jobs.py, public.py, applications.py",
        "M2": "agents/rubric/",
        "M3": "agents/parsing/, pdf_safety, docx_safety, image_cv",
        "M4": "agents/assessment/",
        "M5": "agents/verification/",
        "M6": "agents/ranking/, ranking_service",
        "M7": "agents/interview/, scheduling, scorecards",
        "M8": "agents/decision/, decision and offer services",
        "M9": "backend/app/fairness/",
        "M10": "routers/ (workspace), auth, access, frontend/",
        "Platform": "queue_service, worker, handlers",
        "Orchestration": "planned",
    }
    for mid, name, owner, stage in meta.MODULES:
        ids = fr_ids(mid)
        ucs = sorted({UC_OF[k] for k in ids if k in UC_OF})
        n = sum(len(TC_OF[k]) for k in ids)
        rows.append(
            [
                mid,
                f"{ids[0]} to {ids[-1]}" if len(ids) > 1 else ids[0],
                ", ".join(ucs),
                sds_sec[mid],
                code[mid],
                str(n),
            ]
        )
    d.table(
        ["Module", "FR", "Use cases", "SDS section", "Code", "TCs"],
        rows,
        [0.8, 1.0, 1.4, 0.7, 2.1, 0.5],
        "Requirements to use cases, design, code and test cases",
        size=8.5,
        first_bold=True,
        align="lllllc",
    )
    # ---------- appendix A literature
    d.page_break()
    d.heading("Appendix A. Literature review")
    d.p(
        "The requirements respond to five bodies of work. Sources were checked against their publisher or arXiv page.",
        size=10.5,
    )
    d.table(
        ["Area", "Key work", "Finding", "How CVere responds (requirements)"],
        [
            [
                "LLM resume screening",
                "Lo et al., CVPR Workshops 2025 [1]; Vaishampayan et al., NAACL Findings 2025 [2]",
                "Multi-agent scoring with explanations; human and model ratings are not interchangeable",
                "Rubric anchored levels with cited claims; a person decides (FR-17 to FR-21, NFR-07); B3 rebuild of [1] as a baseline",
            ],
            [
                "Bias in AI hiring",
                "Raghavan et al., FAT* 2020 [3]; Wilson and Caliskan, AIES 2024 [4]; Iso et al., NAACL 2025 [5]",
                "Vendors rarely report bias measurement; white names preferred in 85.1% of comparisons",
                "Blinding (FR-16, NFR-06), fairness report with four-fifths flag (FR-61, FR-62)",
            ],
            [
                "CV parsing",
                "LayoutLM, KDD 2020 [6]; Docling 2024 [7]",
                "Layout models need labelled data; hosted parsers send data out",
                "Local rule first parser with model structuring and grounding (FR-11 to FR-13, FR-82)",
            ],
            [
                "Prompt injection",
                "Greshake et al., AISec 2023 [8]; Liu et al., USENIX Security 2024 [9]",
                "Instructions hidden in retrieved data steer models; no defence is complete",
                "Hidden text and instruction quarantine, link blocking (FR-77 to FR-80)",
            ],
            [
                "Agent orchestration",
                "ReAct, ICLR 2023 [10]; multiagent debate, ICML 2024 [11]; AgentVerse [12]; Magentic-One [13]",
                "Tools and planners improve reliability at the price of more calls",
                "Bounded critic loop (FR-86); planned supervisor (FR-89 to FR-96)",
            ],
            [
                "Local market",
                "Rozee.pk (RozeeGPT), Mustakbil, Qureos",
                "Hosted products",
                "Runs on the organisation's machine; Urdu CVs (FR-82)",
            ],
        ],
        [1.0, 1.9, 1.7, 2.0],
        "Literature review summary",
        size=8.5,
    )
    refs = [
        'F. P.-W. Lo et al., "AI Hiring with LLMs: A Context-Aware and Explainable Multi-Agent Framework for Resume Screening," CVPR Workshops, 2025, arXiv:2504.02870.',
        'S. Vaishampayan et al., "Human and LLM-Based Resume Matching: An Observational Study," Findings of ACL: NAACL 2025.',
        'M. Raghavan, S. Barocas, J. Kleinberg and K. Levy, "Mitigating Bias in Algorithmic Hiring: Evaluating Claims and Practices," ACM FAT* 2020.',
        'K. Wilson and A. Caliskan, "Gender, Race, and Intersectional Bias in Resume Screening via Language Model Retrieval," AAAI/ACM AIES, 2024.',
        'H. Iso, P. Pezeshkpour, N. Bhutani and E. Hruschka, "Evaluating Bias in LLMs for Job-Resume Matching: Gender, Race, and Education," NAACL 2025 Industry Track.',
        'Y. Xu et al., "LayoutLM: Pre-training of Text and Layout for Document Image Understanding," ACM KDD 2020.',
        'C. Auer et al., "Docling Technical Report," 2024, arXiv:2408.09869.',
        'K. Greshake et al., "Not What You\'ve Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection," ACM AISec 2023.',
        'Y. Liu, Y. Jia, R. Geng, J. Jia and N. Z. Gong, "Formalizing and Benchmarking Prompt Injection Attacks and Defenses," USENIX Security 2024.',
        'S. Yao et al., "ReAct: Synergizing Reasoning and Acting in Language Models," ICLR 2023.',
        'Y. Du et al., "Improving Factuality and Reasoning in Language Models through Multiagent Debate," ICML 2024.',
        'W. Chen et al., "AgentVerse: Facilitating Multi-Agent Collaboration and Exploring Emergent Behaviors," ICLR 2024.',
        'A. Fourney et al., "Magentic-One: A Generalist Multi-Agent System for Solving Complex Tasks," 2024, arXiv:2411.04468.',
        'US EEOC, "Uniform Guidelines on Employee Selection Procedures," 29 CFR 1607 (four-fifths rule, 1607.4(D)).',
    ]
    for i, r in enumerate(refs):
        d.p(f"[{i + 1}] {r}", size=9.5, after=2)
    if pages is not None:
        d.fill_toc(pages)
    return d


if __name__ == "__main__":
    p = build_with_toc(make, str(config.OUT / "CVere_SRS_v2.0.docx"))
    print(len(p), "headings paged")
