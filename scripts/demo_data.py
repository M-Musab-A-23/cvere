"""The synthetic world that scripts/seed_demo.py builds: three jobs with their rubrics, the demo
users, and 25 invented candidates with what happens to each of them.

Everything here is invented. No person, CV or GitHub account described here is real; the
companies are made up; the universities are only there so the CVs read naturally. Candidate
emails use the reserved domain example.invalid and GitHub accounts start with "cvere-demo-".

Levels are what the demo assessment gives each rubric dimension (None means "insufficient
evidence"); the seed cites the CV claims that mention the dimension's keywords, so every level
is backed by something in the CV.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MARKER = "SYNTHETIC DEMO DATA (CVere G2 demo)"
EMAIL_DOMAIN = "example.invalid"
STAFF_DOMAIN = "demo.cvere.invalid"
GITHUB = "https://github.com/cvere-demo-"


# ---------- users ----------
@dataclass(frozen=True)
class DemoUser:
    key: str
    name: str
    email: str
    role: str
    does: str  # what this login is for in the demo


USERS = (
    DemoUser("admin", "Nadia Rahman", f"admin@{STAFF_DOMAIN}", "admin",
             "approves offers, fairness report, users"),
    DemoUser("recruiter1", "Usman Tariq", f"usman.recruiter@{STAFF_DOMAIN}", "recruiter",
             "owns Junior Backend Engineer and Frontend Developer"),
    DemoUser("recruiter2", "Mehwish Rauf", f"mehwish.recruiter@{STAFF_DOMAIN}", "recruiter",
             "owns Data Analyst; proposed the pending offer"),
    DemoUser("interviewer1", "Imran Siddiqui", f"imran.interviewer@{STAFF_DOMAIN}", "interviewer",
             "on every interview panel"),
    DemoUser("interviewer2", "Hina Javed", f"hina.interviewer@{STAFF_DOMAIN}", "interviewer",
             "on every interview panel"),
)  # fmt: skip


# ---------- rubrics ----------
def dim(key, name, description, weight, must_have, sources, anchors, keywords):
    return {
        "key": key,
        "name": name,
        "description": description,
        "weight": weight,
        "must_have": must_have,
        "evidence_sources": sources,
        "anchors": [{"level": i + 1, "description": text} for i, text in enumerate(anchors)],
        "keywords": keywords,  # demo only: which claims to cite; not stored in the rubric
    }


BACKEND_RUBRIC = [
    dim(
        "python_backend",
        "Python backend development",
        "Building and maintaining server-side Python: web frameworks, application structure, "
        "error handling and tests.",
        0.30,
        True,
        ["cv", "code_repos", "interview"],
        [
            "No Python work in the CV, or Python only named in a skills list.",
            "Python used in coursework or small scripts; no web service or backend code is "
            "described.",
            "Built at least one working Python web service (FastAPI, Django or Flask) in a "
            "project or internship, with routes backed by a database.",
            "Built and maintained Python services that other people used, in a job or a "
            "substantial project, with tests and error handling described.",
            "Sustained production backend work in Python: owned services end to end, with "
            "linked code that shows structure, tests and review history.",
        ],
        [r"python", r"fastapi", r"django", r"flask"],
    ),
    dim(
        "sql_databases",
        "SQL and relational databases",
        "Designing schemas, writing correct and efficient SQL, and running migrations on a "
        "relational database.",
        0.20,
        True,
        ["cv", "code_repos", "interview"],
        [
            "No relational database work described.",
            "Used a database through a framework or a tutorial; no SQL or schema work of their "
            "own is described.",
            "Wrote SQL queries and designed tables for a project, with joins and constraints.",
            "Designed schemas and wrote migrations for a system in use; improved slow queries "
            "with indexes or query changes.",
            "Owned the data layer of a production system: schema evolution, query performance "
            "and data integrity, with evidence in linked code or detailed descriptions.",
        ],
        [r"sql", r"postgres\w*", r"mysql", r"sqlite", r"database", r"quer(y|ies)", r"schemas?"],
    ),
    dim(
        "api_design",
        "REST API design and testing",
        "Designing clear HTTP APIs (resources, status codes, validation, pagination) and testing "
        "them automatically.",
        0.20,
        False,
        ["cv", "code_repos", "interview"],
        [
            "No API work described.",
            "Called APIs from code or added endpoints by following an existing pattern; no "
            "design or tests of their own.",
            "Designed and built a small REST API with request validation and some automated tests.",
            "Designed APIs used by other teams or clients, with consistent errors, "
            "authentication and a test suite that covers failure paths.",
            "Led API design across services: versioning, contract tests and documentation that "
            "others rely on.",
        ],
        [r"api", r"rest", r"endpoints?", r"pytest", r"tests?", r"contract"],
    ),
    dim(
        "delivery_tooling",
        "Git, CI and deployment",
        "Working with Git in a team, continuous integration, containers and getting code "
        "running on a server.",
        0.15,
        False,
        ["cv", "code_repos"],
        [
            "No version control or deployment described.",
            "Uses Git for their own projects; nothing about CI or deployment.",
            "Works with branches and pull requests, and has deployed a project once (for "
            "instance with Docker or to a VPS).",
            "Set up CI for a project and deploys regularly with containers or scripts.",
            "Maintains build and deployment pipelines that a team depends on.",
        ],
        [r"git", r"github actions", r"ci", r"docker", r"deploy\w*", r"linux", r"vps"],
    ),
    dim(
        "teamwork",
        "Teamwork and communication",
        "Working with others on code: reviews, documentation, explaining technical decisions "
        "and supporting teammates.",
        0.15,
        False,
        ["cv", "interview"],
        [
            "No work with others described.",
            "Worked in a group project; their own part is not clear.",
            "Took part in code reviews or wrote documentation that others used.",
            "Regularly reviews code, documents decisions and helps teammates; examples are "
            "specific.",
            "Mentors others or coordinates work across a team, with concrete outcomes.",
        ],
        [r"team", r"review\w*", r"mentor\w*", r"documentation", r"students", r"qa"],
    ),
]

ANALYST_RUBRIC = [
    dim(
        "sql_analysis",
        "SQL for analysis",
        "Getting the right numbers out of a database: joins, aggregation, window functions and "
        "checking the results.",
        0.25,
        True,
        ["cv", "interview"],
        [
            "No SQL described.",
            "Ran simple queries or exports someone else wrote.",
            "Wrote their own queries with joins and aggregation for reports.",
            "Maintains the queries behind recurring reports or dashboards, and checks them "
            "against source data.",
            "Owns an analytics data model: complex queries, performance and documented "
            "definitions that others reuse.",
        ],
        [r"sql", r"postgres\w*", r"bigquery", r"quer(y|ies)", r"sql server"],
    ),
    dim(
        "python_wrangling",
        "Data cleaning in Python",
        "Loading, cleaning and reshaping data with Python (pandas or similar), reproducibly.",
        0.20,
        False,
        ["cv", "code_repos"],
        [
            "No Python data work described.",
            "Python only named in a skills list, or used in a course exercise.",
            "Cleaned and explored a real dataset with pandas in a project.",
            "Automated recurring data cleaning or loading with Python in a job.",
            "Built reusable, tested data pipelines in Python that others run.",
        ],
        [r"python", r"pandas", r"numpy", r"statsmodels", r"scikit-learn", r"jupyter"],
    ),
    dim(
        "statistics",
        "Statistics and experimentation",
        "Choosing and applying the right statistical method, and saying how sure a result is.",
        0.20,
        True,
        ["cv", "interview"],
        [
            "No statistical work described.",
            "Descriptive statistics only (averages, totals) with no test or model.",
            "Applied a standard method (a regression or a significance test) to real data.",
            "Ran experiments or models in a job and explained the uncertainty of the results.",
            "Designs experiments or models that drive decisions, with checks of their "
            "assumptions.",
        ],
        [r"regression", r"hypothesis", r"significance", r"a/b tests?", r"statistic\w*",
         r"cross-validation", r"spss"],
    ),
    dim(
        "visualisation",
        "Dashboards and visualisation",
        "Turning analysis into clear charts and dashboards that people use.",
        0.20,
        False,
        ["cv", "links"],
        [
            "No charts or dashboards described.",
            "Made charts in a spreadsheet for their own use.",
            "Built a dashboard or a set of charts for a project or a team.",
            "Maintains dashboards that a team uses regularly, in Power BI, Tableau, Looker or "
            "code.",
            "Designs reporting for an organisation: chooses metrics with stakeholders and "
            "keeps dashboards trustworthy.",
        ],
        [r"power bi", r"tableau", r"looker", r"dashboards?", r"matplotlib", r"excel"],
    ),
    dim(
        "business_communication",
        "Communicating findings",
        "Explaining results to people who are not analysts, in writing and in meetings.",
        0.15,
        False,
        ["cv", "interview"],
        [
            "No communication of results described.",
            "Shared outputs without explanation.",
            "Wrote short reports or presented findings to a team.",
            "Regularly presents findings to stakeholders and adapts them to the audience.",
            "Results they presented changed decisions, with examples.",
        ],
        [r"present\w*", r"reports?", r"stakeholders?", r"managers?", r"clients?",
         r"management", r"team"],
    ),
]  # fmt: skip

FRONTEND_RUBRIC = [
    dim(
        "javascript_react",
        "JavaScript and React",
        "Building interactive interfaces in modern JavaScript or TypeScript with React: "
        "components, state and data flow.",
        0.30,
        True,
        ["cv", "code_repos", "interview"],
        [
            "No JavaScript or React work described.",
            "JavaScript or React only named in a skills list, or used in a tutorial.",
            "Built a working React app or a set of components in a project or internship.",
            "Builds and maintains React features in a product, with state management and "
            "reusable components.",
            "Leads frontend architecture: shared components, performance and TypeScript "
            "practices that a team follows.",
        ],
        [r"javascript", r"typescript", r"react", r"node\.js"],
    ),
    dim(
        "html_css_accessibility",
        "HTML, CSS and accessibility",
        "Semantic HTML, responsive CSS, and interfaces that work with a keyboard and a screen "
        "reader.",
        0.20,
        True,
        ["cv", "code_repos", "links"],
        [
            "No HTML or CSS work described, or only named in a skills list.",
            "Edited existing pages or templates.",
            "Built responsive pages from designs with semantic HTML and CSS.",
            "Builds accessible interfaces and fixes accessibility issues (keyboard focus, ARIA, "
            "contrast) in a product.",
            "Sets accessibility practice for a team, with audits and documented patterns.",
        ],
        [r"html", r"css", r"tailwind", r"responsive", r"accessib\w*", r"wcag", r"aria"],
    ),
    dim(
        "frontend_testing",
        "Frontend testing",
        "Automated tests of components and user flows.",
        0.20,
        False,
        ["cv", "code_repos", "interview"],
        [
            "No testing described.",
            "Manual testing in browsers only.",
            "Wrote unit or component tests for their own code.",
            "Tests components and end-to-end flows as a habit (Testing Library, Jest, Vitest, "
            "Cypress or Playwright).",
            "Owns the frontend test strategy and keeps the suite fast and reliable.",
        ],
        [r"jest", r"vitest", r"testing library", r"cypress", r"playwright", r"tests?",
         r"tested"],
    ),
    dim(
        "api_integration",
        "Working with APIs",
        "Fetching and sending data to backends: loading and error states, REST or GraphQL.",
        0.15,
        False,
        ["cv", "code_repos"],
        [
            "No API work described.",
            "Displayed data from an API by following an example.",
            "Integrated a REST API in a project with loading and error states.",
            "Integrates several APIs in a product and handles failures and caching.",
            "Designs the client data layer and the API contract with the backend team.",
        ],
        [r"api", r"rest", r"graphql", r"backend"],
    ),
    dim(
        "product_collaboration",
        "Working with design and product",
        "Turning designs into interfaces together with designers and product owners.",
        0.15,
        False,
        ["cv", "interview"],
        [
            "No collaboration with design or product described.",
            "Received finished designs and built them alone.",
            "Worked with a designer or a client on a project and handled feedback.",
            "Works daily with designers and product owners and improves designs from what "
            "users do.",
            "Shapes product decisions with design and product, with examples.",
        ],
        [r"figma", r"designers?", r"product", r"clients?", r"team", r"marketing"],
    ),
]  # fmt: skip


@dataclass(frozen=True)
class DemoJob:
    key: str
    title: str
    department: str
    location: str
    summary: str
    rubric: list
    shortlist_target: int
    stage_name: str
    stage_dimensions: tuple[str, ...]
    owner: str  # the recruiter who owns it
    slot_interviewer: str  # whose calendar the interview slots are on


JOBS = (
    DemoJob(
        "backend",
        "Junior Backend Engineer",
        "Engineering (synthetic demo)",
        "Islamabad (hybrid)",
        "Join a small team that builds the Python APIs behind our logistics products. You will "
        "write FastAPI services on PostgreSQL, review code with your teammates and help run them "
        "in production. One to two years of backend experience, or strong projects, is enough.",
        BACKEND_RUBRIC,
        6,
        "Technical interview",
        ("python_backend", "sql_databases", "api_design"),
        "recruiter1",
        "interviewer1",
    ),
    DemoJob(
        "analyst",
        "Data Analyst",
        "Data & Analytics (synthetic demo)",
        "Lahore",
        "Help our operations and product teams decide with data. You will write SQL against our "
        "warehouse, clean data in Python, test ideas with simple experiments and present what "
        "you find in dashboards and short reports.",
        ANALYST_RUBRIC,
        5,
        "Analysis case interview",
        ("sql_analysis", "statistics", "business_communication"),
        "recruiter2",
        "interviewer2",
    ),
    DemoJob(
        "frontend",
        "Frontend Developer",
        "Engineering (synthetic demo)",
        "Remote (Pakistan)",
        "Build the React screens of our customer dashboard with our designers. You will write "
        "accessible, tested components, connect them to our REST APIs and help keep the "
        "interface fast.",
        FRONTEND_RUBRIC,
        3,
        "Frontend technical interview",
        ("javascript_react", "html_css_accessibility", "frontend_testing"),
        "recruiter1",
        "interviewer1",
    ),
)


# ---------- candidates ----------
@dataclass(frozen=True)
class Card:
    """One interviewer's scorecard: stage dimension -> (level, notes), plus the verdict."""

    ratings: dict
    recommendation: str
    summary: str


