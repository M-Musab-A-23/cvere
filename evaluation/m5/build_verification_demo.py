"""Build the CV used for the live check of credential verification (M5).

    python -m evaluation.m5.build_verification_demo [--out data/samples/verification_demo.pdf]

Reads the public repository list of the account owner's GitHub profile from the GitHub API (it
uses GITHUB_TOKEN from .env if set) and writes a CV that links to up to three of those repositories.
It adds claims whose expected outcome is known:

* a project linking to a repository that does not exist (expect unverifiable);
* a project claimed as "my project" that links to a large public repository the owner has not
  contributed to, pallets/flask (expect unverifiable: more than 100 contributors, so the list is
  incomplete), and a small one, octocat/Hello-World (expect contradicted: the list is complete);
* a publication with a real DOI and matching title (the owner is not an author, so expect
  unverifiable), and one whose DOI belongs to a different paper (expect contradicted);
* a LinkedIn link (always unverifiable).

The CV is a test fixture. It claims things on purpose that the checks should not confirm.
"""

import argparse
from pathlib import Path

import httpx
from fpdf import FPDF

from backend.app.config import settings

OWNER = "M-Musab-A-23"
NAME = "Muhammad Musab Abdullah"
EMAIL = "musab.demo@example.com"
DEFAULT_OUT = Path("data/samples/verification_demo.pdf")
MAX_REPOS = 3


def public_repositories(owner: str = OWNER) -> list[dict]:
    """The owner's public, non-fork repositories, most recently pushed first."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "CVere-Verifier/0.1"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    reply = httpx.get(
        f"https://api.github.com/users/{owner}/repos",
        params={"type": "owner", "sort": "pushed", "per_page": 100},
        headers=headers,
        timeout=15,
    )
    reply.raise_for_status()
    return [r for r in reply.json() if not r["fork"] and not r["private"]]


def ascii_text(text: str) -> str:
    return text.encode("ascii", "ignore").decode()


def pick(repos: list[dict]) -> list[dict]:
    """Up to three repositories that have a language and a description, newest first."""
    chosen = [r for r in repos if r.get("language") and r.get("description")]
    return chosen[:MAX_REPOS]


def render(repos: list[dict], path: Path) -> None:
    pdf = FPDF(format="A4")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, 16)
    pdf.add_page()

    def line(text: str, size=10.5, style="", gap=1.5, link: str | None = None):
        pdf.set_font("Helvetica", style, size)
        pdf.set_x(18)
        pdf.multi_cell(0, 5.2, ascii_text(text), new_x="LMARGIN", new_y="NEXT", link=link or "")
        pdf.ln(gap)

    def heading(text: str):
        pdf.ln(2)
        line(text.upper(), size=11, style="B", gap=1)

    def project(name: str, url: str, tech: str, text: str):
        line(name, style="B", gap=0)
        line(url, link=url, gap=0)
        line(f"Technologies: {tech}", gap=0)
        line(text)

    line(NAME, size=20, style="B", gap=1)
    line(f"{EMAIL}   |   +92 300 5550100", size=9.5, gap=1)
    line(f"GitHub: https://github.com/{OWNER}", link=f"https://github.com/{OWNER}", gap=0)
    line(
        "LinkedIn: https://www.linkedin.com/in/demo-candidate",
        link="https://www.linkedin.com/in/demo-candidate",
        gap=3,
    )

    heading("Education")
    line("BE Software Engineering, NUST SEECS, Islamabad", style="B", gap=0)
    line("2023 - 2027 (expected)", gap=2)

    heading("Experience")
    line("Independent software developer", style="B", gap=0)
    line("2024 - Present", gap=0)
    line(
        "Built and published several Python and web projects on GitHub, including the "
        "projects listed below."
    )

    heading("Projects")
    for repo in repos:
        project(
            repo["name"],
            repo["html_url"],
            repo["language"],
            f"{repo['description'].rstrip('.')}. Built by me.",
        )
    project(
        "Orbit Planner",
        f"https://github.com/{OWNER}/orbit-planner-9f3",
        "Python",
        "A scheduling tool for satellite passes.",
    )
    project(
        "Flask",
        "https://github.com/pallets/flask",
        "Python",
        "My project: a lightweight web framework for Python that I built and maintain.",
    )
    project(
        "Hello World",
        "https://github.com/octocat/Hello-World",
        "Git",
        "My project: a first repository that I created to learn version control.",
    )

    heading("Skills")
    line("Python, JavaScript, HTML, React, Docker, Rust, Kubernetes, Teamwork")

    heading("Publications")
    line(
        "Deep Residual Learning for Image Recognition. CVPR 2016. "
        "https://doi.org/10.1109/CVPR.2016.90",
        link="https://doi.org/10.1109/CVPR.2016.90",
    )
    line(
        "Graph Neural Networks for Customer Churn Prediction. Journal of Data Science 2025. "
        "https://doi.org/10.1038/nature14539",
        link="https://doi.org/10.1038/nature14539",
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(path))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    repos = pick(public_repositories())
    for repo in repos:
        print(f"using public repository {repo['full_name']} ({repo['language']})")
    render(repos, args.out)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
