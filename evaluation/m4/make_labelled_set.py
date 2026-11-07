"""Generate the labelled CV set used to calibrate scoring (M4).

    python -m evaluation.m4.make_labelled_set [--set first|hard] [--out data/eval/labelled]

Writes 12 synthetic CVs as PDFs for the Junior Backend Engineer job, labels.json (the intended
level 1-5, or null, for every rubric dimension, plus the intended overall rank) and a copy of the
fixed rubric. Everything is invented; no real person is described.

Each CV is written so that the true level of every dimension follows from its text under the
rubric in fixtures/rubric_backend.json. For the technical dimensions the intended level is also
re-derived from the CV's own facts by `derive_level` and the script refuses to write a set whose
labels disagree with it, so a typo in a label cannot slip through.

`--set hard` writes the second, harder set (evaluation/m4/hard_set.py, 16 CVs, into
data/eval/labelled_hard/) whose labels are justified in writing per dimension instead of being
derived from keyword hits.
"""

import argparse
import json
import shutil
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from fpdf import FPDF

HERE = Path(__file__).parent
RUBRIC = HERE / "fixtures" / "rubric_backend.json"
DIMS = [
    "python_proficiency",
    "api_experience",
    "postgresql_experience",
    "git_experience",
    "docker_experience",
    "cloud_experience",
    "teamwork",
    "communication",
]
TECHNICAL = DIMS[:6]
# Words that show a dimension is used. Only for the consistency check below.
KEYWORDS = {
    "python_proficiency": ["python"],
    "api_experience": ["api", "rest"],
    "postgresql_experience": ["postgres"],
    "git_experience": ["git"],
    "docker_experience": ["docker"],
    "cloud_experience": ["aws", "gcp", "google cloud", "azure"],
}


@dataclass
class Job:
    title: str
    org: str
    start: str  # "Mar 2022"
    end: str
    bullets: list[str]


@dataclass
class Project:
    name: str
    tech: list[str]
    text: str
    substantial: bool = False


@dataclass
class CV:
    slug: str
    name: str
    group: str  # strong | modest_strong | medium | career_changer | weak | contradiction | sparse
    summary: str
    jobs: list[Job]
    projects: list[Project]
    education: list[str]
    skills: list[str]
    labels: dict[str, int | None]
    extra: list[tuple[str, list[str]]] = field(default_factory=list)  # more sections
    note: str = ""  # why a label is what it is, when it is not obvious
    skip_check: tuple[str, ...] = ()  # dimensions whose label is not derivable from the facts
    why: dict[str, str] = field(default_factory=dict)  # hard set: justification per dimension

    @property
    def email(self) -> str:
        return f"{self.slug.replace('_', '.')}@example.com"


MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def month_index(label: str) -> int:
    name, year = label.split()
    return int(year) * 12 + MONTHS[name]


def months(job: Job) -> int:
    """Whole months worked, counting both the first and the last month."""
    return max(0, month_index(job.end) - month_index(job.start) + 1)


def derive_level(cv: CV, dim: str) -> int | None:
    """The rubric's level for a technical dimension, from the CV's facts."""
    words = KEYWORDS[dim]

    def hit(text: str) -> bool:
        return any(w in text.lower() for w in words)

    job_months = sum(months(j) for j in cv.jobs if hit(" ".join(j.bullets)))
    projects = [p for p in cv.projects if hit(" ".join(p.tech) + " " + p.text)]
    substantial = sum(p.substantial for p in projects)
    small = any(not p.substantial for p in projects) or any(hit(e) for e in cv.education)
    listed = any(hit(s) for s in cv.skills)
    if job_months >= 36 and substantial >= 2:
        return 5
    if job_months >= 18 or substantial >= 2:
        return 4
    if job_months >= 6 or substantial >= 1:
        return 3
    if job_months > 0 or small:
        return 2
    return 1 if listed else None


