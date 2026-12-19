import config  # noqa: F401  (sets the paths)
import meta
from common import *
from docgen import DIAG, Doc, build_with_toc

UCN = len(meta.UC)


def make(pages):
    d = Doc("Software Design Specification", "SDS")
    d.cover(
        "Software Design Specification (SDS)",
        DATE,
        [("DOCUMENT", "Software Design Specification\nVersion 2.0")] + COVER,
    )
    d.toc_placeholder()
    d.defer = True
    d.chapter_pages = True
    d.heading("Version history")
    d.table(
        ["Version", "Date", "Author", "Change"],
        [
            [
                "1.0",
                "5 Nov 2026",
                "M. Musab Abdullah",
                "Context, composition, logical, information, interaction, state, algorithm and deployment views; design decisions",
            ],
            ["1.1", "7 Nov 2026", "M. Musab Abdullah", "Blinding check result recorded"],
            [
                "1.2",
                "1 to 4 Dec 2026",
                "Abdul Rehman",
                "M3 design: sections, link reconciliation, render and diff check, injection rules, career breaks, Urdu, image CVs, cited passages",
            ],
            [
                "1.3",
                "7 to 15 Dec 2026",
                "Abdul Manan, M. Musab Abdullah",
                "M2 bounded hybrid generator and ablation; planned dynamic agent orchestration (Section 10)",
            ],
            [
                "2.0",
                "17 Dec 2026",
                "Team",
                "After the advisors' review: every diagram rendered as a figure; use case model; architecture diagram; ER and dependency diagrams generated from the code; patterns, NFR design and decision tables; wide diagrams on landscape pages, long ones split, dependency table and data dictionary; rule-based baselines marked; clickable contents",
            ],
        ],
        [0.6, 1.1, 1.6, 3.3],
        "SDS version history",
        align="ccll",
    )
    # 1
    d.heading("1. Introduction")
    d.heading("1.1 Purpose and scope", 2)
    d.p(
        "This document describes how CVere is built to meet the SRS (version 2.0). It follows IEEE 1016: each section is a design viewpoint, shown with diagrams and tables. The design described is the one implemented in the repository and demonstrated at the Mid Defense; Section 10 describes the planned extension for FYDP-II."
    )
    d.heading("1.2 Design viewpoints in this document", 2)
    d.table(
        ["Viewpoint (IEEE 1016)", "Section", "Diagrams"],
        [
            [
                "Context and composition",
                "2",
                "Architecture, module dependencies (generated from the imports)",
            ],
            ["Use case model", "3", f"2 use case diagrams, {UCN} use case descriptions"],
            [
                "Logical and information",
                "4",
                "Class diagram, database overview and 4 ER diagrams (generated from the ORM models)",
            ],
            ["Interaction and state dynamics", "5", "3 sequence diagrams, 3 state diagrams"],
            [
                "Algorithm and module detail",
                "6",
                "M2 pipeline, modes and critic loop, M3 pipeline, verification merge",
            ],
            ["Quality attributes", "7", "NFR to design mechanism table"],
            ["Deployment", "8", "Laptop and lab GPU deployment diagrams"],
            ["Design rationale", "9", "Decisions with the alternatives considered"],
        ],
        [2.0, 0.8, 3.8],
        "Viewpoints, sections and diagrams",
        align="lcl",
    )
    d.heading("1.3 Design at a glance", 2)
    d.table(
        ["Item", "Value"],
        [
            [
                "Architecture style",
                "Layered web application with an asynchronous, queue driven agent pipeline",
            ],
            [
                "Frontend",
                "React and TypeScript single page app (careers site, status page, recruiter workspace)",
            ],
            [
                "Backend",
                "FastAPI: 27 routers, 114 operations; 17 domain services; persistent job queue with 2 worker lanes",
            ],
            [
                "Agents",
                "7 packages under agents/; every model answer validated against a schema; every model function has a fallback",
            ],
            [
                "Data",
                "29 tables (SQLAlchemy, Alembic migrations), SQLite or PostgreSQL 16; private file storage",
            ],
            ["Model", "Ollama, qwen2.5:3b, self hosted, one call at a time"],
        ],
        [1.6, 5.0],
        "Design summary",
    )
    # 2
    d.heading("2. Architecture")
    d.heading("2.1 Architecture diagram", 2)
    d.p(
        "The architecture diagram"
        + " at the end of this chapter"
        + " shows the layers from the browser to the agents, and the database, files and local model on the organisation's machine."
    )
    d.figure(
        DIAG + "architecture.png",
        "CVere architecture, from the browser to the data on the organisation's machine",
    )
    d.p(
        "Requests from the browser reach FastAPI routers, which check the session, the CSRF token and the role, then call domain services. Slow work (parsing, verification, assessment, ranking, rubric and kit generation) is written to the job queue and answered with 202; workers run the agents and chain the next job in the same transaction. Agents receive blinded text and return validated JSON. Data never leaves the machine except the read only verification requests.",
        size=10.5,
    )
    d.table(
        ["Concern", "How the architecture meets it", "Where it is tested"],
        [
            [
                "Security",
                "Session cookie and CSRF token, require_role on every staff route, login rate limits, security headers, SSRF-safe HTTP client, CV safety checks",
                "API and security tests, CV security tests (M3)",
            ],
            [
                "Privacy",
                "Blinded prompts, data stays on the organisation's machine, retention and deletion, consent version stored",
                "Blinding and retention tests",
            ],
            [
                "Fairness",
                "Names and protected data removed before scoring, M9 selection rates and impact ratios, counterfactual checks",
                "M9 and blinding tests",
            ],
            [
                "Reliability",
                "Persistent job queue with retries, timeouts and restart recovery; validated agent output with fallbacks",
                "Queue and worker tests, agent fallback tests",
            ],
            [
                "Quality",
                "pytest and Vitest on every change in CI, 95% coverage, ruff and type checks",
                "CI workflow",
            ],
        ],
        [1.0, 3.6, 2.0],
        "Cross-cutting concerns and where each is tested",
        size=9.5,
        first_bold=True,
    )
    d.heading("2.2 Architectural patterns", 2)
    d.table(
        ["Pattern", "Where", "Why (requirements)", "Alternative rejected"],
        [
            [
                "Layered architecture",
                "Presentation, API, service, agent and data layers",
                "Separation of concerns; each layer tested on its own (NFR-28, NFR-29)",
                "Logic in routers or pages: untestable without HTTP",
            ],
            [
                "Pipes and filters (job chain)",
                "parse, verify, assess, rank chained by the queue",
                "Each stage retried and recovered alone (FR-73, FR-74)",
                "One long synchronous request: times out, blocks the user (NFR-18)",
            ],
            [
                "Producer and consumer queue",
                "queue_jobs table, two worker lanes",
                "One model caller (NFR-21); priorities (NFR-20); restart safe (NFR-23)",
                "Celery and Redis: extra services on an 8 GB laptop",
            ],
            [
                "One agent per task",
                "agents/rubric, parsing, assessment, verification, ranking, interview, decision",
                "Small prompts a 3B model can follow; schema validated outputs (FR-18)",
                "One large agent; the B3 multi agent rebuild used 132 calls and ranked worse",
            ],
            [
                "Strategy",
                "Scoring modes (holistic, checklist, hybrid); Verifier interface; rubric modes",
                "Modes switched by settings; new verifiers added without changing callers (FR-17, FR-24, FR-86)",
                "Branches spread through the code",
            ],
            [
                "Graceful degradation (fallback)",
                "Keyword rubric, rule parser, keyword scoring, template kit",
                "Every function finishes without the model (NFR-24)",
                "Fail the job when the model is down",
            ],
            [
                "State machine",
                "One table of allowed stage moves; rubric and queue states",
                "Illegal moves return 409 (FR-54)",
                "Status changes scattered in endpoints",
            ],
            [
                "Functional core",
                "Ranking, packet, fairness statistics and rules as pure functions",
                "Tested at boundaries; rerun on cached answers (NFR-28)",
                "Rules inside database code",
            ],
            [
                "Role based access control and audit log",
                "require_role on every route; audit entry on every change",
                "NFR-12, NFR-15, FR-72",
                "Per page checks only",
            ],
        ],
        [1.35, 1.6, 2.05, 1.6],
        "Architectural and design patterns",
        size=8.5,
    )
    d.heading("2.3 Components and their requirements", 2)
    d.table(
        ["Component", "Responsibility", "Requirements", "Code"],
        [
            [
                "Careers site and status page",
                "Public pages: jobs, apply, booking, offer answer, feedback, review, self-identification",
                "FR-03, FR-08 to FR-10, FR-42 to FR-44, FR-57 to FR-60",
                "frontend/src/pages/candidate/",
            ],
            [
                "Recruiter workspace",
                "Dashboard, board, candidate page, jobs, rubric editor, ranking, interviews, approvals, admin",
                "FR-01, FR-07, FR-30 to FR-41, FR-67 to FR-71",
                "frontend/src/pages/app/",
            ],
            [
                "API routers and security",
                "Validation, sessions, CSRF, roles, rate limits, headers",
                "FR-64 to FR-66, NFR-13 to NFR-15",
                "backend/app/routers/, auth.py, access.py",
            ],
            [
                "Domain services",
                "Business rules per stage; audit entries",
                "FR-23, FR-29, FR-36 to FR-59",
                "backend/app/*_service.py",
            ],
            [
                "Job queue",
                "Priorities, lanes, chain, retries, restart recovery",
                "FR-73 to FR-75, NFR-20, NFR-21, NFR-23",
                "queue_service.py, worker.py, handlers.py",
            ],
            [
                "M2 rubric agent",
                "Posting receiver and parser, generation, critic, sparse gate, lint",
                "FR-04 to FR-07, FR-84 to FR-88",
                "agents/rubric/",
            ],
            [
                "M3 parsing agent and file safety",
                "Extraction, OCR, quarantine, links, structure, spans",
                "FR-11 to FR-13, FR-76 to FR-83",
                "agents/parsing/, pdf_safety.py, docx_safety.py, image_cv.py",
            ],
            [
                "M4 assessment agents",
                "Claims, blinding, section scoring, aggregation",
                "FR-14 to FR-23",
                "agents/assessment/",
            ],
            [
                "M5 verifiers",
                "GitHub, links, certificates, Crossref, arXiv, dates; merge table",
                "FR-24 to FR-29, NFR-16",
                "agents/verification/",
            ],
            [
                "M6 ranking",
                "Bands, tiers, ties, stability, explanations, shortlist",
                "FR-30 to FR-35",
                "agents/ranking/",
            ],
            [
                "M7 interview agent and services",
                "Kits, slots, bookings, ICS, scorecards",
                "FR-39 to FR-51",
                "agents/interview/, scheduling and scorecard services",
            ],
            [
                "M8 decision agent and services",
                "Packet, decisions, offers, feedback, reviews",
                "FR-52 to FR-59",
                "agents/decision/, decision and offer services",
            ],
            [
                "M9 fairness",
                "Self-identification, statistics, counterfactual checks",
                "FR-60 to FR-63, NFR-03, NFR-09",
                "backend/app/fairness/",
            ],
            [
                "Data layer",
                "29 tables, migrations, private files",
                "NFR-25, NFR-26, NFR-17",
                "models.py, alembic/, storage.py",
            ],
        ],
        [1.45, 2.25, 1.45, 1.45],
        "Components mapped to requirements and code",
        size=8.5,
    )
    d.p(
        "**Implementation status.** M4 claim extraction and its first verdict table (FR-14, FR-15, FR-20), the M5 verifiers (FR-24 to FR-29) and the M6 scoring and ranking steps (FR-30 to FR-35) run as rule-based or formula-based baselines in the MVS. Their tests pass, but the SRS counts them as Partial, not done: the LLM-driven versions are part of the orchestration design in Section 10 and of FYDP-II.",
        size=10.5,
    )
    d.heading("2.4 Module dependencies (generated from the code)", 2)
    d.p(
        "scripts/diagrams/from_code.py reads every import statement of backend/app and agents/ and counts the imports between the parts of the system. The result is shown at three levels of detail: by layer (figure at the end of this chapter), every dependency with its number of imports (table), and the agent layer in full.",
        size=10.5,
    )
    d.figure(
        DIAG + "module_dependencies.png",
        "Module dependencies by layer; each arrow carries the number of imports, dashed arrows point upwards (a lower layer importing a higher one)",
        width=4.6,
    )
    import json

    deps = json.load(open(DIAG + "module_dependencies.json"))
    rows = []
    for layer in ("API layer", "Service layer", "Agent layer", "Platform layer"):
        mine = [e for e in deps if e["from_layer"] == layer]
        for src in dict.fromkeys(e["from"] for e in mine):
            items = [e for e in mine if e["from"] == src]
            rows.append(
                [
                    layer.replace(" layer", ""),
                    src,
                    "\n".join(
                        f"{e['to']} ({e['to_layer'].replace(' layer', '').lower()}): {e['imports']}"
                        for e in items
                    ),
                    str(sum(e["imports"] for e in items)),
                ]
            )
    d.table(
        ["Layer", "Part", "Imports from (layer): number of imports", "Total"],
        rows,
        [0.75, 1.6, 3.65, 0.6],
        "Every dependency between the parts of CVere, with its number of imports",
        size=9,
        align="lllc",
        first_bold=True,
    )
    d.figure(
        DIAG + "module_dependencies_agents.png",
        "Agent layer in full: each agent imports only the model client and other agents' schemas",
        width=5.6,
    )
    d.p(
        "Agents never import routers or services; they depend only on the model client and on each other's schemas, which keeps them testable without HTTP or a database. The upward dependencies are small helper imports, listed in the table: some services reuse helper functions that live in router files (rubric_dimensions, current_rubric, hash_token, stage_label; 9 imports), and the model client imports the worker's deadline check (1 import). Moving these helpers into the service layer is a recorded clean-up for FYDP-II.",
        size=10.5,
    )
    # 3 use cases
    d.heading("3. Use case model")
    d.heading("3.1 Actors", 2)
    d.table(
        ["Actor", "Type", "Description"],
        [
            [
                "Candidate",
                "Primary, human",
                "Member of the public; careers site and secret status link",
            ],
            ["Recruiter", "Primary, human", "Runs hiring for jobs; makes shortlist and decisions"],
            [
                "Interviewer",
                "Primary, human",
                "Sits on interview panels; sees only assigned stages, never identities",
            ],
            ["Admin", "Primary, human", "Users, offer approval, fairness report, retries"],
            [
                "Job queue",
                "System (internal timer)",
                "Runs parse, verify, assess, rank, rubric and kit jobs",
            ],
            ["Local model", "Secondary system", "Ollama with qwen2.5:3b"],
            ["Public sources", "Secondary system", "GitHub API, Crossref, arXiv, links in the CV"],
        ],
        [1.3, 1.5, 3.8],
        "Actors",
    )
    d.heading("3.2 Use case diagrams", 2)
    d.p(
        "The two use case diagrams"
        + " at the end of this chapter"
        + " show the 23 use cases inside the system boundary with their actors: stages 1 to 4 (posting to shortlist) and stages 5 to 7 (interviews to offer)."
    )
    d.figure(
        DIAG + "uc_stages_1_4.png",
        "Use case diagram, stages 1 to 4: job posting, application, screening and shortlisting",
        width=6.0,
        max_h=7.4,
    )
    d.figure(
        DIAG + "uc_stages_5_7.png",
        "Use case diagram, stages 5 to 7 and cross-cutting use cases",
        width=6.0,
        max_h=7.6,
    )
    d.heading("3.3 Functional requirements grouped into use cases", 2)
    rows = []
    for u in meta.UC:
        n = sum(len(TC_OF[f]) for f in u[4])
        frs = u[4]
        (
            ", ".join(frs)
            if len(frs) <= 4
            else f"{frs[0]} and {len(frs) - 1} more: " + ", ".join(frs[1:])
        )
        rows.append(
            [
                u[0],
                u[1],
                u[2] + (", " + u[3] if u[3] else ""),
                ", ".join(frs),
                ", ".join(u[5]),
                str(n),
            ]
        )
    d.table(
        [
            "UC",
            "Use case",
            "Actors",
            "Functional requirements",
            "Non-functional requirements",
            "TCs",
        ],
        rows,
        [0.5, 1.45, 1.15, 1.75, 1.25, 0.45],
        f"{UCN} use cases with their requirements and test cases (all 96 FRs are covered)",
        size=8,
        first_bold=True,
        align="lllllc",
    )
    d.p(
        "NFR-05, NFR-26, NFR-27, NFR-28, NFR-29 and NFR-32 apply to the whole system (development and deployment constraints) and are not tied to one use case.",
        size=10,
    )
    d.heading("3.4 Use case descriptions", 2)
    for u in meta.UC:
        flow = u[7]
        import re

        steps = "\n".join(s.strip() for s in re.split(r"(?=\b\d\. )", flow) if s.strip())
        d.table(
            [u[0], u[1]],
            [
                ["Actors", u[2] + (f"; secondary: {u[3]}" if u[3] else "")],
                ["Requirements", "FR: " + ", ".join(u[4]) + "\nNFR: " + ", ".join(u[5])],
                ["Precondition", u[6]],
                ["Main flow", steps],
                ["Alternative flows", u[8]],
                ["Postcondition", u[9]],
            ],
            [1.35, 5.25],
            None,
            size=9,
            first_bold=True,
        )
    # 4 structure
    d.heading("4. Structural design")
    d.heading("4.1 Class diagram", 2)
    d.p(
        "The class diagram"
        + " at the end of this chapter"
        + " shows the main classes: the job runner and its handlers, claims and their corroboration, the Verifier interface, score aggregation and the inputs of the interview kit."
    )
    d.figure(
        DIAG + "class_main.png",
        "Main classes: job runner and handlers, claims and corroboration, the Verifier interface, aggregation and the interview kit inputs",
    )
    d.heading("4.2 Database (generated from the ORM models)", 2)
    d.p(
        'The diagrams at the end of this chapter are drawn by scripts/diagrams/from_code.py from the SQLAlchemy metadata, so they always match backend/app/models.py. Crow\'s foot ends mark the "many" side; labels name the foreign key.',
        size=10.5,
    )
    d.figure(
        DIAG + "er_overview.png",
        "Database overview: 29 tables and their foreign keys (table names only; keys in the domain diagrams, all columns in the data dictionary)",
        width=6.46,
        max_h=9.0,
    )
    for n, t in [
        ("er_jobs_applications", "Jobs, rubrics, applications and CV data (M1 to M3)"),
        ("er_screening_ranking", "Verification, assessment and ranking (M4 to M6)"),
        ("er_interviews", "Interview plan and booking slots (M7)"),
        ("er_interview_bookings", "Invitations, bookings, kits and scorecards (M7)"),
        (
            "er_decisions_platform",
            "Decisions, offers, feedback and platform tables (M8, M10, queue)",
        ),
    ]:
        d.figure(
            DIAG + n + ".png",
            "ER diagram: " + t + "; PK primary key, FK foreign key, labels name the foreign key",
            width=6.46,
            max_h=8.6,
        )
    import json as _json

    dd = _json.load(open(DIAG + "data_dictionary.json"))
    d.table(
        ["Table", "Primary key", "Foreign keys", "Other columns (type)"],
        [
            [t["table"], ", ".join(t["pk"]), "\n".join(t["fk"]) or "-", ", ".join(t["columns"])]
            for t in dd
        ],
        [1.35, 0.7, 1.75, 2.8],
        "Data dictionary: every table and column, generated from backend/app/models.py",
        size=8,
        align="llll",
        first_bold=True,
    )
    d.heading("4.3 Agent packages", 2)
    d.table(
        ["Package", "Entry points", "Model use"],
        [
            [
                "agents/rubric/",
                "generate_rubric, receive_job_description, parse_job_description, critic, sparsity, lint",
                "Yes, with keyword and rule fallbacks",
            ],
            [
                "agents/parsing/",
                "parse_cv, extract_document, security (quarantine), links, structure_profile",
                "Yes, chunked, clean text only, rule fallback",
            ],
            [
                "agents/assessment/",
                "extract_claims, corroborate, blind_claims, run_section, run_section_checklist, aggregate",
                "Yes, temperature 0.1, 2 attempts",
            ],
            [
                "agents/verification/",
                "run_verifiers, Verifier classes, HttpClient (SSRF safe), merge",
                "No",
            ],
            ["agents/ranking/", "rank_candidates", "No"],
            ["agents/interview/", "generate_kit, fallback_kit, validate", "Yes, template fallback"],
            ["agents/decision/", "build_packet, generate and lint feedback", "No"],
        ],
        [1.4, 3.6, 1.6],
        "Agent packages",
    )
    # 5 behaviour
    d.heading("5. Interaction and state design")
    d.heading("5.1 Sequence diagrams", 2)
    d.p(
        "The sequence diagrams"
        + " at the end of this chapter"
        + " follow one candidate from application to offer: apply and parse; verify, assess and rank; invitation and interview kit; booking and scorecards; decision packet and approval; offer and answer."
    )
    d.figure(DIAG + "seq_apply_parse.png", "Sequence, part 1: apply and parse (UC-04, UC-05)")
    d.figure(
        DIAG + "seq_interview_kit.png",
        "Sequence: invitation and interview kit generation (UC-09, UC-12)",
    )
    d.figure(
        DIAG + "seq_verify_assess_rank.png",
        "Sequence, part 2: verify, assess and rank (UC-06 to UC-08)",
        width=6.46,
        max_h=9.0,
    )
    d.figure(
        DIAG + "seq_booking_scorecard.png",
        "Sequence: slot booking and scorecards (UC-10, UC-11, UC-13)",
        width=5.8,
        max_h=9.0,
    )
    d.figure(
        DIAG + "seq_decision.png",
        "Sequence: decision packet and four-eyes approval (UC-14)",
        width=6.2,
        max_h=9.0,
    )
    d.figure(
        DIAG + "seq_offer.png",
        "Sequence: offer letter and the candidate's answer (UC-15)",
        width=5.8,
        max_h=9.0,
    )
    d.heading("5.2 State diagrams", 2)
    d.p(
        "The state diagrams"
        + " at the end of this chapter"
        + " give the states and transitions of an application, a background job and a rubric version."
    )
    d.figure(
        DIAG + "state_application.png",
        "State machine: application stages (one table of allowed moves, FR-54)",
        width=6.46,
        max_h=9.0,
    )
    d.figure(DIAG + "state_queue.png", "State machine: background job (FR-73, FR-74)", width=5.0)
    d.figure(DIAG + "state_rubric.png", "State machine: rubric versions (FR-07)", width=3.4)
    # 6 module detail
    d.heading("6. Module design and algorithms")
    d.heading("6.1 M2: dynamic rubric generator", 2)
    d.p(
        "The M2 diagrams"
        + " at the end of this chapter"
        + " show the end to end pipeline, the two synthesis modes with their fallbacks, the bounded critic loop and the runtime sequence."
    )
    d.figure(
        DIAG + "m2_pipeline.png",
        "M2 end to end pipeline: prepare and gate, synthesis, guardrails, critic and lint",
    )
    d.figure(
        DIAG + "m2_modes_single.png", "M2 synthesis, single mode, with its fallback", width=5.0
    )
    d.figure(
        DIAG + "m2_modes_per_dimension.png",
        "M2 synthesis, per-dimension mode, with its fallback",
        width=6.46,
        max_h=9.0,
    )
    d.figure(
        DIAG + "m2_critic_review.png",
        "M2 bounded critic loop, part 1: review within the time budget (FR-86, NFR-33)",
        width=5.6,
        max_h=9.0,
    )
    d.figure(
        DIAG + "m2_critic_revise.png",
        "M2 bounded critic loop, part 2: revise flagged dimensions with the monotonic revision guard",
        width=5.6,
        max_h=9.0,
    )
    d.figure(
        DIAG + "m2_runtime_sequence.png",
        "M2 runtime sequence from the recruiter's request to the stored rubric",
        own_page=True,
        width=6.46,
        max_h=9.0,
    )
    d.heading("6.2 M3: CV parsing and CV security", 2)
    d.figure(
        DIAG + "m3_pipeline.png",
        "M3 pipeline: upload checks and the four layers (extraction, security and rules, model, reconciliation)",
        width=6.46,
        max_h=9.0,
    )
    d.table(
        ["Threat", "Control", "Requirement"],
        [
            [
                "Malicious file",
                "Type from bytes; PDF and Word safety checks; image re-encoded; random private file names",
                "FR-77, NFR-17",
            ],
            [
                "Hidden text",
                "Each page rendered with and without its text layer and compared; hidden text quarantined",
                "FR-78",
            ],
            [
                "Prompt injection",
                "Tier A replaced, tier B flagged, reworded and Urdu forms, role labels, zero width and homoglyph tricks",
                "FR-79",
            ],
            [
                "Malicious links",
                "Unsafe schemes, private or encoded IPs and credentials blocked; never fetched for the model",
                "FR-80",
            ],
            [
                "Hallucinated profile data",
                "Every model value grounded in the text; cited spans checked",
                "FR-13, FR-83",
            ],
        ],
        [1.4, 4.0, 1.2],
        "M3 threats and controls",
    )
    d.heading("6.3 M4 to M6: scoring, verification and ranking", 2)
    d.figure(
        DIAG + "flow_verification_merge.png",
        "M5 verification and the merge of verifier results with the CV verdict (FR-27)",
        width=6.3,
    )
    d.table(
        ["Algorithm", "Rule", "Code"],
        [
            [
                "Claims and first verdict",
                "One claim per profile entry; skill in a job or project is supported, else unverifiable; linked items partly supported",
                "assessment/claims.py, corroborate.py",
            ],
            [
                "Blinding",
                'Name to "the candidate"; contact, personal fields, gender words and pronouns removed; institutions kept',
                "assessment/blind.py",
            ],
            [
                "Hybrid scoring",
                "Checklist level moved at most one step toward the evidence features; skills list only capped at 2",
                "assessment/",
            ],
            [
                "Aggregation",
                "level = max of levels backed by a non-contradicted claim; confidence from cited claims (outside support at least 0.8; minus 0.2 if all unverifiable)",
                "assessment/aggregate.py",
            ],
            [
                "Fit",
                "fit_adjusted = sum(w x L, null as 0) / W / 5 x 100; coverage = scored weight / W",
                "assessment/aggregate.py",
            ],
            [
                "Band, tier, ties",
                "Range per dimension by confidence; tier: coverage < 0.5 insufficient; low >= 65 and no gap strong; high >= 50 possible; else unlikely; overlapping bands tie",
                "ranking/rank.py",
            ],
            [
                "Stability",
                "50 reruns with weights x U(0.85, 1.15), fixed seed; spread <= 1 stable, <= 3 moderate",
                "ranking/rank.py",
            ],
            [
                "Decision packet",
                "combined = round(0.6 x interview mean + 0.4 x CV level, 1)",
                "decision/packet.py",
            ],
            [
                "Fairness statistics",
                "Selection rate, impact ratio (flag outside 0.8 to 1.25), two sided Fisher exact test; groups < 10 hidden",
                "fairness/metrics.py",
            ],
        ],
        [1.3, 4.0, 1.3],
        "Key algorithms (thresholds live in one place: CONFIG and RULES)",
        size=8.5,
    )
    # 7 NFR design
    d.heading("7. Design for the non-functional requirements")
    d.table(
        ["Quality", "Design mechanisms", "NFRs"],
        [
            [
                "Security",
                "Session cookie with CSRF token; require_role on every route and a tested permission matrix; login rate limits; security headers; upload safety checks; SSRF safe client; CV quarantine",
                "NFR-13 to NFR-17",
            ],
            [
                "Privacy",
                "Local model only; verification requests carry no personal data; demographics in their own table read only by fairness code; hashed tokens; data outside version control",
                "NFR-01 to NFR-05",
            ],
            [
                "Fairness",
                "Blinding before every prompt; names hidden by default; no automatic rejection; bias word lint on rubrics, kits, scorecards and feedback; aggregate monitoring",
                "NFR-06 to NFR-09",
            ],
            [
                "Explainability",
                "Every level cites claims; ranking explanations; bands and tie groups instead of raw scores; audit log",
                "NFR-10 to NFR-12",
            ],
            [
                "Performance",
                "Apply answers 202 at once; hybrid scoring groups 2 dimensions per call; priorities let rubrics overtake parses; model answers cached",
                "NFR-18 to NFR-22",
            ],
            [
                "Scalability",
                "Stateless API; PostgreSQL 16 option; queue lanes; model swapped by setting (7B on the lab GPU); workers can be moved to another machine",
                "NFR-20, NFR-26, NFR-32",
            ],
            [
                "Reliability",
                "Persistent queue, 2 attempts, timeouts, restart recovery; fallback for every model call; integrity in the database",
                "NFR-23 to NFR-25",
            ],
            [
                "Maintainability",
                "Modules with single responsibility; pure functions for rules; rules in one place; 95% coverage; CI gates; migrations",
                "NFR-26 to NFR-29",
            ],
            [
                "Extensibility",
                "Verifier interface; scoring and rubric modes by strategy; settings flags; a new profession needs a new rubric, not new code; planned capability registry (Section 10)",
                "NFR-28, NFR-33",
            ],
            [
                "Integration",
                "REST with OpenAPI; Ollama HTTP; public APIs read only; ICS and CSV files",
                "SRS Section 7",
            ],
            [
                "Usability and accessibility",
                "Errors linked to fields; keyboard alternative to drag and drop; time zones named; any script in documents",
                "NFR-30, NFR-31",
            ],
        ],
        [1.25, 4.25, 1.1],
        "Quality attributes and the design mechanisms that meet them",
        size=8.5,
    )
    # 8 deployment
    d.heading("8. Deployment")
    d.p(
        "CVere runs on one machine: the reference laptop with 8 GB RAM and no GPU, or a lab machine with a GPU for larger models. The two deployment diagrams at the end of this chapter show both; the table below lists the checks that run on every change."
    )
    d.figure(
        DIAG + "deploy_laptop.png",
        "Deployment on the reference laptop (8 GB RAM, no GPU needed)",
        own_page=True,
        width=6.0,
    )
    d.figure(
        DIAG + "deploy_gpu.png",
        "Optional deployment with the model on the laboratory GPU",
        own_page=True,
        width=6.0,
    )
    d.table(
        ["CI job", "What it checks"],
        [
            ["commit-hygiene", "No tool attribution in commit messages or pull request text"],
            [
                "backend",
                "ruff lint and format, migrations on SQLite, backend and agent tests with coverage",
            ],
            ["backend-postgres", "Migrations and tests on PostgreSQL 16"],
            ["frontend", "Lint, type check, unit tests, build"],
            [
                "e2e",
                "21 Playwright specs through the real pages and backend with a fake model server",
            ],
            ["security", "Static analysis, dependency audit, secret scan"],
        ],
        [1.5, 5.1],
        "Continuous integration: required checks on every pull request",
    )
    # 9 decisions
    d.heading("9. Design decisions and alternatives")
    d.table(
        ["Decision", "Alternatives considered", "Why this one", "Requirements"],
        [
            [
                "Self hosted 3B model with rule fallbacks",
                "Hosted model API; 7B model on the laptop",
                "CV data stays on the machine; works offline; fits 8 GB; fallbacks finish every job",
                "NFR-01, NFR-24, NFR-32",
            ],
            [
                "Blinding before the model; names hidden from people by default",
                "Trust the prompt to ignore names; remove institutions too",
                "The model cannot use what it never sees (168 of 168 identical); institutions kept as evidence and tested by a swap check",
                "FR-16, FR-38, NFR-06",
            ],
            [
                "Unverifiable never means false",
                "Treat missing evidence as a failure",
                "Private work and blocked sites say nothing about truth; a network error must not become a rejection",
                "FR-26, FR-27",
            ],
            [
                "A person decides; four-eyes offers",
                "Automatic shortlist or offer",
                "Hiring affects livelihoods; decisions must be accountable and explainable",
                "FR-37, FR-54, FR-55, NFR-07",
            ],
            [
                "Uncertainty shown (bands, ties)",
                "Strict ranking by one score",
                "87% of dimension levels from a 3B model had confidence below 0.5",
                "FR-30 to FR-33, NFR-11",
            ],
            [
                "Persistent queue in the database",
                "Celery and Redis; threads per request",
                "No extra services; restart safe; one model caller",
                "FR-73 to FR-75, NFR-21, NFR-23",
            ],
            [
                "Hybrid scoring as default",
                "Holistic one call; checklist only",
                "Best accuracy at lower latency on the labelled set (234 s vs 471 s per CV)",
                "FR-17, NFR-19, NFR-22",
            ],
            [
                "Rule first CV parsing with quarantine",
                "Layout model; hosted parser; send raw text to the model",
                "No labelled data or outside service; untrusted text never reaches the model",
                "FR-13, FR-78, FR-79",
            ],
            [
                "M2 extensions off by default and bounded",
                "Always run critic and per dimension synthesis",
                "2 to 3 times the latency for small gains on a 5 JD slice; limits keep worst case known",
                "FR-86, NFR-33",
            ],
            [
                "Schema by migrations; enums as checked strings",
                "Create tables at start; native enums",
                "Same behaviour on SQLite and PostgreSQL; reversible changes",
                "NFR-26",
            ],
            [
                "Fairness data isolated by a static test",
                "Convention only",
                "The build fails if scoring code reads demographics",
                "NFR-03",
            ],
        ],
        [1.45, 1.35, 2.6, 1.2],
        "Design decisions justified against alternatives",
        size=8.5,
    )
    # 10 orchestration
    d.heading("10. Planned extension: dynamic agent orchestration (FYDP-II)")
    d.p(
        "Designed by Abdul Rehman; **not part of the MVS**. A supervisor reads the approved rubric and the parsed CV, decides which claims need which evidence, and an agent factory creates the needed workers with only the tools a registry permits. Requirements FR-89 to FR-96 (SRS Section 4.12).",
        size=10.5,
    )
    d.figure(
        DIAG + "orch_architecture.png",
        "Planned orchestration: supervisor, agent factory and tool registry, workers, validator",
        width=4.6,
        max_h=6.0,
    )
    d.figure(
        DIAG + "orch_tool_selection.png",
        "Planned tool selection order: MCP or official API, then document retrieval, then browser, else unverifiable",
        width=2.0,
        max_h=5.0,
    )
    d.table(
        ["Phase", "Estimate", "Deliverable"],
        [
            [
                "1",
                "2 to 3 days",
                "AgentSpec, supervisor, generic worker factory, bounded execution",
            ],
            [
                "2",
                "3 to 5 days",
                "Tool registry, GitHub and API integration, document reader, MCP client",
            ],
            ["3", "3 to 5 days", "Browser fallback, isolation, retries, failure handling"],
            ["4", "4 to 7 days", "Vision language model for visual evidence"],
            [
                "5",
                "5 to 10 days",
                "Integration with evidence records, unseen domain tests, benchmark",
            ],
        ],
        [0.6, 1.2, 4.8],
        "Orchestration roadmap (provisional)",
        align="ccl",
    )
    d.flush_figures()
    if pages is not None:
        d.fill_toc(pages)
    return d


if __name__ == "__main__":
    p = build_with_toc(make, str(config.OUT / "CVere_SDS_v2.0.docx"))
    print(len(p))
