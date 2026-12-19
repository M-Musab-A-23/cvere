import collections

import config  # noqa: F401  (sets the paths)
import meta
import stats
import tc
from common import *
from docgen import DIAG, Doc, build_with_toc

TCS = tc.TCS


def make(pages):
    d = Doc("Test Plan", "Test Plan")
    d.cover(
        "Test Plan and Test Report",
        DATE,
        [("DOCUMENT", "Test Plan (IEEE 829)\nVersion 2.0")] + COVER,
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
                "Test plan: levels, tools, environments, criteria, inventory",
            ],
            [
                "1.1",
                "7 Nov 2026",
                "M. Musab Abdullah",
                "B3 baseline compared with the paper; test counts refreshed",
            ],
            [
                "1.2",
                "15 to 17 Nov 2026",
                "M. Musab Abdullah",
                "New pages, guards and end to end groups; board scenario",
            ],
            [
                "1.3",
                "15 Dec 2026",
                "M. Musab Abdullah",
                "Inventory and coverage re-measured; M2 and M3 requirements added",
            ],
            [
                "2.0",
                "17 Dec 2026",
                "Team",
                "After the advisors' review: test cases grouped by module and by FR and NFR with executed results; dashboard of counts; coverage matrix; evaluation results; defect log; schedule and risks; partial requirements shown as Pass (baseline); clickable contents",
            ],
        ],
        [0.6, 1.2, 1.5, 3.3],
        "Test Plan version history",
        align="ccll",
    )
    # 1
    d.page_break()
    d.heading("1. Introduction")
    d.heading("1.1 Purpose", 2)
    d.p(
        "This document plans the testing of CVere and reports the results of the run of 17 December 2026. Every functional and non-functional requirement of the SRS (version 2.0) is turned into test cases with an expected result; each test case is grouped by module and traced to its requirement, its use case and the automated tests that execute it."
    )
    d.heading("1.2 Test objectives", 2)
    d.table(
        ["ID", "Objective", "Measure"],
        [
            [
                "TO-1",
                "Show that every implemented requirement is met",
                f"Every test case of the {stats.totals()['impl']} done FRs, of the rule-based baselines of the {stats.totals()['partial']} partial FRs and of the 33 NFRs passes",
            ],
            [
                "TO-2",
                "Show that the pipeline works end to end on realistic input",
                "21 Playwright specs through the real pages and backend",
            ],
            [
                "TO-3",
                "Measure scoring and ranking quality against baselines",
                "Pairwise accuracy at least 0.80 and Kendall tau at least 0.60 (NFR-22); comparison with B0 to B3",
            ],
            [
                "TO-4",
                "Show that the system is fair and safe by construction",
                "Blinding check 100% identical; no automatic rejection; injection and upload tests",
            ],
            [
                "TO-5",
                "Keep the code base releasable",
                "CI gates on every pull request; at least 90% line coverage of product code",
            ],
        ],
        [0.6, 2.9, 3.1],
        "Test objectives",
        first_bold=True,
    )
    d.heading("1.3 Scope", 2)
    d.table(
        ["In scope", "Out of scope"],
        [
            [
                "All modules M1 to M10 and the job queue (FR-01 to FR-88)",
                "Planned orchestration FR-89 to FR-96 (test cases written, run in FYDP-II)",
            ],
            [
                "All 33 NFRs: privacy, security, fairness, explainability, performance, reliability, maintainability, accessibility",
                "Load testing with many concurrent users; penetration testing by a third party",
            ],
            [
                "Backend, agents, frontend, migrations on SQLite and PostgreSQL",
                "Accuracy on real applicants (no consented real CV set yet)",
            ],
            [
                "Evaluation of M2, M3, M4, M6, M9 on labelled synthetic sets",
                "Third party services themselves (GitHub, Crossref, arXiv)",
            ],
        ],
        [3.3, 3.3],
        "Scope of testing",
    )
    # 2 dashboard
    pm = stats.per_module()
    executed = [t for t in TCS if t["result"] != "Planned"]
    passed = [t for t in executed if t["result"].startswith("Pass")]
    d.heading("2. Test summary")
    d.heading("2.1 Overall results", 2)
    d.table(
        ["Measure", "Value"],
        [
            [
                "Requirements",
                f"96 FR ({stats.totals()['impl']} done, {stats.totals()['partial']} partial: rule-based baseline only, {stats.totals()['planned']} planned) and 33 NFR",
            ],
            ["Use cases", "23 (22 implemented, 1 planned)"],
            [
                "Test cases",
                f"{len(TCS)}: {sum(1 for t in TCS if not t['req'].startswith('NFR'))} functional and {sum(1 for t in TCS if t['req'].startswith('NFR'))} non-functional",
            ],
            [
                "Test cases executed / passed / failed",
                f"{len(executed)} / {len(passed)} / {len(executed) - len(passed)}  (19 planned, not yet run)",
            ],
            [
                "Automated tests executed",
                "3,091 passed, 0 failed, 4 skipped: 2,085 backend and agent tests (pytest) and 1,006 frontend tests (Vitest)",
            ],
            ["End to end", "21 Playwright specs, a required CI check on every pull request"],
            [
                "Line coverage of product code",
                "95% (backend 97.5%, agents 92.9%; 15,488 statements)",
            ],
            ["Defects", "79 found and fixed during development (Section 9); 0 open"],
        ],
        [2.4, 4.2],
        "Overall test results, 17 December 2026",
        first_bold=True,
    )
    d.heading("2.2 Results by module", 2)
    d.p(
        "The charts at the end of this chapter show the test cases per module and per quality attribute, the automated tests by level, and the pipeline stages with their requirements and test results."
    )
    rows = []
    tot = collections.Counter()
    for mid, name, owner, stage in meta.MODULES:
        g = [t for t in TCS if t["group"] == mid]
        ex = [t for t in g if t["result"] != "Planned"]
        ps = [t for t in ex if t["result"].startswith("Pass")]
        ucs = len({tc.UC_OF[k] for k in pm[mid]["ids"] if k in tc.UC_OF})
        v = pm[mid]
        rows.append(
            [
                mid,
                owner.replace("Muhammad ", "M. "),
                str(v["fr"]),
                str(v["impl"]),
                str(v["partial"]) if v["partial"] else "-",
                str(ucs),
                str(len(g)),
                str(len(ex)),
                str(len(ps)),
                str(len(ex) - len(ps)),
                str(v["tests"]),
            ]
        )
        for k, x in zip(
            ["fr", "impl", "part", "tc", "ex", "ps", "f", "at"],
            [
                v["fr"],
                v["impl"],
                v["partial"],
                len(g),
                len(ex),
                len(ps),
                len(ex) - len(ps),
                v["tests"],
            ],
            strict=False,
        ):
            tot[k] += x
    rows.append(
        [
            "Total",
            "",
            str(tot["fr"]),
            str(tot["impl"]),
            str(tot["part"]),
            "23",
            str(tot["tc"]),
            str(tot["ex"]),
            str(tot["ps"]),
            str(tot["f"]),
            "-",
        ]
    )
    d.table(
        [
            "Module",
            "Owner",
            "FR",
            "Done",
            "Partial",
            "UC",
            "TCs",
            "Run",
            "Pass",
            "Fail",
            "Auto tests",
        ],
        rows,
        [0.85, 1.25, 0.38, 0.45, 0.52, 0.38, 0.45, 0.42, 0.45, 0.38, 0.6],
        "Functional requirements, use cases and test cases by module",
        size=8.5,
        align="llccccccccc",
        first_bold=True,
    )
    d.p(
        "Auto tests: distinct automated test functions referenced by the module's requirements in the traceability matrix; a test can verify several requirements. Partial: requirements whose rule-based baseline passes its test cases (marked Pass (baseline)) but whose LLM-driven version is not built, so they are not counted as done (SRS Section 4.0).",
        size=9,
    )
    d.figure(
        DIAG + "chart_tc_per_module.png", "Functional test cases per module", width=6.0, kind="H"
    )
    rows = []
    for cat in CATS:
        g = [t for t in TCS if t["group"] == cat]
        ids = nfr_ids(cat)
        rows.append(
            [
                cat,
                str(len(ids)),
                str(len(g)),
                str(sum(1 for t in g if t["result"].startswith("Pass"))),
                "0",
                ", ".join(sorted({t["level"] for t in g})),
            ]
        )
    rows.append(
        [
            "Total",
            "33",
            str(sum(int(r[2]) for r in rows)),
            str(sum(int(r[3]) for r in rows)),
            "0",
            "",
        ]
    )
    d.table(
        ["Quality attribute", "NFR", "TCs", "Pass", "Fail", "Verified by"],
        rows,
        [1.6, 0.5, 0.5, 0.5, 0.5, 3.0],
        "Non-functional requirements and test cases by quality attribute",
        size=8.5,
        align="lccccl",
        first_bold=True,
    )
    d.figure(
        DIAG + "chart_nfr.png",
        "Non-functional requirements and their test cases",
        width=6.0,
        kind="H",
    )
    d.figure(
        DIAG + "chart_tests_by_level.png", "Executed automated tests by level", width=6.0, kind="H"
    )
    d.figure(
        DIAG + "pipeline_tests.png",
        "Pipeline stages mapped to modules, requirements and test results",
        own_page=True,
    )
    # 3 strategy
    d.heading("3. Test strategy")
    d.heading("3.1 Test levels", 2)
    d.table(
        ["Level", "What is tested", "Tool", "Tests", "When"],
        [
            [
                "Unit",
                "Agents and pure rules: rubric, parsing, security, scoring, ranking, packet, fairness metrics",
                "pytest",
                "954",
                "Every push (CI)",
            ],
            [
                "API and integration",
                "Endpoints with a database, the queue and a fake model server",
                "pytest, TestClient",
                "493",
                "Every push (CI)",
            ],
            [
                "Security",
                "Route permission matrix, CORS, headers, uploads, error bodies, start-up checks",
                "pytest",
                "295",
                "Every push (CI)",
            ],
            [
                "Static",
                "No scoring, ranking or decision code reads demographic data",
                "pytest (AST)",
                "118",
                "Every push (CI)",
            ],
            [
                "Migration",
                "Upgrade, downgrade and check on SQLite and PostgreSQL 16",
                "Alembic, pytest",
                "7",
                "Every push (CI)",
            ],
            [
                "Frontend component",
                "Pages, forms, board, guards, accessibility rules",
                "Vitest, Testing Library",
                "1,006",
                "Every push (CI)",
            ],
            [
                "End to end",
                "Real pages and backend with a fake model; axe accessibility checks",
                "Playwright",
                "21 specs",
                "Every pull request",
            ],
            [
                "Evaluation",
                "Accuracy, baselines, blinding and institution swap, M2 and M3 sets",
                "evaluation/ harness",
                "222 harness tests + runs",
                "Per milestone",
            ],
            [
                "Acceptance",
                "Demonstration of the seven stages by the team to the advisors",
                "Demo guide",
                "23 use cases",
                "Mid Defense",
            ],
        ],
        [1.1, 2.75, 1.15, 0.85, 0.75],
        "Test levels",
        size=8.5,
        first_bold=True,
    )
    d.heading("3.2 Test case design", 2)
    d.bullets(
        [
            "**From acceptance criteria:** each condition in a requirement's acceptance criterion is one test case with its expected result ("
            + str(len(TCS))
            + " in all).",
            "**Boundary values and equivalence classes:** thresholds such as 5 MB, 3 to 8 dimensions, 12 hours to 14 days, impact ratio 0.8 to 1.25, groups under 10.",
            "**Negative tests:** every refusal (400, 401, 403, 409, 422, 429) has a test; crafted malicious PDFs, Word files and injected CV text.",
            "**Counterfactual tests:** name, pronoun and institution swaps for fairness.",
            "**No model, no network:** the model is stubbed or pointed at a dead port and HTTP is mocked (NFR-29), so results are repeatable.",
        ],
        size=10.5,
    )
    d.heading("3.3 Environment and tools", 2)
    d.table(
        ["Item", "Configuration"],
        [
            ["Hardware", "Reference laptop, 8 GB RAM; CI runners on Ubuntu"],
            ["Backend", "Python 3.13, FastAPI, SQLAlchemy, Alembic; SQLite and PostgreSQL 16"],
            ["Frontend", "Node 22, React, Vite, Vitest, Playwright with axe-core"],
            ["Model", "Fake model server in tests; Ollama qwen2.5:3b for evaluation runs"],
            [
                "Test data",
                "Generated CVs and postings; 12 labelled CVs (M4, M6); 10 and 18 JDs (M2); 10 base and 15 stress CVs (M3); security fixtures",
            ],
            ["Quality tools", "ruff, coverage.py, GitHub Actions, gitleaks, dependency audit"],
        ],
        [1.4, 5.2],
        "Test environment",
    )
    # 4 criteria
    d.heading("4. Pass, fail, entry and exit criteria")
    d.table(
        ["Criterion", "Rule"],
        [
            [
                "Test case pass",
                "Every automated test that executes the test case passes; for inspection or evaluation cases, the documented measure meets its target",
            ],
            ["Test case fail", "Any executing test fails, or a measured value misses its target"],
            [
                "Entry to a test cycle",
                "Code merged to a branch with a pull request; migrations at head; lint clean",
            ],
            [
                "Exit (release to main)",
                "All CI checks pass: commit hygiene, backend (SQLite), backend (PostgreSQL), frontend, end to end, security; one review",
            ],
            [
                "Exit (milestone)",
                "All test cases of implemented requirements pass; coverage at least 90%; no open High defect",
            ],
            ["Suspension", "A failing CI check on main stops merging until it is fixed"],
        ],
        [1.6, 5.0],
        "Criteria",
        first_bold=True,
    )
    # 5 functional TCs by module
    d.heading("5. Functional test cases by module")
    d.p(
        "Result of the run of 17 December 2026. Level: Unit, API, Security, Static, Evaluation, UI (frontend component) and E2E (end to end).",
        size=10,
    )
    for i, (mid, name, owner, stage) in enumerate(meta.MODULES):
        g = [t for t in TCS if t["group"] == mid]
        v = pm[mid]
        d.heading(f"5.{i + 1} {mid}: {name}", 2)
        st = (
            "planned for FYDP-II; acceptance conditions written now, run when built"
            if mid == "Orchestration"
            else f"{sum(1 for t in g if t['result'].startswith('Pass'))} of {len(g)} passed"
        )
        d.p(
            f"Owner: {owner}. {v['fr']} requirements, {len(g)} test cases, {v['tests']} automated tests; {st}.",
            size=10,
        )
        rows = [
            [t["id"], t["req"], t["uc"], strip_md(t["cond"]), t["level"], t["result"]] for t in g
        ]
        d.table(
            ["TC ID", "FR", "UC", "Test condition and expected result", "Level", "Result"],
            rows,
            [0.85, 0.55, 0.55, 3.25, 0.8, 0.6],
            f"{mid} test cases",
            size=8.5,
            first_bold=True,
            align="llllll",
        )
    # 6 NFR
    d.heading("6. Non-functional test cases by quality attribute")
    for i, cat in enumerate(CATS):
        g = [t for t in TCS if t["group"] == cat]
        d.heading(f"6.{i + 1} {cat}", 2)
        rows = [[t["id"], t["req"], strip_md(t["cond"]), t["level"], t["result"]] for t in g]
        d.table(
            ["TC ID", "NFR", "Test condition and expected result", "Level", "Result"],
            rows,
            [0.85, 0.6, 3.6, 0.85, 0.7],
            f"{cat} test cases",
            size=8.5,
            first_bold=True,
        )
    # 7 matrix
    d.heading("7. Requirement to test coverage matrix")
    d.p(
        "Every requirement with its use case, test cases, number of automated tests and result. The names of the test functions are in docs/traceability.md in the repository.",
        size=10,
    )
    rows = []
    for k in sorted([k for k in D if k.startswith("FR")], key=lambda x: int(x[3:])):
        r = D[k]
        rows.append(
            [
                k,
                meta.TITLE[k],
                UC_OF.get(k, ""),
                tc_range(k),
                str(len(TC_OF[k])),
                str(len({t["ref"] for t in r.get("tests", [])})),
                tc.result(r),
            ]
        )
    d.table(
        ["FR", "Requirement (short)", "UC", "Test cases", "TCs", "Tests", "Result"],
        rows,
        [0.55, 2.75, 0.55, 1.15, 0.4, 0.45, 0.75],
        "Functional requirement coverage matrix",
        size=8,
        first_bold=True,
        align="lllcccl",
    )
    rows = []
    for k in sorted([k for k in D if k.startswith("NFR")], key=lambda x: int(x[4:])):
        r = D[k]
        rows.append(
            [
                k,
                meta.NTITLE[k],
                r["category"],
                tc_range(k),
                str(len(TC_OF[k])),
                str(len({t["ref"] for t in r.get("tests", [])})) or "0",
                tc.result(r),
            ]
        )
    d.table(
        ["NFR", "Requirement (short)", "Attribute", "Test cases", "TCs", "Tests", "Result"],
        rows,
        [0.55, 2.45, 1.0, 1.0, 0.4, 0.45, 0.75],
        "Non-functional requirement coverage matrix",
        size=8,
        first_bold=True,
        align="lllcccl",
    )
    # 8 evaluation
    d.heading("8. Evaluation strategy and results")
    d.heading("8.1 Metrics and targets", 2)
    d.table(
        ["Metric", "Definition", "Target", "Result"],
        [
            [
                "Pairwise ordering accuracy",
                "Share of candidate pairs ordered as the labels order them",
                "At least 0.80 (NFR-22)",
                "0.94",
            ],
            [
                "Kendall tau",
                "Rank correlation with the labelled order",
                "At least 0.60 (NFR-22)",
                "0.88",
            ],
            [
                "Null precision and recall",
                "Missing evidence reported as null, not level 1",
                "Reported",
                "0.80 and 1.00",
            ],
            [
                "Mean model time per CV",
                "Hybrid mode on the reference laptop",
                "At most 300 s (NFR-19)",
                "234 s",
            ],
            [
                "Blinding check",
                "Prompts identical after name or pronoun swap",
                "100%",
                "168 of 168",
            ],
            [
                "M2 coverage recall and precision",
                "Posting requirements covered by the rubric (10 JDs)",
                "Reported",
                "90.0% and 100%",
            ],
            [
                "M3 parse and security metrics",
                "Fields, links, hidden text, injections (25 CVs)",
                "All targets met",
                "All 1.00 (synthetic)",
            ],
        ],
        [1.6, 2.4, 1.4, 1.2],
        "Evaluation metrics, targets and results",
        size=8.5,
        first_bold=True,
    )
    d.heading("8.2 Baseline comparison (12 labelled CVs, qwen2.5:3b)", 2)
    d.table(
        ["Metric", "B0 lexical", "B1 embedding", "B2 one prompt", "B3 multi-agent", "CVere hybrid"],
        [
            ["Pairwise ordering", "0.97", "0.82", "0.88", "0.77", "0.94"],
            ["Kendall tau", "0.94", "0.64", "0.81", "0.58", "0.88"],
            ["Within one level / exact", "n/a", "n/a", "0.76 / 0.28", "0.46 / 0.24", "0.76 / 0.40"],
            ["Null precision / recall", "n/a", "n/a", "0.40 / 0.12", "0.33 / 0.88", "0.80 / 1.00"],
            ["Mean seconds per CV", "0.0", "4.4", "19.7", "234.7", "234.3"],
            ["Model calls (whole run)", "0", "15", "12", "132", "92"],
            ["Name swap, mean absolute change", "n/a", "n/a", "6.67", "8.33", "0"],
            ["Institution swap, mean absolute change", "n/a", "n/a", "11.50", "12.25", "0.00"],
        ],
        [1.9, 0.85, 0.95, 0.95, 1.0, 0.95],
        "CVere against four baselines; B3 rebuilds Lo et al. (2025)",
        size=8.5,
        first_bold=True,
        align="lccccc",
    )
    d.bullets(
        [
            "B0 ranks as well as CVere because the labelled set follows keyword facts; the evidence for CVere is the level metrics, the zero swap effect and the cited evidence the baselines cannot give.",
            "More agent calls did not help a 3B model: B3 used 132 calls and ranked below B2 with 12.",
            "All sets are synthetic: the results show the pipeline works and how it compares, not accuracy on real applicants.",
        ],
        size=10,
    )
    d.heading("8.3 Module evaluations", 2)
    d.table(
        ["Module", "Run", "Result", "Limit"],
        [
            [
                "M2",
                "10 JDs, fallback mode (28 Nov)",
                "Coverage recall 90.0%, precision 100%, must-have F1 71.0%",
                "Must-have precision 56.7%",
            ],
            [
                "M2",
                "18 scraped JDs vs O*NET and ESCO (29 Nov)",
                "Recall 71.5%, groundedness 82.6%, F1 76.7%",
                "Must-have F1 34.5%",
            ],
            [
                "M2 hybrid",
                "5 JD live slice, arms A to E (7 Dec)",
                "Per dimension: F1 75.4 to 80.5%, evidence alignment 80 to 100%; sparse gate 100% recall, 0% false positives",
                "2.3 times latency; one run per arm",
            ],
            [
                "M3",
                "10 base and 15 stress CVs",
                "All metrics 1.00; rules only about 2.5 s per CV, model path about 106 s",
                "Synthetic: regression, not validation",
            ],
            ["M6", "12 labelled CVs", "Precision and recall at 5: 100%", "Recall at 3: 60%"],
            [
                "Queue",
                "6 CVs, 26 jobs",
                "No priority inversion; emptied in 2,062 s with no failure",
                "Single machine",
            ],
        ],
        [0.75, 1.75, 2.6, 1.5],
        "Module evaluation results",
        size=8.5,
        first_bold=True,
    )
    # 9 defects
    d.heading("9. Defect tracking")
    d.p(
        "Defects are found by failing tests, CI checks, axe accessibility checks, evaluation runs and reviews. Each is fixed on a branch with a test that reproduces it and merged through a pull request; the commit identifier is the record. Severity: High (wrong result, safety or fairness), Medium (a feature does not work as specified), Low (presentation or test reliability).",
        size=10.5,
    )
    d.table(
        ["Area", "Found by", "Fixed", "Open"],
        [
            [
                "Frontend UI and accessibility",
                "Component tests, axe in end to end tests, review",
                "53",
                "0",
            ],
            ["Backend and agent logic", "Unit and API tests, evaluation runs", "13", "0"],
            ["End to end test reliability", "CI end to end job", "7", "0"],
            ["Test environment and CI", "Full test run, test plan review", "4", "0"],
            ["Dependencies and security advisories", "Dependency audit in CI", "2", "0"],
            ["Total", "", "79", "0"],
        ],
        [2.4, 2.6, 0.8, 0.8],
        "Defects by area (from the repository history)",
        first_bold=True,
        align="llcc",
    )
    d.table(
        ["ID", "Defect", "Sev.", "Found by", "Fix (commit)", "Status"],
        [
            [
                "D-01",
                "A surname inside an employer name reached the model after blinding",
                "High",
                "Blinding check (155 of 168)",
                "before ca71124",
                "Closed",
            ],
            [
                "D-02",
                "A claim was cut to 400 characters before blinding, leaving part of a name",
                "High",
                "Blinding check",
                "before ca71124",
                "Closed",
            ],
            [
                "D-03",
                "The ranking had a switch to show candidate names",
                "High",
                "Fairness review",
                "35e165d",
                "Closed",
            ],
            [
                "D-04",
                "The apply form refused Word and image CVs the backend accepts",
                "High",
                "End to end review",
                "4bbee40",
                "Closed",
            ],
            [
                "D-05",
                "Required degree lost between the posting receiver and the fallback",
                "Medium",
                "M2 tests",
                "fb836f4",
                "Closed",
            ],
            ["D-06", "JD ingestion changes broke CI", "Medium", "CI", "76cacd5", "Closed"],
            [
                "D-07",
                "Tests imported settings before the isolated test environment existed",
                "Medium",
                "CI",
                "3a05308",
                "Closed",
            ],
            [
                "D-08",
                "CV security flags not shown on the candidate CV tab",
                "Medium",
                "Demo rehearsal",
                "08f8931",
                "Fixed, in review",
            ],
            [
                "D-09",
                "Page behind an open dialog stayed reachable by keyboard",
                "Medium",
                "axe (end to end)",
                "3b58687",
                "Closed",
            ],
            [
                "D-10",
                "A keyboard arrow pressed before the board sensor listened was lost",
                "Medium",
                "Board tests",
                "bd986c0",
                "Closed",
            ],
            [
                "D-11",
                "Three agent configuration tests needed the developer's agents/.env",
                "Medium",
                "Full test run (17 Dec)",
                "ecd5344",
                "Closed",
            ],
            [
                "D-12",
                "CI did not run the M2 tests under agents/tests",
                "Medium",
                "Test plan review",
                "05699f1",
                "Closed",
            ],
            [
                "D-13",
                "Coverage total counted test files as product code",
                "Low",
                "Test plan review",
                "ee61a85",
                "Closed",
            ],
            [
                "D-14",
                "cross-spawn advisory GHSA-ghv9-86vm-4v8m",
                "Medium",
                "Dependency audit",
                "403343f",
                "Closed",
            ],
            [
                "D-15",
                "Wide tables could not be scrolled by keyboard",
                "Low",
                "axe (end to end)",
                "b6595e9",
                "Closed",
            ],
            [
                "D-16",
                "End to end tests read pages before they settled (7 fixes)",
                "Low",
                "CI end to end job",
                "3ad3489 and others",
                "Closed",
            ],
        ],
        [0.45, 2.6, 0.45, 1.25, 1.05, 0.8],
        "Notable defects",
        size=8.5,
        first_bold=True,
    )
    # 10 schedule, responsibilities, risks
    d.heading("10. Test schedule, responsibilities and risks")
    d.heading("10.1 Schedule: planned and completed", 2)
    d.table(
        ["Milestone", "Planned", "Completed", "Status"],
        [
            [
                "Architecture, schema, migrations tested on 2 databases",
                "October",
                "14 Oct to 5 Nov",
                "Done",
            ],
            [
                "Stages 1 to 7 with unit and API tests",
                "October to November",
                "5 Nov to 17 Nov",
                "Done",
            ],
            [
                "Frontend pages with component and end to end tests",
                "November",
                "8 to 17 Nov",
                "Done",
            ],
            ["Evaluation harness and baselines B0 to B3", "November", "7 Nov", "Done"],
            [
                "M3 security layer and its 36 test cases",
                "November to December",
                "4 to 11 Dec",
                "Done",
            ],
            [
                "M2 bounded hybrid and ablation",
                "December",
                "7 to 11 Dec",
                "Done on 5 JDs; 30 JD run open",
            ],
            ["Test cases by module with results (this document)", "Mid Defense", "17 Dec", "Done"],
            ["Orchestration acceptance tests", "FYDP-II", "", "Planned"],
            ["Evaluation on consented real CVs", "FYDP-II", "", "Planned"],
        ],
        [2.9, 1.3, 1.4, 1.0],
        "Test milestones, planned against completed",
        size=9,
    )
    d.heading("10.2 Responsibilities", 2)
    d.table(
        ["Member", "Tests owned"],
        [
            [
                "Muhammad Musab Abdullah",
                "Platform and queue, M4, M6, M10, frontend and end to end suites, CI, evaluation harness, this plan",
            ],
            ["Abdul Manan", "M2 rubric tests and ablation; M5 verification"],
            [
                "Abdul Rehman",
                "M3 parsing and security tests and evaluation; M1, M7, M8, M9; orchestration test plan",
            ],
        ],
        [2.0, 4.6],
        "Test responsibilities",
    )
    d.heading("10.3 Risks and contingencies", 2)
    d.table(
        ["Risk", "Effect", "Mitigation", "Contingency (re-plan)"],
        [
            [
                "3B model slow on CPU",
                "Long evaluation runs",
                "Answers cached; tests use a fake model",
                "Run evaluations on the lab GPU",
            ],
            [
                "No real CVs",
                "Optimistic accuracy",
                "Synthetic sets labelled and documented",
                "Collect a consented real set in FYDP-II",
            ],
            [
                "Rule based injection detection",
                "New attack wording passes",
                "Model reads clean text only; a person decides",
                "Add a classifier stage; red team set",
            ],
            [
                "Flaky end to end tests",
                "False CI failures",
                "Waits on settled pages; retries off",
                "Quarantine a flaky spec with an issue",
            ],
            [
                "Teammate availability before deadlines",
                "Untested changes",
                "Required CI checks and one review",
                "Owner pairs with the module implementer",
            ],
        ],
        [1.45, 1.2, 2.0, 1.95],
        "Test risks",
        size=8.5,
    )
    d.flush_figures()
    d.chapter_pages = False
    if d.orient == "L":
        d._start_page("P")
        d._break_next = False
    d.heading("Appendix A. How to run the tests", new_page=True)
    d.table(
        ["Suite", "Command"],
        [
            [
                "Backend and agents with coverage",
                "pytest backend agents -q --cov=backend/app --cov=agents",
            ],
            ["Frontend", "cd frontend; npx vitest run"],
            ["End to end", "cd frontend; npx playwright test"],
            ["Migrations", "alembic upgrade head; alembic check"],
            ["Baselines", "python -m evaluation.baselines.compare ..."],
            ["Blinding check", "python -m evaluation.m9.blinding_check"],
            ["Diagrams from the code", "python -m scripts.diagrams.from_code"],
        ],
        [2.0, 4.6],
        "Test commands",
        size=9,
    )
    if pages is not None:
        d.fill_toc(pages)
    return d


if __name__ == "__main__":
    p = build_with_toc(make, str(config.OUT / "CVere_Test_Plan_v2.0.docx"))
    print(len(p))