CVS: list[CV] = [
    CV(
        slug="aisha_rahman",
        name="Aisha Rahman",
        group="strong",
        summary="Backend engineer with six years of experience building Python APIs for payment "
        "systems.",
        jobs=[
            Job(
                "Backend Engineer",
                "Ledgerly Payments",
                "Mar 2022",
                "Aug 2026",
                [
                    "Built and maintained REST APIs in Python with FastAPI, used by 40 client "
                    "integrations; documented and versioned them with OpenAPI.",
                    "Designed PostgreSQL schemas and migrations; added indexes that cut p95 "
                    "query time from 900 ms to 120 ms.",
                    "Containerised services with Docker and deployed them to AWS (ECS and RDS); "
                    "built CI pipelines that test and push images.",
                    "Worked in a team of seven with daily code review in Git pull requests; "
                    "mentored two junior engineers.",
                    "Wrote design documents and presented architecture changes to product "
                    "managers and customers.",
                ],
            ),
            Job(
                "Software Engineer",
                "Brightpath Systems",
                "Jul 2020",
                "Feb 2022",
                [
                    "Developed REST endpoints in Python with Django REST Framework and wrote "
                    "unit tests with pytest.",
                    "Modelled data in PostgreSQL and used Git feature branches with code review.",
                ],
            ),
        ],
        projects=[
            Project(
                "OpenLedger API",
                ["Python", "FastAPI", "PostgreSQL", "Git"],
                "Open-source double-entry ledger REST API hosted on GitHub, with 140 tests; "
                "used in production by a non-profit.",
                True,
            ),
            Project(
                "Webhook Relay",
                ["Python", "FastAPI", "PostgreSQL", "Git"],
                "REST service that retries failed webhooks, with 90 tests; runs in production "
                "on a single server and is versioned on GitHub.",
                True,
            ),
        ],
        education=["BSc Computer Science, Lakeshore University, 2016 - 2020"],
        skills=["Python", "FastAPI", "Django", "PostgreSQL", "Docker", "AWS", "Git", "pytest"],
        labels=dict(zip(DIMS, [5, 5, 5, 5, 4, 4, 5, 4], strict=True)),
    ),
    CV(
        slug="kwame_mensah",
        name="Kwame Mensah",
        group="strong",
        summary="Software engineer focused on data-heavy Python services running on Google Cloud.",
        jobs=[
            Job(
                "Software Engineer",
                "Tidewater Analytics",
                "Sep 2022",
                "Aug 2026",
                [
                    "Build and run REST APIs in Python (Flask) that serve dashboards for 200 "
                    "customers.",
                    "Own the PostgreSQL database: schema changes, backups and query tuning.",
                    "Package every service with Docker and deploy to Google Cloud Platform "
                    "(Cloud Run and Cloud SQL) through GitLab CI.",
                    "Work in a team of five using Git merge requests and code review.",
                    "Wrote the team's runbooks and demo each release to customers.",
                    "Spoke at PyCon Ghana 2025 about API design and published a blog series on "
                    "PostgreSQL tuning.",
                ],
            ),
            Job(
                "Junior Developer",
                "Kora Labs",
                "Jan 2021",
                "Aug 2022",
                [
                    "Wrote Python scripts and a Flask REST API for an inventory app, using Git.",
                ],
            ),
        ],
        projects=[
            Project(
                "Route Planner API",
                ["Python", "Flask", "PostgreSQL", "Docker", "Git"],
                "REST API that plans delivery routes, with 110 tests; deployed on Google Cloud "
                "Run and used by two courier companies.",
                True,
            ),
            Project(
                "Open Data Loader",
                ["Python", "Flask", "Docker", "Git"],
                "REST service that imports public datasets, with 70 tests; containerised with "
                "Docker and running on Google Cloud Run.",
                True,
            ),
        ],
        education=["BEng Computer Engineering, Volta Institute, 2016 - 2020"],
        skills=["Python", "Flask", "PostgreSQL", "Docker", "GCP", "Git", "GitLab CI"],
        labels=dict(zip(DIMS, [5, 5, 4, 5, 5, 5, 4, 5], strict=True)),
    ),
    CV(
        slug="mei_ling_tan",
        name="Mei-Ling Tan",
        group="modest_strong",
        summary="Developer who has been fortunate to work on backend services for a few years. "
        "Still learning every day.",
        jobs=[
            Job(
                "Developer",
                "Harbourline Freight",
                "Apr 2022",
                "Aug 2026",
                [
                    "Helped maintain the team's Python services and added some REST API "
                    "endpoints with FastAPI.",
                    "Did some work on PostgreSQL queries and migrations.",
                    "Helped move a few services into Docker containers and onto AWS.",
                    "Took part in code review of Git pull requests in a team of six.",
                    "Updated the README files and wiki pages for the services I touched, which "
                    "my teammates use.",
                ],
            ),
            Job(
                "Trainee Developer",
                "Orchid Software",
                "Oct 2021",
                "Mar 2022",
                ["Learned Python and Git while fixing small bugs."],
            ),
        ],
        projects=[
            Project(
                "Expense Tracker API",
                ["Python", "FastAPI", "PostgreSQL", "Git"],
                "A small REST API I wrote for a family business. It has 60 tests and has run "
                "on a home server for two years.",
                True,
            ),
            Project(
                "Booking Bot",
                ["Python", "FastAPI", "Git"],
                "A REST API behind a messaging bot used by a local gym. It has 85 tests and has "
                "run for 18 months.",
                True,
            ),
        ],
        education=["BSc Information Systems, Pinewood University, 2017 - 2021"],
        skills=["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "Git"],
        labels=dict(zip(DIMS, [5, 5, 4, 5, 4, 4, 4, 3], strict=True)),
        note="Same facts as a strong candidate, understated wording.",
    ),
    CV(
        slug="ngozi_eze",
        name="Ngozi Eze",
        group="medium",
        summary="Backend developer in healthcare software.",
        jobs=[
            Job(
                "Backend Developer",
                "Greenfield Health",
                "Jan 2024",
                "Aug 2026",
                [
                    "Develop REST APIs in Python with Django REST Framework.",
                    "Design PostgreSQL tables and write migrations.",
                    "Work in a team of six using Git pull requests and code review.",
                    "Wrote the API usage guide that the front-end team relies on.",
                ],
            )
        ],
        projects=[
            Project(
                "Clinic Scheduler",
                ["Python", "Django", "PostgreSQL", "Git"],
                "Appointment scheduling REST API with 70 tests; in use at three clinics.",
                True,
            )
        ],
        education=["BSc Computer Science, Riverbend University, 2019 - 2023"],
        skills=["Python", "Django", "PostgreSQL", "Git", "Docker"],
        labels=dict(zip(DIMS, [4, 4, 4, 4, 1, None, 4, 3], strict=True)),
    ),
    CV(
        slug="rafael_costa",
        name="Rafael Costa",
        group="career_changer",
        summary="Former site engineer who taught himself Python and now builds web services.",
        jobs=[
            Job(
                "Site Engineer",
                "Costa e Filhos Construction",
                "Mar 2016",
                "Dec 2024",
                ["Supervised concrete work on residential building sites."],
            ),
            Job(
                "Freelance Python Developer",
                "Self-employed",
                "Jan 2026",
                "Aug 2026",
                [
                    "Built a quote calculator web app in Python for two small contractors, "
                    "using Git.",
                    "Wrote a README with install steps for the contractors.",
                ],
            ),
        ],
        projects=[
            Project(
                "Site Inspection API",
                ["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "Git"],
                "REST API for logging site inspections, with 50 tests; packaged with Docker "
                "Compose and deployed on AWS (EC2 and RDS); in use on two building sites.",
                True,
            ),
            Project(
                "Concrete Mix Calculator",
                ["Python", "Git"],
                "Python library with 40 tests, versioned on Git and published on PyPI.",
                True,
            ),
        ],
        education=["BEng Civil Engineering, Atlantic Technical University, 2011 - 2015"],
        skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Git", "Excel"],
        labels=dict(zip(DIMS, [4, 3, 3, 4, 3, 3, None, 2], strict=True)),
    ),
    CV(
        slug="lucas_fernandez",
        name="Lucas Fernandez",
        group="medium",
        summary="Junior developer at a retail software company.",
        jobs=[
            Job(
                "Junior Developer",
                "Cobalt Retail",
                "Jun 2025",
                "Aug 2026",
                [
                    "Wrote Python code for the inventory REST API (Flask), about 12 endpoints.",
                    "Wrote SQL queries and migrations against PostgreSQL.",
                    "Used Git branches and pull requests in a team of four.",
                    "Wrote the setup guide that new developers on the team follow.",
                ],
            )
        ],
        projects=[
            Project(
                "Recipe Share API",
                ["Python", "FastAPI", "PostgreSQL", "Docker", "Git"],
                "REST API with login and 8 endpoints, 45 tests, and a Dockerfile with "
                "docker-compose; used by a cooking club.",
                True,
            ),
            Project(
                "Tutorial Deployment",
                ["AWS"],
                "Followed a tutorial to put a sample page on an AWS free-tier server.",
                False,
            ),
        ],
        education=["BSc Software Engineering, Andes Technical University, 2020 - 2024"],
        skills=["Python", "Flask", "FastAPI", "PostgreSQL", "Docker", "Git"],
        labels=dict(zip(DIMS, [3, 3, 3, 3, 3, 2, 3, 3], strict=True)),
    ),
    CV(
        slug="sven_johansson",
        name="Sven Johansson",
        group="medium",
        summary="Developer moving from Java to Python services.",
        jobs=[
            Job(
                "Software Developer",
                "Nordlicht Tech",
                "Mar 2025",
                "Oct 2025",
                [
                    "Built REST APIs in Java with Spring Boot.",
                    "Designed PostgreSQL tables for order data.",
                    "Used Git with code review in a team of eight.",
                ],
            ),
            Job(
                "Software Developer",
                "Nordlicht Tech",
                "Jan 2026",
                "Aug 2026",
                [
                    "Moved to the data team: write Python jobs that sync order data, using Git "
                    "and pair programming with a teammate.",
                    "Wrote the migration guide that the whole team follows.",
                ],
            ),
        ],
        projects=[],
        education=["BSc Computer Science, Baltic University, 2020 - 2024"],
        skills=["Java", "Python", "PostgreSQL", "Git", "Azure"],
        extra=[("Courses", ["Docker Fundamentals (online course, 2025)"])],
        labels=dict(zip(DIMS, [3, 3, 3, 3, 2, 1, 3, 3], strict=True)),
        skip_check=("docker_experience",),
        note="Docker is course-only (level 2); Azure is only in the skills list (level 1).",
    ),
    CV(
        slug="olamide_adeyemi",
        name="Olamide Adeyemi",
        group="contradiction",
        summary="Backend developer.",
        jobs=[
            Job(
                "Backend Developer",
                "Zenith Systems",
                "Mar 2024",
                "Mar 2021",
                [
                    "Built REST APIs in Python and Flask.",
                    "Managed PostgreSQL databases.",
                    "Deployed Docker containers to AWS.",
                    "Used Git with code review in a team of ten and mentored junior developers.",
                ],
            )
        ],
        projects=[
            Project(
                "Todo Flask App",
                ["Python", "Flask"],
                "Tutorial to-do list app; no tests.",
                False,
            )
        ],
        education=["BSc Computer Science, Savanna University, 2017 - 2021"],
        skills=["Python", "Git", "Linux"],
        labels=dict(zip(DIMS, [2, 2, 2, 1, 2, 2, 2, None], strict=True)),
        skip_check=(
            "api_experience",
            "postgresql_experience",
            "docker_experience",
            "cloud_experience",
        ),
        note=(
            "The only job ends before it starts, so its claims are contradicted. Dimensions "
            "backed only by that job are capped at level 2; Git is listed as a skill only (1)."
        ),
    ),
    CV(
        slug="hana_yoshida",
        name="Hana Yoshida",
        group="career_changer",
        summary="Former primary school teacher who completed a backend bootcamp this year.",
        jobs=[
            Job(
                "Teacher",
                "Sakura Elementary School",
                "Apr 2015",
                "Dec 2025",
                ["Taught mathematics to classes of 30 children."],
            ),
            Job(
                "Backend Developer Intern",
                "Kite Studio",
                "Jun 2026",
                "Aug 2026",
                ["Wrote Python scripts to import customer data and kept them in Git."],
            ),
        ],
        projects=[
            Project(
                "Pet Adoption API",
                ["Python", "Flask", "PostgreSQL", "Git"],
                "REST API with six endpoints, built with two other bootcamp students; no tests.",
                False,
            ),
            Project(
                "Weather Dashboard",
                ["Python"],
                "A script that fetches and prints forecasts.",
                False,
            ),
        ],
        education=[
            "Backend Web Development Bootcamp, CodeBridge Academy, Jan 2026 - May 2026",
            "BA Education, Hokuriku University, 2011 - 2015",
        ],
        skills=["Python", "Flask", "SQL", "Git"],
        labels=dict(zip(DIMS, [2, 2, 2, 2, None, None, 2, None], strict=True)),
    ),
    CV(
        slug="dmitri_volkov",
        name="Dmitri Volkov",
        group="weak",
        summary="Frontend developer with three years of React experience.",
        jobs=[
            Job(
                "Frontend Developer",
                "Pixelcraft",
                "Feb 2023",
                "Aug 2026",
                [
                    "Built React and TypeScript interfaces for an online shop.",
                    "Used Git every day in a team of five, with code review of teammates' work.",
                    "Wrote the Storybook documentation for components that the whole team uses.",
                ],
            )
        ],
        projects=[],
        education=["BSc Multimedia Technology, Kama University, 2018 - 2022"],
        skills=["JavaScript", "TypeScript", "React", "CSS", "Git", "Python (basic)"],
        labels=dict(zip(DIMS, [1, None, None, 4, None, None, 4, 3], strict=True)),
    ),
    CV(
        slug="fatima_almansouri",
        name="Fatima Al-Mansouri",
        group="weak",
        summary="Recent mathematics graduate looking for a first programming role.",
        jobs=[],
        projects=[
            Project(
                "Student Grades CLI",
                ["Python"],
                "Command-line program for a university course; no tests.",
                False,
            ),
            Project(
                "Library Database",
                ["PostgreSQL"],
                "Course project with PostgreSQL tables, built in a group of three students.",
                False,
            ),
        ],
        education=[
            "BSc Mathematics, Cedar University, 2021 - 2025",
            "Coursework: Introduction to Python (assignments); Databases (PostgreSQL)",
        ],
        skills=["Python", "Git", "PostgreSQL", "REST APIs", "Communication", "Excel"],
        labels=dict(zip(DIMS, [2, 1, 2, 1, None, None, 2, 1], strict=True)),
    ),
    CV(
        slug="tariq_hussain",
        name="Tariq Hussain",
        group="sparse",
        summary="Backend developer.",
        jobs=[Job("Software Developer", "Orbit Ltd", "Jan 2022", "Dec 2025", [])],
        projects=[],
        education=["BSc Computer Science"],
        skills=["Python", "Django", "PostgreSQL", "Git", "Teamwork"],
        labels=dict(zip(DIMS, [1, None, 1, 1, None, None, 1, None], strict=True)),
        note="Skills list only; the job has no description.",
    ),
]


def truth_score(labels: dict[str, int | None], weights: dict[str, float]) -> float:
    """Weighted level with null as 0, on the rubric's weights (the intended fit_adjusted / 20)."""
    return sum(weights[d] * (labels[d] or 0) for d in DIMS)


def check(cvs: list[CV]) -> None:
    for cv in cvs:
        assert set(cv.labels) == set(DIMS), cv.slug
        for dim in TECHNICAL:
            if dim in cv.skip_check:
                continue
            derived = derive_level(cv, dim)
            if derived != cv.labels[dim]:
                raise SystemExit(f"{cv.slug}.{dim}: label {cv.labels[dim]} but facts say {derived}")


def intended_ranking(cvs: list[CV], weights: dict[str, float]) -> list[str]:
    scored = sorted(((truth_score(c.labels, weights), c.slug) for c in cvs), reverse=True)
    values = [round(s, 6) for s, _ in scored]
    if len(set(values)) != len(values):
        raise SystemExit(f"two CVs have the same intended score: {scored}")
    return [slug for _, slug in scored]


# ---------- PDF ----------
def ascii_text(value: str) -> str:
    return value.encode("latin-1", "replace").decode("latin-1")


def render_pdf(cv: CV, path: Path) -> None:
    pdf = FPDF(format="A4")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, 16)
    pdf.add_page()

    def line(text: str, size=10.5, style="", gap=1.5, indent=0.0):
        pdf.set_font("Helvetica", style, size)
        pdf.set_x(18 + indent)
        pdf.multi_cell(0, 5.2, ascii_text(text), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(gap)

    def heading(text: str):
        pdf.ln(2)
        line(text.upper(), size=11, style="B", gap=1)

    line(cv.name, size=20, style="B", gap=1)
    phone = zlib.crc32(cv.slug.encode()) % 900 + 100
    line(f"{cv.email}   |   +44 7700 900{phone}", size=9.5, gap=3)
    if cv.summary:
        heading("Summary")
        line(cv.summary)
    if cv.jobs:
        heading("Experience")
        for job in cv.jobs:
            line(f"{job.title}, {job.org}", style="B", gap=0)
            line(f"{job.start} - {job.end}", size=9.5, gap=1)
            for bullet in job.bullets:
                line(f"- {bullet}", indent=3, gap=0.8)
            pdf.ln(1.5)
    if cv.projects:
        heading("Projects")
        for project in cv.projects:
            line(f"{project.name} ({', '.join(project.tech)})", style="B", gap=0)
            line(project.text, indent=3)
    if cv.education:
        heading("Education")
        for item in cv.education:
            line(item)
    for title, items in cv.extra:
        heading(title)
        for item in items:
            line(item)
    if cv.skills:
        heading("Skills")
        line(", ".join(cv.skills))
    pdf.output(str(path))


SETS = ("first", "hard")
DEFAULT_OUT = {"first": "data/eval/labelled", "hard": "data/eval/labelled_hard"}


def cvs_of(set_name: str) -> list[CV]:
    """The CVs of a set. The hard set is imported only when asked for."""
    if set_name == "first":
        return CVS
    if set_name == "hard":
        from .hard_set import HARD_CVS

        return HARD_CVS
    raise ValueError(f"unknown set {set_name!r}")


def build(out: Path, set_name: str = "first") -> None:
    cvs = cvs_of(set_name)
    rubric = json.loads(RUBRIC.read_text(encoding="utf-8"))
    weights = {d["key"]: d["weight"] for d in rubric["dimensions"]}
    assert list(weights) == DIMS
    if set_name == "first":
        check(cvs)  # the first set's labels are re-derived from keyword hits
    else:
        for cv in cvs:
            assert set(cv.labels) == set(cv.why) == set(DIMS), cv.slug
    ranking = intended_ranking(cvs, weights)

    out.mkdir(parents=True, exist_ok=True)
    labels = {}
    for cv in cvs:
        render_pdf(cv, out / f"{cv.slug}.pdf")
        labels[cv.slug] = {
            "name": cv.name,
            "group": cv.group,
            "levels": cv.labels,
            "intended_rank": ranking.index(cv.slug) + 1,
            "truth_fit_adjusted": round(truth_score(cv.labels, weights) / 5 * 100, 1),
            "note": cv.note,
        }
        if cv.why:
            labels[cv.slug]["justification"] = cv.why
    (out / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    shutil.copyfile(RUBRIC, out / "rubric_backend.json")
    print(f"Wrote {len(cvs)} CVs, labels.json and rubric_backend.json to {out}")
    for slug in ranking:
        item = labels[slug]
        print(f"  {item['intended_rank']:>2}. {item['name']:<20} {item['truth_fit_adjusted']:>5}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", dest="set_name", choices=SETS, default="first")
    parser.add_argument("--out", default=None, help="default: depends on --set")
    args = parser.parse_args()
    build(Path(args.out or DEFAULT_OUT[args.set_name]), args.set_name)


if __name__ == "__main__":
    main()