@dataclass(frozen=True)
class Recorded:
    """A verification result written as if an online check had run (no request is made)."""

    claim_id: str
    verifier: str
    verdict: str
    confidence: float
    reason: str
    url: str
    snippet: str
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Person:
    code: str  # B1, D3, F7: job letter and number, used by the demo guide
    job: str
    name: str
    story: str  # see STORIES
    levels: dict
    education: list
    experience: list
    projects: list = field(default_factory=list)
    skills: list = field(default_factory=list)
    certifications: list = field(default_factory=list)
    publications: list = field(default_factory=list)
    github: str | None = None  # the profile link typed into the form
    recorded: tuple[Recorded, ...] = ()
    self_id: dict | None = None
    shortlist_reason: str = ""
    cards: tuple[Card, ...] = ()  # (interviewer1, interviewer2)
    decision_reason: str = ""

    @property
    def email(self) -> str:
        first, *rest = self.name.lower().split()
        return f"{first}.{'.'.join(rest)}.synthetic@{EMAIL_DOMAIN}"


# What happens to each candidate, from the end state back:
STORIES = {
    "screened": "assessed and ranked, no decision yet",
    "shortlist_reject": "rejected at shortlisting, with a reason",
    "shortlisted": "shortlisted, not yet invited",
    "invited": "invited to the interview, open slots waiting to be booked",
    "upcoming": "interview booked in the coming week, kit ready",
    "interviewed": "interviewed, both scorecards in, no decision yet",
    "hold": "interviewed and put on hold",
    "rejected": "interviewed and rejected; feedback approved",
    "offer_pending": "interviewed; an offer is waiting for an admin's approval",
    "hired": "interviewed, offer approved, sent and accepted",
}


