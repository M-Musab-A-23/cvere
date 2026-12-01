"""Generate the labelled CV set used to measure parsing (M3).

    python -m evaluation.m3.make_parse_set [--out data/eval/parse]

Writes one PDF per case plus ``labels.json``. Every CV is invented and every label is the value
a perfect parser should return, so the metrics in ``metrics.py`` have a fixed truth to score
against. The set deliberately covers the layouts that break naive parsers: a two-page CV, a
two-column CV, section headings with content on the same line, a CV with no headings at all,
link-heavy headers and the sections beyond education and experience.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fpdf import FPDF

HERE = Path(__file__).parent
DEFAULT_OUT = Path("data/eval/parse")


def write_pdf(path: Path, pages: list[list[tuple]]) -> str:
    """One page per list; each item is (x, y, text) or (x, y, text, link)."""
    pdf = FPDF()
    pdf.set_auto_page_break(False)
    pdf.set_font("Helvetica", size=11)
    for items in pages:
        pdf.add_page()
        for item in items:
            x, y, text = item[:3]
            link = item[3] if len(item) > 3 else ""
            pdf.set_xy(x, y)
            pdf.cell(0, 6, text, link=link)
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(path))
    return str(path)


def page(lines: list[str | tuple], start: float = 20, step: float = 7, x: float = 10):
    items = []
    for index, line in enumerate(lines):
        y = start + step * index
        if isinstance(line, tuple):
            items.append((x, y, line[0], line[1]))
        else:
            items.append((x, y, line))
    return items


def profile_labels(
    *,
    name,
    email=None,
    phone=None,
    location=None,
    headline=None,
    summary=None,
    education=(),
    experience=(),
    projects=(),
    skills=(),
    publications=(),
    certifications=(),
    awards=(),
    languages=(),
    interests=(),
    links=(),
    identifiers=(),
):
    """Build a label record in the same shape as ``Profile.model_dump()``."""
    return {
        "name": name,
        "email": email,
        "phone": phone,
        "location": location,
        "headline": headline,
        "summary": summary,
        "education": list(education),
        "experience": list(experience),
        "projects": list(projects),
        "skills": list(skills),
        "publications": list(publications),
        "certifications": list(certifications),
        "awards": list(awards),
        "languages": list(languages),
        "interests": list(interests),
        "links": list(links),
        "identifiers": list(identifiers),
    }


CASES: list[dict] = [
    {
        "slug": "standard",
        "pages": [
            page(
                [
                    "Aisha Rahman",
                    "Senior Backend Engineer",
                    "aisha.rahman@example.com | +92 300 1234567",
                    "Location: Lahore, Pakistan",
                    ("Portfolio: aisharahman.dev", "https://aisharahman.dev"),
                    (
                        "Code: github.com/aisha/evidence-checker",
                        "https://github.com/aisha/evidence-checker",
                    ),
                    "SUMMARY",
                    "Backend engineer with five years building evidence pipelines.",
                    "EDUCATION",
                    "BSc Computer Science",
                    "NUST, 2019 - 2023",
                    "CGPA: 3.8/4.0",
                    "EXPERIENCE",
                    "Senior Software Engineer",
                    "Acme Corp",
                    "Jan 2023 - Present",
                    "- Built the verification service",
                    "- Led a team of four",
                    "Software Engineer",
                    "Beta Systems, 2021 - 2023",
                    "Built APIs",
                ]
            )
        ],
        "labels": profile_labels(
            name="Aisha Rahman",
            email="aisha.rahman@example.com",
            phone="+92 300 1234567",
            location="Lahore, Pakistan",
            headline="Senior Backend Engineer",
            summary="Backend engineer with five years building evidence pipelines.",
            education=[
                {
                    "institution": "NUST",
                    "degree": "BSc Computer Science",
                    "start": "2019",
                    "end": "2023",
                    "grade": "3.8/4.0",
                }
            ],
            experience=[
                {
                    "title": "Senior Software Engineer",
                    "organization": "Acme Corp",
                    "start": "Jan 2023",
                    "end": "Present",
                },
                {
                    "title": "Software Engineer",
                    "organization": "Beta Systems",
                    "start": "2021",
                    "end": "2023",
                },
            ],
            links=[
                {"url": "https://aisharahman.dev", "kind": "portfolio"},
                {"url": "https://github.com/aisha/evidence-checker", "kind": "code_repository"},
            ],
        ),
    },
    {
        "slug": "two_page",
        "pages": [
            page(
                [
                    "Bilal Khan",
                    "Data Engineer",
                    "bilal.khan@example.com",
                    "+92 321 7654321",
                    "Location: Karachi, Pakistan",
                    "SUMMARY",
                    "Data engineer who builds reliable batch and streaming pipelines.",
                    "EDUCATION",
                    "BSc Software Engineering",
                    "FAST NUCES, 2018 - 2022",
                    "EXPERIENCE",
                    "Data Engineer",
                    "Northwind Analytics",
                    "2022 - Present",
                ]
            ),
            page(
                [
                    "EXPERIENCE",
                    "Junior Data Analyst",
                    "Southbank Retail, 2021 - 2022",
                    "- Built daily sales reports",
                    "SKILLS",
                    "Python, SQL, Airflow, dbt, PostgreSQL",
                    "CERTIFICATIONS",
                    "Google Data Analytics Certificate, Coursera, 2021",
                ]
            ),
        ],
        "labels": profile_labels(
            name="Bilal Khan",
            email="bilal.khan@example.com",
            phone="+92 321 7654321",
            location="Karachi, Pakistan",
            headline="Data Engineer",
            summary="Data engineer who builds reliable batch and streaming pipelines.",
            education=[
                {
                    "institution": "FAST NUCES",
                    "degree": "BSc Software Engineering",
                    "start": "2018",
                    "end": "2022",
                }
            ],
            experience=[
                {
                    "title": "Data Engineer",
                    "organization": "Northwind Analytics",
                    "start": "2022",
                    "end": "Present",
                },
                {
                    "title": "Junior Data Analyst",
                    "organization": "Southbank Retail",
                    "start": "2021",
                    "end": "2022",
                },
            ],
            skills=["Python", "SQL", "Airflow", "dbt", "PostgreSQL"],
            certifications=[
                {"name": "Google Data Analytics Certificate", "issuer": "Coursera", "date": "2021"}
            ],
        ),
    },
    {
        "slug": "two_column",
        "pages": [
            page(
                [
                    "Hina Malik",
                    "Mobile Developer",
                    "hina.malik@example.com",
                    "Location: Islamabad, Pakistan",
                ]
            )
            + page(
                [
                    "SKILLS",
                    "Kotlin",
                    "Swift",
                    "Flutter",
                    "Firebase",
                    "REST APIs",
                    "Git",
                ],
                start=55,
                x=12,
            )
            + page(
                [
                    "SUMMARY",
                    "Mobile developer shipping Android and iOS apps since 2019.",
                    "EXPERIENCE",
                    "Android Developer",
                    "Lumen Apps",
                    "2020 - Present",
                    "- Migrated the app to Kotlin",
                    "EDUCATION",
                    "BSc Computer Science",
                    "NUST, 2015 - 2019",
                ],
                start=55,
                x=105,
            )
        ],
        "labels": profile_labels(
            name="Hina Malik",
            email="hina.malik@example.com",
            location="Islamabad, Pakistan",
            headline="Mobile Developer",
            summary="Mobile developer shipping Android and iOS apps since 2019.",
            education=[
                {
                    "institution": "NUST",
                    "degree": "BSc Computer Science",
                    "start": "2015",
                    "end": "2019",
                }
            ],
            experience=[
                {
                    "title": "Android Developer",
                    "organization": "Lumen Apps",
                    "start": "2020",
                    "end": "Present",
                }
            ],
            skills=["Kotlin", "Swift", "Flutter", "Firebase", "REST APIs", "Git"],
        ),
    },
    {
        "slug": "inline_headings",
        "pages": [
            page(
                [
                    "Omar Farooq",
                    "omar.farooq@example.com",
                    "+92 333 1112223",
                    "Education: BSc Computer Science, NUST, 2016 - 2020",
                    "Experience: Software Engineer, Acme Corp, 2020 - 2023",
                    "Experience: Senior Engineer, Beta Systems, 2023 - Present",
                    "Skills: Python, Go, Docker, Kubernetes",
                ]
            )
        ],
        "labels": profile_labels(
            name="Omar Farooq",
            email="omar.farooq@example.com",
            phone="+92 333 1112223",
            education=[
                {
                    "institution": "NUST",
                    "degree": "BSc Computer Science",
                    "start": "2016",
                    "end": "2020",
                }
            ],
            experience=[
                {
                    "title": "Software Engineer",
                    "organization": "Acme Corp",
                    "start": "2020",
                    "end": "2023",
                },
                {
                    "title": "Senior Engineer",
                    "organization": "Beta Systems",
                    "start": "2023",
                    "end": "Present",
                },
            ],
            skills=["Python", "Go", "Docker", "Kubernetes"],
        ),
    },
    {
        "slug": "no_headings",
        "pages": [
            page(
                [
                    "Sana Yousaf",
                    "sana.yousaf@example.com",
                    "Lahore, Pakistan",
                    "BSc Computer Science, Punjab University, 2017 - 2021",
                    "Software Engineer at Techline, 2021 - 2023",
                    "Senior Software Engineer at Cloudline, 2023 - Present",
                    "Python, Django, PostgreSQL, AWS",
                ]
            )
        ],
        "labels": profile_labels(
            name="Sana Yousaf",
            email="sana.yousaf@example.com",
            location="Lahore, Pakistan",
            education=[
                {
                    "institution": "Punjab University",
                    "degree": "BSc Computer Science",
                    "start": "2017",
                    "end": "2021",
                }
            ],
            experience=[
                {
                    "title": "Software Engineer",
                    "organization": "Techline",
                    "start": "2021",
                    "end": "2023",
                },
                {
                    "title": "Senior Software Engineer",
                    "organization": "Cloudline",
                    "start": "2023",
                    "end": "Present",
                },
            ],
            skills=["Python", "Django", "PostgreSQL", "AWS"],
        ),
    },
    {
        "slug": "link_heavy",
        "pages": [
            page(
                [
                    "Zara Sheikh",
                    "Frontend Engineer",
                    "zara.sheikh@example.com",
                    ("Portfolio: zarash.ekh", "https://zarash.ekh"),
                    ("Code: github.com/zara/ui-kit", "https://github.com/zara/ui-kit"),
                    (
                        "GitLab: gitlab.com/zara/design-system",
                        "https://gitlab.com/zara/design-system",
                    ),
                    ("LinkedIn: linkedin.com/in/zarasheikh", "https://linkedin.com/in/zarasheikh"),
                    "SKILLS",
                    "TypeScript, React, Next.js, CSS",
                    "PROJECTS",
                    "UI Kit",
                    "A component library used by four teams.",
                    "https://github.com/zara/ui-kit",
                ]
            )
        ],
        "labels": profile_labels(
            name="Zara Sheikh",
            email="zara.sheikh@example.com",
            headline="Frontend Engineer",
            projects=[
                {
                    "name": "UI Kit",
                    "description": "A component library used by four teams.",
                    "link": "https://github.com/zara/ui-kit",
                }
            ],
            skills=["TypeScript", "React", "Next.js", "CSS"],
            links=[
                {"url": "https://zarash.ekh", "kind": "portfolio"},
                {"url": "https://github.com/zara/ui-kit", "kind": "code_repository"},
                {"url": "https://gitlab.com/zara/design-system", "kind": "code_repository"},
                {"url": "https://linkedin.com/in/zarasheikh", "kind": "linkedin"},
            ],
        ),
    },
    {
        "slug": "publications",
        "pages": [
            page(
                [
                    "Dr. Imran Qureshi",
                    "imran.qureshi@example.com",
                    "Location: Lahore, Pakistan",
                    "PUBLICATIONS",
                    "Evidence Chains for Hiring",
                    "IEEE Conference on Software Engineering, 2024",
                    "Grounded Scoring of Candidate Claims",
                    "ACM Transactions on Software Engineering, 2023",
                    "A Survey of CV Parsing",
                    "Journal of Information Systems, 2021",
                ]
            )
        ],
        "labels": profile_labels(
            name="Dr. Imran Qureshi",
            email="imran.qureshi@example.com",
            location="Lahore, Pakistan",
            publications=[
                {
                    "title": "Evidence Chains for Hiring",
                    "venue": "IEEE Conference on Software Engineering",
                    "year": "2024",
                },
                {
                    "title": "Grounded Scoring of Candidate Claims",
                    "venue": "ACM Transactions on Software Engineering",
                    "year": "2023",
                },
                {
                    "title": "A Survey of CV Parsing",
                    "venue": "Journal of Information Systems",
                    "year": "2021",
                },
            ],
        ),
    },
    {
        "slug": "certifications",
        "pages": [
            page(
                [
                    "Mariam Aziz",
                    "mariam.aziz@example.com",
                    "CERTIFICATIONS",
                    "AWS Certified Solutions Architect",
                    "Amazon Web Services, 2023",
                    "Credential ID AWS-12345",
                    (
                        "Credential: https://credly.com/badges/AWS-12345",
                        "https://credly.com/badges/AWS-12345",
                    ),
                    "Certified Kubernetes Administrator",
                    "Cloud Native Computing Foundation, 2022",
                    "Credential ID CKA-9988",
                ]
            )
        ],
        "labels": profile_labels(
            name="Mariam Aziz",
            email="mariam.aziz@example.com",
            certifications=[
                {
                    "name": "AWS Certified Solutions Architect",
                    "issuer": "Amazon Web Services",
                    "date": "2023",
                    "credential_id": "AWS-12345",
                },
                {
                    "name": "Certified Kubernetes Administrator",
                    "issuer": "Cloud Native Computing Foundation",
                    "date": "2022",
                    "credential_id": "CKA-9988",
                },
            ],
            links=[{"url": "https://credly.com/badges/AWS-12345", "kind": "certificate"}],
            identifiers=["https://credly.com/badges/AWS-12345"],
        ),
    },
    {
        "slug": "skills_matrix",
        "pages": [
            page(
                [
                    "Nadia Iqbal",
                    "nadia.iqbal@example.com",
                    "SKILLS",
                    "Languages: Python, TypeScript, SQL",
                    "Frameworks: FastAPI, React, Next.js",
                    "Tools: Docker, Git, GitHub Actions",
                    "LANGUAGES",
                    "English (Native), Urdu (Fluent)",
                    "INTERESTS",
                    "Open source, Chess",
                ]
            )
        ],
        "labels": profile_labels(
            name="Nadia Iqbal",
            email="nadia.iqbal@example.com",
            skills=[
                "Python",
                "TypeScript",
                "SQL",
                "FastAPI",
                "React",
                "Next.js",
                "Docker",
                "Git",
                "GitHub Actions",
            ],
            languages=["English (Native)", "Urdu (Fluent)"],
            interests=["Open source", "Chess"],
        ),
    },
    {
        "slug": "minimal",
        "pages": [page(["Hassan Raza", "hassan.raza@example.com"])],
        "labels": profile_labels(name="Hassan Raza", email="hassan.raza@example.com"),
    },
]


def write_set(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    labels = {}
    for case in CASES:
        write_pdf(out / f"{case['slug']}.pdf", case["pages"])
        labels[case["slug"]] = case["labels"]
    (out / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    return labels


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    labels = write_set(args.out)
    print(f"Wrote {len(labels)} CVs and labels.json to {args.out}")


if __name__ == "__main__":
    main()