def edu(institution, degree, field_, start, end, grade=None):
    return {
        "institution": institution,
        "degree": degree,
        "field": field_,
        "start": start,
        "end": end,
        "grade": grade,
    }


def job(title, organization, start, end, description):
    return {
        "title": title,
        "organization": organization,
        "start": start,
        "end": end,
        "description": description,
    }


def project(name, technologies, description, link=None):
    return {"name": name, "technologies": technologies, "description": description, "link": link}


def ids(gender, age, disability="no", first_generation="no"):
    return {
        "gender": gender,
        "age_band": age,
        "disability": disability,
        "first_generation_graduate": first_generation,
    }


def gh_profile(user: str) -> Recorded:
    return Recorded(
        "link-github",
        "github_profile",
        "supported",
        0.9,
        "The GitHub profile exists and its public name matches the CV.",
        f"{GITHUB}{user}",
        f"Synthetic demo record: profile cvere-demo-{user}, public repositories listed.",
    )


def gh_repo(claim: str, user: str, repo: str, commits: int) -> Recorded:
    return Recorded(
        claim,
        "github_repo",
        "supported",
        0.9,
        f"The candidate owns the repository and has {commits} commits in it.",
        f"{GITHUB}{user}/{repo}",
        f"Synthetic demo record: cvere-demo-{user}/{repo}, {commits} commits by the candidate.",
    )


PEOPLE = (
    # ----- Junior Backend Engineer -----
    Person(
        "B1", "backend", "Ayesha Khan", "hired",
        {"python_backend": 5, "sql_databases": 4, "api_design": 4, "delivery_tooling": 4,
         "teamwork": 4},
        [edu("National University of Sciences and Technology", "BS", "Software Engineering",
             "2018", "2022", "CGPA 3.6")],
        [job("Software Engineer", "Kestrel Labs", "Jul 2022", "Present",
             "Built and maintained FastAPI services for a logistics dashboard used by 40 "
             "dispatchers. Designed PostgreSQL schemas and wrote Alembic migrations. Added "
             "pytest suites and GitHub Actions CI. Reviewed pull requests for two junior "
             "developers and wrote the team's API documentation.")],
        [project("routewise", ["Python", "FastAPI", "PostgreSQL", "Docker"],
                 "REST API for route planning with token authentication, contract tests for "
                 "every endpoint, deployed with Docker on a Linux VPS.",
                 f"{GITHUB}ayesha/routewise")],
        ["Python", "FastAPI", "PostgreSQL", "SQL", "Docker", "Git", "pytest", "Linux"],
        github="ayesha",
        recorded=(gh_profile("ayesha"), gh_repo("proj-0", "ayesha", "routewise", 212)),
        self_id=ids("woman", "25_34"),
        shortlist_reason="Strong match: production FastAPI and PostgreSQL work, and the linked "
        "repository is hers.",
        cards=(
            Card({"python_backend": (5, "Walked through routewise: clear modules, the database "
                                        "session injected, tests for the failure paths."),
                  "sql_databases": (4, "Correct join with GROUP BY; explained the index she "
                                       "added for the dispatch query."),
                  "api_design": (4, "Sensible pagination and error responses.")},
                 "strong_yes", "Code matches the CV. Ready for production work with light "
                 "mentoring."),
            Card({"python_backend": (4, "Solid structure and testing habits."),
                  "sql_databases": (4, "Good schema reasoning; normalised the example well."),
                  "api_design": (5, "Best answer on versioning and idempotent retries so far.")},
                 "yes", "Strong fundamentals and clear explanations."),
        ),
        decision_reason="Both interviewers recommend her; strongest Python and API evidence of "
        "the pool, and the repository check confirms her own work.",
    ),
    Person(
        "B2", "backend", "Hamza Ali", "offer_pending",
        {"python_backend": 4, "sql_databases": 4, "api_design": 4, "delivery_tooling": 3,
         "teamwork": 3},
        [edu("COMSATS University Islamabad", "BS", "Computer Science", "2017", "2021")],
        [job("Junior Python Developer", "Margalla Digital", "Jan 2023", "Present",
             "Developed Django REST Framework endpoints for an e-commerce back office. Made slow "
             "MySQL queries faster with indexes. Wrote unit tests with pytest and deployed with "
             "Docker."),
         job("Teaching Assistant, Data Structures", "COMSATS University Islamabad", "Sep 2021",
             "Jun 2022", "Ran weekly labs for 60 students and reviewed their code.")],
        [project("libra", ["Python", "Django", "MySQL"],
                 "Library management system with a REST API and role-based access.")],
        ["Python", "Django", "MySQL", "SQL", "REST", "Git", "Docker"],
        github="hamza",
        recorded=(gh_profile("hamza"),),
        self_id=ids("man", "25_34", first_generation="yes"),
        shortlist_reason="Suggested: Django REST work in production and real query tuning.",
        cards=(
            Card({"python_backend": (4, "Clear about Django's request cycle and where his "
                                        "code ran."),
                  "sql_databases": (4, "Explained the index he added and how he measured it."),
                  "api_design": (3, "Status codes fine; pagination needed a hint.")},
                 "yes", "Dependable developer with real production experience."),
            Card({"python_backend": (4, "Good error handling in the live exercise."),
                  "sql_databases": (3, "Correct queries, a little slow."),
                  "api_design": (4, "Designed the order endpoint cleanly.")},
                 "yes", "Would do well in the team."),
        ),
        decision_reason="Both interviewers say yes; consistent evidence in the CV and the "
        "interview. Second offer for the second opening.",
    ),
    Person(
        "B3", "backend", "Fatima Noor", "rejected",
        {"python_backend": 3, "sql_databases": 3, "api_design": 3, "delivery_tooling": 2,
         "teamwork": 3},
        [edu("Air University", "BS", "Computer Science", "2019", "2023")],
        [job("Software Engineering Intern", "Indus Cloudworks", "Jun 2023", "Sep 2023",
             "Added Flask API endpoints to an internal tool and fixed bugs reported by the QA "
             "team.")],
        [project("campus-eats", ["Python", "Flask", "SQLite"],
                 "Food ordering app for the university cafeteria with a small REST API and an "
                 "SQLite database, built in a team of three.")],
        ["Python", "Flask", "SQLite", "HTML", "Git"],
        self_id=ids("woman", "under_25", disability="prefer_not", first_generation="yes"),
        shortlist_reason="Possible match: Flask API work in an internship and a database-backed "
        "project; worth an interview.",
        cards=(
            Card({"python_backend": (3, "Comfortable with Flask routes; less sure about "
                                        "structuring a larger service."),
                  "sql_databases": (2, "Needed prompting on joins; could not say when a LEFT "
                                       "JOIN changes the row count."),
                  "api_design": (3, "Reasonable endpoint design.")},
                 "no", "Promising, but the SQL depth the role needs is not there yet."),
            Card({"python_backend": (3, "Wrote working code with some help."),
                  "sql_databases": (2, "Struggled with the aggregation exercise."),
                  "api_design": (3, "Understood validation and status codes.")},
                 "no", "Not yet ready for this role; encourage her to apply again."),
        ),
        decision_reason="Both interviewers recommend no: SQL, a must-have, was below the level "
        "the role needs in both interviews.",
    ),
    Person(
        "B4", "backend", "Daniyal Shah", "interviewed",
        {"python_backend": 4, "sql_databases": 3, "api_design": 4, "delivery_tooling": 3,
         "teamwork": 3},
        [edu("FAST National University", "BS", "Computer Science", "2016", "2020")],
        [job("Backend Engineer", "Saffron Systems", "Mar 2022", "Present",
             "Maintains Python microservices on FastAPI behind a payments API. Writes "
             "PostgreSQL queries for settlement reports. Added contract tests for the public "
             "endpoints and reviews pull requests for the payments team.")],
        [project("queue-kit", ["Python", "Redis"],
                 "Small job queue library with retries and a test suite.",
                 f"{GITHUB}daniyal/queue-kit")],
        ["Python", "FastAPI", "PostgreSQL", "Redis", "pytest", "Git"],
        github="daniyal",
        recorded=(gh_profile("daniyal"), gh_repo("proj-0", "daniyal", "queue-kit", 87)),
        self_id=ids("man", "25_34"),
        shortlist_reason="Suggested: FastAPI services in production and a verified repository.",
        cards=(
            Card({"python_backend": (5, "Excellent depth on service design and retries."),
                  "sql_databases": (4, "Good on indexing; explained a slow settlement query."),
                  "api_design": (5, "Contract tests and versioning explained with examples.")},
                 "strong_yes", "Strongest system design answers of the round."),
            Card({"python_backend": (3, "Fine on the code, vague about how errors reach the "
                                        "caller."),
                  "sql_databases": (2, "Could not reason about transactions and isolation on "
                                       "the payments example."),
                  "api_design": (3, "Reasonable, but skipped validation.")},
                 "no", "Concerned about data integrity reasoning for a payments-heavy role."),
        ),
    ),
    Person(
        "B5", "backend", "Zainab Raza", "upcoming",
        {"python_backend": 4, "sql_databases": 3, "api_design": 3, "delivery_tooling": 3,
         "teamwork": 3},
        [edu("University of Engineering and Technology, Lahore", "BSc", "Computer Engineering",
             "2018", "2022")],
        [job("Junior Backend Developer", "Ravi Software House", "Aug 2023", "Present",
             "Builds FastAPI endpoints and PostgreSQL migrations for a school management "
             "product, working in a team of five.")],
        [project("open-ledger", ["Python", "FastAPI", "PostgreSQL", "Docker"],
                 "Double-entry accounting API; implemented the reporting endpoints and the "
                 "Docker setup.",
                 "https://github.com/finledger-demo-org/open-ledger")],
        ["Python", "FastAPI", "PostgreSQL", "Docker", "Git"],
        github="zainab",
        recorded=(
            gh_profile("zainab"),
            Recorded(
                "proj-0",
                "github_repo",
                "unverifiable",
                0.5,
                "Ownership not confirmed: candidate is not listed as owner or contributor",
                "https://github.com/finledger-demo-org/open-ledger",
                "Synthetic demo record: finledger-demo-org/open-ledger, 14 contributors; "
                "cvere-demo-zainab is not among them.",
                ("ownership_check",),
            ),
        ),
        self_id=ids("woman", "25_34"),
        shortlist_reason="Suggested. The open-ledger repository is not under her account: ask "
        "about her part in it in the interview (the kit has a question for it).",
    ),
    Person(
        "B6", "backend", "Omar Farooq", "invited",
        {"python_backend": 3, "sql_databases": 4, "api_design": 3, "delivery_tooling": 3,
         "teamwork": 2},
        [edu("Bahria University", "BS", "Information Technology", "2015", "2019")],
        [job("Database Developer", "Bolan Data Services", "Jan 2021", "Dec 2023",
             "Wrote PostgreSQL stored procedures and SQL reports for telecom clients in a team "
             "of four. "
             "Automated nightly data loads with Python scripts on Linux."),
         job("Python Developer (contract)", "Self-employed", "Jan 2024", "Present",
             "Built a Flask API for a clinic's appointment system, deployed on a VPS.")],
        skills=["Python", "Flask", "PostgreSQL", "SQL", "Linux", "Git"],
        self_id=ids("man", "35_44"),
        shortlist_reason="Strongest SQL evidence in the pool; Python backend work is recent.",
    ),
    Person(
        "B7", "backend", "Sara Malik", "screened",
        {"python_backend": 3, "sql_databases": None, "api_design": 3, "delivery_tooling": 2,
         "teamwork": 3},
        [edu("Air University", "BS", "Software Engineering", "2020", "2024")],
        [job("Python Developer Intern", "Kestrel Labs", "Jun 2024", "Sep 2024",
             "Wrote Python scripts that call third-party REST APIs and clean JSON data. Added "
             "tests with pytest and took part in the team's code reviews.")],
        [project("weather-bot", ["Python"],
                 "Messaging bot that answers weather questions using a public REST API.")],
        ["Python", "REST APIs", "pytest", "Git"],
        self_id=ids("woman", "under_25"),
    ),
    Person(
        "B8", "backend", "Ali Hassan", "shortlist_reject",
        {"python_backend": 2, "sql_databases": None, "api_design": None, "delivery_tooling": 2,
         "teamwork": 2},
        [edu("University of the Punjab", "BS", "Computer Science", "2014", "2018")],
        [job("IT Support Officer", "City Care Hospital", "Feb 2019", "Present",
             "Maintains office computers and the network with a team of three; wrote small "
             "Python scripts to rename and back up files on Linux servers.")],
        skills=["Python", "Excel", "Networking", "Linux"],
        self_id=ids("man", "25_34", first_generation="prefer_not"),
        shortlist_reason="No backend service or SQL work described; the must-haves are not "
        "covered by IT support and file scripts.",
    ),
    Person(
        "B9", "backend", "Mariam Qureshi", "shortlist_reject",
        {"python_backend": 2, "sql_databases": 2, "api_design": None, "delivery_tooling": None,
         "teamwork": 2},
        [edu("Government College University", "BS", "Computer Science", "2016", "2020")],
        [job("Junior Web Developer", "Nexa Studio", "Mar 2021", "Aug 2023",
             "Updated WordPress sites and PHP templates for clients in a small team; ran MySQL "
             "backups.")],
        skills=["PHP", "WordPress", "MySQL", "Python"],
        shortlist_reason="Python is only listed as a skill and the database work is backups; "
        "not enough for the backend must-haves.",
    ),
    Person(
        "B10", "backend", "Usama Iqbal", "screened",
        {"python_backend": 4, "sql_databases": 3, "api_design": 3, "delivery_tooling": 3,
         "teamwork": 3},
        [edu("COMSATS University Islamabad", "BS", "Software Engineering", "2016", "2020")],
        [job("Backend Developer", "Tarbela Tech", "Mar 2024", "Nov 2022",
             "Built Django services and PostgreSQL schemas for a ride booking app; deployed "
             "them with Docker."),
         job("Python Developer", "Kestrel Labs", "Jun 2020", "Oct 2022",
             "Wrote Django REST endpoints and their tests; reviewed code with the team.")],
        skills=["Python", "Django", "PostgreSQL", "Docker", "Git"],
        github="usama",
        recorded=(gh_profile("usama"),),
        self_id=ids("man", "25_34"),
    ),
    # ----- Data Analyst -----
    Person(
        "D1", "analyst", "Hira Aslam", "rejected",
        {"sql_analysis": 3, "python_wrangling": 3, "statistics": 2, "visualisation": 4,
         "business_communication": 3},
        [edu("Lahore College for Women University", "BS", "Statistics", "2018", "2022")],
        [job("Data Analyst Intern", "Chenab Retail", "Jun 2023", "Jan 2024",
             "Built Power BI dashboards for weekly sales; wrote SQL queries against the sales "
             "warehouse; presented findings to the store managers.")],
        [project("housing-prices", ["Python", "pandas", "matplotlib"],
                 "Cleaned and explored a city housing price dataset; plotted prices by area.")],
        ["SQL", "Power BI", "Excel", "Python", "pandas"],
        self_id=ids("woman", "25_34", first_generation="yes"),
        shortlist_reason="Strong dashboards and SQL for reports; statistics evidence is thin.",
        cards=(
            Card({"sql_analysis": (3, "Correct aggregation; missed the duplicate rows."),
                  "statistics": (2, "Could not explain what a confidence interval says."),
                  "business_communication": (3, "Clear walk-through of her dashboard.")},
                 "no", "Good reporting skills; the statistics the role needs are not there yet."),
            Card({"sql_analysis": (3, "Fine on joins."),
                  "statistics": (2, "Chose a t-test where the data needed a paired test."),
                  "business_communication": (4, "Explained the sales findings very well.")},
                 "no", "Strong communicator; statistics below the must-have level."),
        ),
        decision_reason="Both interviewers say no: statistics, a must-have, was at level 2 in "
        "both interviews.",
    ),
    Person(
        "D2", "analyst", "Talha Mirza", "upcoming",
        {"sql_analysis": 4, "python_wrangling": 4, "statistics": 3, "visualisation": 3,
         "business_communication": 3},
        [edu("Institute of Business Administration, Karachi", "BS", "Economics and Mathematics",
             "2017", "2021")],
        [job("Junior Data Analyst", "Jhelum Fintech", "Sep 2022", "Present",
             "Writes PostgreSQL queries for loan portfolio reports; automates data cleaning "
             "with Python and pandas; ran two A/B tests on the app's onboarding flow and "
             "reported the results to the product team.")],
        skills=["SQL", "PostgreSQL", "Python", "pandas", "Tableau", "Statistics"],
        certifications=[{"name": "Google Data Analytics Professional Certificate",
                         "issuer": "Coursera", "date": "2022",
                         "link": "https://www.coursera.org/verify/professional-cert/DEMO123"}],
        recorded=(Recorded("cert-0", "certificate", "supported", 0.85,
                           "The certificate page exists and names the candidate.",
                           "https://www.coursera.org/verify/professional-cert/DEMO123",
                           "Synthetic demo record: certificate page with the candidate's name."),),
        self_id=ids("man", "25_34"),
        shortlist_reason="Suggested: SQL and pandas in a fintech role, A/B tests, verified "
        "certificate.",
    ),
    Person(
        "D3", "analyst", "Amna Yousaf", "upcoming",
        {"sql_analysis": 4, "python_wrangling": 3, "statistics": 4, "visualisation": 3,
         "business_communication": 4},
        [edu("Lahore University of Management Sciences", "MS", "Economics", "2019", "2021")],
        [job("Research Assistant", "Economics Research Lab", "Sep 2021", "Jun 2023",
             "Ran regression and hypothesis tests on survey data in Python (statsmodels); "
             "wrote reports for the principal investigator."),
         job("Data Analyst", "Mehran Health Analytics", "Jul 2023", "Present",
             "Maintains the SQL queries behind hospital admissions dashboards in Looker; "
             "presents monthly findings to clinical stakeholders.")],
        skills=["SQL", "Python", "statsmodels", "Looker", "Excel"],
        publications=[{"title": "Mobile money adoption in small towns: survey evidence",
                       "venue": "Working paper", "year": "2023"}],
        self_id=ids("woman", "25_34"),
        shortlist_reason="Suggested: the strongest statistics evidence and regular "
        "stakeholder reporting.",
    ),
    Person(
        "D4", "analyst", "Kamran Butt", "hold",
        {"sql_analysis": 3, "python_wrangling": 2, "statistics": 3, "visualisation": 3,
         "business_communication": 3},
        [edu("University of Agriculture, Faisalabad", "BSc", "Statistics", "2012", "2016")],
        [job("MIS Officer", "Indus Textiles", "Jan 2019", "Dec 2023",
             "Prepared monthly production reports with SQL Server queries; built a Power BI "
             "dashboard for the plant manager; ran significance tests on defect rates between "
             "shifts.")],
        skills=["SQL", "Excel", "Power BI", "Python"],
        self_id=ids("man", "35_44"),
        shortlist_reason="Possible match: years of SQL reporting and some statistics in "
        "manufacturing.",
        cards=(
            Card({"sql_analysis": (3, "Solid on reporting queries."),
                  "statistics": (3, "Sensible test choice for the defect example."),
                  "business_communication": (3, "Clear and to the point.")},
                 "yes", "Reliable analyst; would need help with Python."),
            Card({"sql_analysis": (3, "Correct, but no window functions."),
                  "statistics": (3, "Understands significance; less sure about effect size."),
                  "business_communication": (3, "Fine.")},
                 "no", "Capable, but the other candidates show more growth potential."),
        ),
        decision_reason="Panel split one yes and one no; on hold until the two remaining "
        "interviews this week are done.",
    ),
    Person(
        "D5", "analyst", "Rabia Anwar", "shortlisted",
        {"sql_analysis": 3, "python_wrangling": 3, "statistics": 3, "visualisation": 4,
         "business_communication": 3},
        [edu("Fatima Jinnah Women University", "BS", "Computer Science", "2017", "2021")],
        [job("Business Analyst", "Kestrel Labs", "Feb 2022", "Present",
             "Wrote SQL queries for customer churn analysis; maintains Tableau dashboards for "
             "the sales team; summarises results for the product team.")],
        [project("churn-model", ["Python", "pandas", "scikit-learn"],
                 "Logistic regression churn model with cross-validation.")],
        ["SQL", "Tableau", "Python", "pandas", "scikit-learn"],
        self_id=ids("woman", "25_34"),
        shortlist_reason="Suggested: churn analysis with SQL and a regression model, and "
        "dashboards in use.",
    ),
    Person(
        "D6", "analyst", "Saad Akhtar", "screened",
        {"sql_analysis": None, "python_wrangling": None, "statistics": None,
         "visualisation": 2, "business_communication": 3},
        [edu("University of Peshawar", "BBA", "Business Administration", "2018", "2022")],
        [job("Operations Coordinator", "Swat Logistics", "Jul 2022", "Present",
             "Coordinates deliveries with the sales team and prepares weekly Excel summaries "
             "for management.")],
        skills=["Excel", "Communication"],
        self_id=ids("man", "under_25", disability="prefer_not", first_generation="yes"),
    ),
    Person(
        "D7", "analyst", "Iqra Shafiq", "shortlist_reject",
        {"sql_analysis": 2, "python_wrangling": None, "statistics": None, "visualisation": 2,
         "business_communication": None},
        [edu("University of Sargodha", "BCom", "Commerce", "2015", "2019")],
        [job("Accounts Assistant", "Ravi Traders", "Jan 2020", "Mar 2023",
             "Kept ledgers in Excel and ran saved SQL queries in the accounting system.")],
        skills=["Excel", "SQL"],
        self_id=ids("woman", "25_34"),
        shortlist_reason="No statistics evidence (a must-have) and SQL limited to saved "
        "queries.",
    ),
    Person(
        "D8", "analyst", "Faisal Nawaz", "screened",
        {"sql_analysis": 3, "python_wrangling": 2, "statistics": 3, "visualisation": 2,
         "business_communication": 3},
        [edu("Quaid-i-Azam University", "MSc", "Statistics", "2018", "2020")],
        [job("Junior Statistician", "Margalla Research", "Jan 2022", "Present",
             "Prepares survey tables with SQL queries and SPSS; runs significance tests; writes "
             "short reports for clients.")],
        skills=["SQL", "SPSS", "Excel", "Python"],
    ),
    # ----- Frontend Developer -----
    Person(
        "F1", "frontend", "Areeba Saleem", "rejected",
        {"javascript_react": 3, "html_css_accessibility": 3, "frontend_testing": 2,
         "api_integration": 3, "product_collaboration": 3},
        [edu("COMSATS University Lahore", "BS", "Software Engineering", "2019", "2023")],
        [job("Frontend Developer Intern", "Nexa Studio", "Jun 2023", "Dec 2023",
             "Built React components for a marketing site; turned Figma designs into "
             "responsive HTML and CSS; loaded content from a REST API. Pages were tested by "
             "hand in Chrome and Firefox.")],
        [project("recipe-box", ["React", "JavaScript"],
                 "Recipe search app that uses a public REST API.")],
        ["JavaScript", "React", "HTML", "CSS", "Figma"],
        self_id=ids("woman", "under_25", first_generation="yes"),
        shortlist_reason="Possible match: React components and responsive pages in an "
        "internship.",
        cards=(
            Card({"javascript_react": (3, "Built the component, needed help with state "
                                          "lifting."),
                  "html_css_accessibility": (3, "Responsive layout fine; no keyboard focus "
                                                "handling."),
                  "frontend_testing": (2, "Has not written automated tests.")},
                 "no", "Good start; testing and accessibility are below what the role needs."),
            Card({"javascript_react": (3, "Comfortable with hooks."),
                  "html_css_accessibility": (2, "Did not know how a screen reader reads the "
                                                "form."),
                  "frontend_testing": (2, "Manual testing only.")},
                 "no", "Encourage her to reapply after more product work."),
        ),
        decision_reason="Both interviewers say no: accessibility, a must-have, and testing were "
        "below the level of the role.",
    ),
    Person(
        "F2", "frontend", "Haris Mehmood", "upcoming",
        {"javascript_react": 4, "html_css_accessibility": 4, "frontend_testing": 4,
         "api_integration": 4, "product_collaboration": 3},
        [edu("National University of Sciences and Technology", "BE", "Software Engineering",
             "2016", "2020")],
        [job("Frontend Engineer", "Saffron Systems", "Oct 2021", "Present",
             "Builds React and TypeScript screens for a payments dashboard. Fixed the issues "
             "of a WCAG audit (keyboard focus, ARIA labels). Writes component tests with "
             "Vitest and Testing Library. Integrates REST and GraphQL APIs. Works with the "
             "product designer in Figma.")],
        [project("form-checklist", ["TypeScript", "React"],
                 "Open-source checklist app for building accessible forms.",
                 f"{GITHUB}haris/form-checklist")],
        ["TypeScript", "React", "Vitest", "Testing Library", "CSS", "GraphQL"],
        github="haris",
        recorded=(gh_profile("haris"), gh_repo("proj-0", "haris", "form-checklist", 154)),
        self_id=ids("man", "25_34"),
        shortlist_reason="Suggested: accessibility, testing and TypeScript in production, "
        "verified repository.",
    ),
    Person(
        "F3", "frontend", "Laiba Zafar", "invited",
        {"javascript_react": 4, "html_css_accessibility": 3, "frontend_testing": 3,
         "api_integration": 3, "product_collaboration": 4},
        [edu("Bahria University", "BS", "Computer Science", "2017", "2021")],
        [job("UI Developer", "Margalla Digital", "Aug 2022", "Present",
             "Develops React pages with Tailwind CSS for an online store; wrote Cypress tests "
             "for the checkout flow; connects pages to the REST backend; works daily with "
             "designers and the product owner.")],
        skills=["React", "JavaScript", "Tailwind", "Cypress", "Figma"],
        self_id=ids("woman", "25_34"),
        shortlist_reason="Suggested: React and end-to-end tests in a product, close work with "
        "design.",
    ),
    Person(
        "F4", "frontend", "Junaid Akram", "screened",
        {"javascript_react": 3, "html_css_accessibility": 1, "frontend_testing": None,
         "api_integration": 3, "product_collaboration": 2},
        [edu("University of Central Punjab", "BS", "Computer Science", "2018", "2022")],
        [job("JavaScript Developer", "Bolan Data Services", "Jan 2023", "Present",
             "Writes Node.js scripts and React widgets for internal reports; calls REST APIs "
             "of the reporting backend; builds what the team lead specifies.")],
        skills=["JavaScript", "React", "Node.js", "HTML"],
        self_id=ids("man", "25_34"),
    ),
    Person(
        "F5", "frontend", "Maham Riaz", "screened",
        {"javascript_react": 3, "html_css_accessibility": 3, "frontend_testing": 2,
         "api_integration": None, "product_collaboration": 3},
        [edu("Kinnaird College for Women", "BS", "Computer Science", "2008", "2012")],
        [job("Frontend Developer (freelance)", "Self-employed", "Jan 2021", "Present",
             "Builds responsive HTML and CSS themes and small React components; meets clients "
             "to agree on designs; sites are tested by hand in several browsers.")],
        [project("portfolio-site", ["HTML", "CSS", "JavaScript"],
                 "Personal portfolio with accessible navigation: skip links, alt text and "
                 "visible focus styles.")],
        ["HTML", "CSS", "JavaScript", "React"],
        self_id=ids("woman", "35_44", disability="yes"),
    ),
    Person(
        "F6", "frontend", "Shayan Abbas", "shortlist_reject",
        {"javascript_react": 2, "html_css_accessibility": 2, "frontend_testing": None,
         "api_integration": None, "product_collaboration": 2},
        [edu("National College of Arts", "BFA", "Communication Design", "2016", "2020")],
        [job("Graphic Designer", "Swat Logistics", "Sep 2020", "Present",
             "Designs social media posts and edits the HTML pages of the company website with "
             "the marketing team.")],
        skills=["Photoshop", "HTML", "CSS", "JavaScript"],
        shortlist_reason="Design role; JavaScript only listed as a skill and no React work.",
    ),
    Person(
        "F7", "frontend", "Esha Kamal", "screened",
        {"javascript_react": 3, "html_css_accessibility": 3, "frontend_testing": 3,
         "api_integration": 2, "product_collaboration": 3},
        [edu("FAST National University", "BS", "Software Engineering", "2019", "2023")],
        [job("Junior React Developer", "Ravi Software House", "Feb 2024", "Present",
             "Builds React forms with validation; writes Jest unit tests; styles pages with CSS "
             "modules; connects the forms to the REST backend; reviews pull requests with the "
             "team.")],
        skills=["React", "JavaScript", "Jest", "CSS"],
        self_id=ids("woman", "under_25"),
    ),
)  # fmt: skip

NOTES = {
    # code -> (author key, text): team notes on the candidate page
    "B4": (
        "recruiter1",
        "Panel split on SQL depth (strong yes and no). Asked Imran and Hina to compare notes "
        "before we decide; see the interview results tab.",
    ),
}

REVIEW_REQUEST = (
    "B3",
    "I think my campus-eats project and my internship were not fully considered. Could someone "
    "look again at the SQL part of the interview?",
)

# The feedback the recruiter wrote over the generated draft before approving it, per rubric
# dimension; the seed uses the text for each dimension the draft picked.
FEEDBACK = {
    "B3": {
        "python_backend": "Python backend development: your Flask endpoints at Indus Cloudworks "
        "and the campus-eats API show you can build a working web service.",
        "api_design": "REST API design: your endpoints were well structured, with sensible "
        "validation and status codes.",
        "teamwork": "Teamwork: building campus-eats in a team of three, and working with QA on "
        "bug reports, came across clearly.",
        "sql_databases": "SQL and databases: we would have liked to see more practice with joins "
        "and aggregation, for instance how a LEFT JOIN changes the number of rows.",
        "delivery_tooling": "Git, CI and deployment: a project with automated tests in CI and a "
        "deployment, even a small one, would strengthen a future application.",
    },
    "D1": {
        "visualisation": "Dashboards: your weekly sales dashboards in Power BI were a clear "
        "strength.",
        "business_communication": "Communicating findings: you explained your sales findings in "
        "a way a store manager could act on.",
        "sql_analysis": "SQL: your reporting queries were correct; checking results for "
        "duplicate rows would make them more reliable.",
        "python_wrangling": "Python: your housing-prices project shows you can clean and explore "
        "data with pandas.",
        "statistics": "Statistics: we would have liked to see more experience choosing and "
        "explaining tests, such as when a paired test is needed and what a confidence interval "
        "says.",
    },
    "F1": {
        "javascript_react": "React: you built working components with hooks during your "
        "internship and in recipe-box.",
        "api_integration": "Working with APIs: loading content from a REST API in your projects "
        "worked well.",
        "product_collaboration": "Working with design: turning Figma designs into responsive "
        "pages was a strength.",
        "html_css_accessibility": "Accessibility: we would have liked to see more work with "
        "keyboard focus and screen readers, for instance on forms.",
        "frontend_testing": "Testing: automated component tests (Testing Library with Jest or "
        "Vitest) would strengthen a future application.",
    },
}
