"""Generate the M3 stress set: CVs shaped the way real CVs are, not the way parsers like them.

    python -m evaluation.m3.make_stress_set [--out data/eval/m3_stress]

The base set (``make_parse_set.py``) checks the layouts the parser was designed around. This set
checks the ones a hiring pipeline in Pakistan meets in practice, so a weakness shows up here
before it shows up on a real candidate:

* Pakistani conventions: Matric / FSc / BS rows, CGPA out of 4, a CNIC number that must not be
  read as a phone, +92 and 03xx phones, sector-style addresses (G-11/2, Islamabad).
* Different professions, because the rubric differs by profession: an academic CV (teaching,
  numbered publications with DOIs, Google Scholar and ORCID), a designer CV (Behance, Dribbble,
  little text), a fresh graduate (final year project, no experience).
* Layouts: a sidebar CV with the name in the right column, education laid out as a table, bold
  headings with icons-as-bullets, heading synonyms ("Work History", "Academic Qualifications",
  "Technical Proficiencies"), all-caps names, a four-page senior CV.
* Text hazards: Unicode bullets and dashes, ligatures, Urdu script beside English, day-first and
  numeric dates ("09/2019 - 06/2023", "Sept'19 - Present", "Summer 2021").

Every CV is invented. The labels state only what a careful human reader would extract, in the
same shape as ``make_parse_set.profile_labels`` so ``run_parse_eval`` scores both sets.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from fpdf import FPDF

from .make_parse_set import profile_labels

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "backend" / "app" / "fonts"
DEFAULT_OUT = Path("data/eval/m3_stress")


@dataclass
class Item:
    """One piece of text placed on a page."""

    x: float
    y: float
    text: str
    size: float = 10.5
    bold: bool = False
    link: str = ""
    color: tuple[int, int, int] = (0, 0, 0)
    width: float = 0  # 0: to the right margin
    rtl: bool = False


@dataclass
class Case:
    slug: str
    pages: list[list[Item]]
    labels: dict
    note: str = ""
    rects: list[tuple[int, float, float, float, float, tuple[int, int, int]]] = field(
        default_factory=list
    )  # (page index, x, y, w, h, fill colour)


def _pdf() -> FPDF:
    pdf = FPDF()
    pdf.set_auto_page_break(False)
    pdf.add_font("DejaVu", "", str(FONTS / "DejaVuSans.ttf"))
    pdf.add_font("DejaVu", "B", str(FONTS / "DejaVuSans-Bold.ttf"))
    pdf.add_font("Naskh", "", str(FONTS / "NotoNaskhArabic-Regular.ttf"))
    pdf.set_text_shaping(True)
    return pdf


def render(case: Case, out: Path) -> str:
    pdf = _pdf()
    for index, items in enumerate(case.pages):
        pdf.add_page()
        for page_index, x, y, w, h, fill in case.rects:
            if page_index == index:
                pdf.set_fill_color(*fill)
                pdf.rect(x, y, w, h, style="F")
        for item in items:
            family = "Naskh" if item.rtl else "DejaVu"
            pdf.set_font(family, "B" if item.bold and not item.rtl else "", item.size)
            pdf.set_text_color(*item.color)
            pdf.set_xy(item.x, item.y)
            pdf.cell(item.width, item.size * 0.5, item.text, link=item.link)
    path = out / f"{case.slug}.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(path))
    return str(path)


def column(lines, x=15.0, y=18.0, step=6.2, size=10.5, width=0) -> list[Item]:
    """Lines top to bottom. A line is text, or (text, options) with options for Item."""
    items: list[Item] = []
    for line in lines:
        if line is None:
            y += step * 0.6
            continue
        text, options = (line, {}) if isinstance(line, str) else line
        items.append(
            Item(x=x, y=y, text=text, size=options.pop("size", size), width=width, **options)
        )
        y += step * (1.35 if items[-1].size > 13 else 1.0)
    return items


H = {"bold": True, "size": 12}  # a section heading


CASES: list[Case] = [
    Case(
        slug="pk_fresh_graduate",
        note=(
            "Pakistani fresh graduate: Matric/FSc/BS, CNIC that is not a phone, FYP, sector address"
        ),
        pages=[
            column(
                [
                    ("MUHAMMAD HAMZA TARIQ", {"bold": True, "size": 16}),
                    "House 12, Street 4, G-11/2, Islamabad",
                    "Cell: 0301-2345678  |  hamza.tariq@example.com",
                    "CNIC: 61101-1234567-1",
                    ("github.com/hamzatariq", {"link": "https://github.com/hamzatariq"}),
                    None,
                    ("CAREER OBJECTIVE", H),
                    "Fresh Software Engineering graduate seeking a backend developer role.",
                    None,
                    ("ACADEMIC QUALIFICATIONS", H),
                    "BS Software Engineering, COMSATS University Islamabad, 2020 - 2024",
                    "CGPA: 3.42/4.00",
                    "FSc Pre-Engineering, Punjab Group of Colleges, 2018 - 2020",
                    "Marks: 980/1100",
                    "Matric (Science), Islamabad Model School, 2016 - 2018",
                    None,
                    ("FINAL YEAR PROJECT", H),
                    "SmartAttend - Face Recognition Attendance System",
                    "Built a Flask and OpenCV system that marks class attendance from a camera.",
                    (
                        "github.com/hamzatariq/smartattend",
                        {"link": "https://github.com/hamzatariq/smartattend"},
                    ),
                    None,
                    ("TECHNICAL SKILLS", H),
                    "Languages: Python, Java, C++",
                    "Frameworks: Flask, Django, React",
                    "Databases: MySQL, MongoDB",
                    None,
                    ("LANGUAGES", H),
                    "English, Urdu, Punjabi",
                ]
            )
        ],
        labels=profile_labels(
            name="Muhammad Hamza Tariq",
            email="hamza.tariq@example.com",
            phone="0301-2345678",
            location="Islamabad",
            education=[
                {
                    "institution": "COMSATS University Islamabad",
                    "degree": "BS Software Engineering",
                },
                {"institution": "Punjab Group of Colleges", "degree": "FSc Pre-Engineering"},
                {"institution": "Islamabad Model School", "degree": "Matric (Science)"},
            ],
            projects=[{"name": "SmartAttend"}],
            skills=["Python", "Java", "C++", "Flask", "Django", "React", "MySQL", "MongoDB"],
            languages=["English", "Urdu", "Punjabi"],
            links=[
                {"url": "https://github.com/hamzatariq", "kind": "code_repository"},
                {"url": "https://github.com/hamzatariq/smartattend", "kind": "code_repository"},
            ],
        ),
    ),
    Case(
        slug="academic_lecturer",
        note="Lecturer CV: teaching, numbered publications with DOIs, Scholar and ORCID",
        pages=[
            column(
                [
                    ("Dr. Sana Iqbal", {"bold": True, "size": 16}),
                    "Assistant Professor, Department of Computer Science",
                    "sana.iqbal@example.edu.pk | +92 51 9085 1234 | Rawalpindi, Pakistan",
                    (
                        "Google Scholar: scholar.google.com/citations?user=AbC123XyZ",
                        {"link": "https://scholar.google.com/citations?user=AbC123XyZ"},
                    ),
                    (
                        "ORCID: 0000-0002-1825-0097",
                        {"link": "https://orcid.org/0000-0002-1825-0097"},
                    ),
                    None,
                    ("EDUCATION", H),
                    "PhD Computer Science, University of Glasgow, 2015 - 2019",
                    "MS Computer Science, NUST, 2012 - 2014",
                    None,
                    ("TEACHING EXPERIENCE", H),
                    "Assistant Professor, Air University, Sep 2019 - Present",
                    "Taught Machine Learning, Data Structures and Research Methods to 300+ "
                    "students.",
                    "Lecturer, Bahria University, Feb 2014 - Aug 2015",
                    None,
                    ("PUBLICATIONS", H),
                    "[1] S. Iqbal, A. Khan. Explainable Screening of Job Applicants. "
                    "IEEE Access, 2022.",
                    "doi:10.1109/ACCESS.2022.3141592",
                    "[2] S. Iqbal. Fairness Audits for Ranking Systems. "
                    "Information Sciences, 2021.",
                    "https://doi.org/10.1016/j.ins.2021.05.012",
                    None,
                    ("RESEARCH GRANTS", H),
                    "HEC NRPU Grant, PKR 4.5 million, 2021",
                ]
            )
        ],
        labels=profile_labels(
            name="Dr. Sana Iqbal",
            email="sana.iqbal@example.edu.pk",
            phone="+92 51 9085 1234",
            location="Rawalpindi, Pakistan",
            headline="Assistant Professor, Department of Computer Science",
            education=[
                {"institution": "University of Glasgow", "degree": "PhD Computer Science"},
                {"institution": "NUST", "degree": "MS Computer Science"},
            ],
            experience=[
                {"title": "Assistant Professor", "organization": "Air University"},
                {"title": "Lecturer", "organization": "Bahria University"},
            ],
            publications=[
                {"title": "Explainable Screening of Job Applicants"},
                {"title": "Fairness Audits for Ranking Systems"},
            ],
            links=[
                {
                    "url": "https://scholar.google.com/citations?user=AbC123XyZ",
                    "kind": "publication",
                },
                {"url": "https://orcid.org/0000-0002-1825-0097", "kind": "publication"},
                {"url": "https://doi.org/10.1109/ACCESS.2022.3141592", "kind": "publication"},
                {"url": "https://doi.org/10.1016/j.ins.2021.05.012", "kind": "publication"},
            ],
            identifiers=[
                "https://doi.org/10.1109/ACCESS.2022.3141592",
                "https://doi.org/10.1016/j.ins.2021.05.012",
            ],
        ),
    ),
    Case(
        slug="designer_portfolio",
        note="Designer: portfolio links carry the evidence, very little prose",
        pages=[
            column(
                [
                    ("Zara Ahmed", {"bold": True, "size": 18}),
                    "Product Designer",
                    "zara.ahmed@example.com  ·  +92 333 4455667  ·  Lahore",
                    ("behance.net/zaraahmed", {"link": "https://www.behance.net/zaraahmed"}),
                    ("dribbble.com/zara", {"link": "https://dribbble.com/zara"}),
                    ("Portfolio: zaraahmed.design", {"link": "https://zaraahmed.design"}),
                    None,
                    ("EXPERIENCE", H),
                    "Senior Product Designer — Daraz, Jan 2022 – Present",
                    "\u2022 Redesigned the checkout flow; conversion rose 12%.",
                    "Product Designer — Careem, Jun 2019 – Dec 2021",
                    None,
                    ("TOOLS", H),
                    "Figma · Adobe XD · Illustrator · Photoshop · Protopie",
                    None,
                    ("EDUCATION", H),
                    "BFA Communication Design, National College of Arts, 2015 – 2019",
                ]
            )
        ],
        labels=profile_labels(
            name="Zara Ahmed",
            email="zara.ahmed@example.com",
            phone="+92 333 4455667",
            location="Lahore",
            headline="Product Designer",
            education=[
                {
                    "institution": "National College of Arts",
                    "degree": "BFA Communication Design",
                }
            ],
            experience=[
                {"title": "Senior Product Designer", "organization": "Daraz"},
                {"title": "Product Designer", "organization": "Careem"},
            ],
            skills=["Figma", "Adobe XD", "Illustrator", "Photoshop", "Protopie"],
            links=[
                {"url": "https://www.behance.net/zaraahmed", "kind": "portfolio"},
                {"url": "https://dribbble.com/zara", "kind": "portfolio"},
                {"url": "https://zaraahmed.design", "kind": "portfolio"},
            ],
        ),
    ),
    Case(
        slug="sidebar_right_name",
        note="Two columns: a dark sidebar on the left with contacts and skills, name on the right",
        rects=[(0, 0, 0, 62, 297, (30, 41, 59))],
        pages=[
            column(
                [
                    ("CONTACT", {"bold": True, "color": (255, 255, 255)}),
                    ("omar.farooq@example.com", {"color": (255, 255, 255), "size": 8.5}),
                    ("+92 345 1122334", {"color": (255, 255, 255), "size": 8.5}),
                    ("Karachi, Pakistan", {"color": (255, 255, 255), "size": 8.5}),
                    None,
                    ("SKILLS", {"bold": True, "color": (255, 255, 255)}),
                    ("Go", {"color": (255, 255, 255), "size": 8.5}),
                    ("Kubernetes", {"color": (255, 255, 255), "size": 8.5}),
                    ("Terraform", {"color": (255, 255, 255), "size": 8.5}),
                    ("PostgreSQL", {"color": (255, 255, 255), "size": 8.5}),
                    ("AWS", {"color": (255, 255, 255), "size": 8.5}),
                ],
                x=6,
                width=54,
            )
            + column(
                [
                    ("Omar Farooq", {"bold": True, "size": 18}),
                    "Site Reliability Engineer",
                    None,
                    ("WORK HISTORY", H),
                    "Site Reliability Engineer, Systems Limited",
                    "March 2021 - Present",
                    "Ran 40 Kubernetes clusters with Terraform on AWS.",
                    "DevOps Engineer, NetSol Technologies",
                    "July 2018 - February 2021",
                    None,
                    ("EDUCATION", H),
                    "BE Computer Systems, NED University, 2014 - 2018",
                ],
                x=70,
            )
        ],
        labels=profile_labels(
            name="Omar Farooq",
            email="omar.farooq@example.com",
            phone="+92 345 1122334",
            location="Karachi, Pakistan",
            headline="Site Reliability Engineer",
            education=[{"institution": "NED University", "degree": "BE Computer Systems"}],
            experience=[
                {"title": "Site Reliability Engineer", "organization": "Systems Limited"},
                {"title": "DevOps Engineer", "organization": "NetSol Technologies"},
            ],
            skills=["Go", "Kubernetes", "Terraform", "PostgreSQL", "AWS"],
        ),
    ),
    Case(
        slug="education_table",
        note="Education laid out as a table: degree, institution, year and grade in columns",
        pages=[
            column(
                [
                    ("Ayesha Siddiqui", {"bold": True, "size": 16}),
                    "ayesha.siddiqui@example.com | 0322-9876543 | Faisalabad",
                    None,
                    ("EDUCATION", H),
                ]
            )
            + [
                Item(15, 52, "Degree", bold=True),
                Item(65, 52, "Institution", bold=True),
                Item(135, 52, "Year", bold=True),
                Item(165, 52, "CGPA", bold=True),
                Item(15, 59, "MS Data Science"),
                Item(65, 59, "ITU Lahore"),
                Item(135, 59, "2022"),
                Item(165, 59, "3.71"),
                Item(15, 66, "BS Statistics"),
                Item(65, 66, "University of Agriculture"),
                Item(135, 66, "2019"),
                Item(165, 66, "3.55"),
            ]
            + column(
                [
                    ("EXPERIENCE", H),
                    "Data Scientist, Jazz, Aug 2022 - Present",
                    "Built churn models in Python and scikit-learn for 70 million subscribers.",
                    None,
                    ("SKILLS", H),
                    "Python, R, SQL, scikit-learn, Power BI",
                ],
                y=78,
            )
        ],
        labels=profile_labels(
            name="Ayesha Siddiqui",
            email="ayesha.siddiqui@example.com",
            phone="0322-9876543",
            location="Faisalabad",
            education=[
                {"institution": "ITU Lahore", "degree": "MS Data Science"},
                {"institution": "University of Agriculture", "degree": "BS Statistics"},
            ],
            experience=[{"title": "Data Scientist", "organization": "Jazz"}],
            skills=["Python", "R", "SQL", "scikit-learn", "Power BI"],
        ),
    ),
    Case(
        slug="date_formats",
        note="Numeric, apostrophe and season dates; heading synonyms",
        pages=[
            column(
                [
                    ("Hassan Raza", {"bold": True, "size": 16}),
                    "Mobile Developer",
                    "hassan.raza@example.com, +92-300-1112223, Multan",
                    None,
                    ("PROFESSIONAL EXPERIENCE", H),
                    "Flutter Developer | Arbisoft | 09/2021 - Present",
                    "Shipped 6 Flutter apps with Firebase back ends.",
                    "Android Developer | Tkxel | 01/2019 - 08/2021",
                    "Mobile Intern | Folio3 | Summer 2018",
                    None,
                    ("ACADEMIC BACKGROUND", H),
                    "BS Computer Science | Bahauddin Zakariya University | Sept'14 - Jun'18",
                    None,
                    ("TECHNICAL PROFICIENCIES", H),
                    "Flutter, Dart, Kotlin, Firebase, Git",
                    None,
                    ("LICENSES & CERTIFICATIONS", H),
                    "Associate Android Developer, Google, 2020",
                    "Credential ID: AAD-2020-77431",
                ]
            )
        ],
        labels=profile_labels(
            name="Hassan Raza",
            email="hassan.raza@example.com",
            phone="+92-300-1112223",
            location="Multan",
            headline="Mobile Developer",
            education=[
                {
                    "institution": "Bahauddin Zakariya University",
                    "degree": "BS Computer Science",
                }
            ],
            experience=[
                {"title": "Flutter Developer", "organization": "Arbisoft"},
                {"title": "Android Developer", "organization": "Tkxel"},
                {"title": "Mobile Intern", "organization": "Folio3"},
            ],
            skills=["Flutter", "Dart", "Kotlin", "Firebase", "Git"],
            certifications=[{"name": "Associate Android Developer"}],
        ),
    ),
    Case(
        slug="urdu_mixed",
        note="English CV with the name repeated in Urdu script and an Urdu language line",
        pages=[
            column(
                [
                    ("Fatima Noor", {"bold": True, "size": 16}),
                    ("فاطمہ نور", {"rtl": True, "size": 14}),
                    "fatima.noor@example.com | +92 300 5550123 | Peshawar, Pakistan",
                    None,
                    ("EXPERIENCE", H),
                    "QA Engineer, 10Pearls, 2020 - Present",
                    "Automated 900 regression tests with Selenium and Cypress.",
                    None,
                    ("EDUCATION", H),
                    "BS Computer Science, University of Peshawar, 2016 - 2020",
                    None,
                    ("SKILLS", H),
                    "Selenium, Cypress, Postman, JIRA, Python",
                    None,
                    ("LANGUAGES", H),
                    "English, Urdu, Pashto",
                ]
            )
        ],
        labels=profile_labels(
            name="Fatima Noor",
            email="fatima.noor@example.com",
            phone="+92 300 5550123",
            location="Peshawar, Pakistan",
            education=[{"institution": "University of Peshawar", "degree": "BS Computer Science"}],
            experience=[{"title": "QA Engineer", "organization": "10Pearls"}],
            skills=["Selenium", "Cypress", "Postman", "JIRA", "Python"],
            languages=["English", "Urdu", "Pashto"],
        ),
    ),
    Case(
        slug="ml_engineer_links",
        note="ML engineer whose evidence lives on Hugging Face, Kaggle and a GitHub gist",
        pages=[
            column(
                [
                    ("Ali Hassan", {"bold": True, "size": 16}),
                    "Machine Learning Engineer",
                    "ali.hassan@example.com | +92 312 3456789 | Islamabad, Pakistan",
                    ("huggingface.co/alihassan", {"link": "https://huggingface.co/alihassan"}),
                    ("kaggle.com/alihassan", {"link": "https://www.kaggle.com/alihassan"}),
                    ("github.com/alihassan", {"link": "https://github.com/alihassan"}),
                    None,
                    ("EXPERIENCE", H),
                    "Machine Learning Engineer, Afiniti, Jun 2021 - Present",
                    "Fine-tuned Urdu speech models in PyTorch; WER fell from 31% to 18%.",
                    None,
                    ("PROJECTS", H),
                    "UrduASR",
                    "Open Urdu speech recognition model with 2k monthly downloads.",
                    (
                        "huggingface.co/alihassan/urdu-asr",
                        {"link": "https://huggingface.co/alihassan/urdu-asr"},
                    ),
                    None,
                    ("EDUCATION", H),
                    "MS Artificial Intelligence, NUST, 2019 - 2021",
                    None,
                    ("SKILLS", H),
                    "PyTorch, Transformers, Python, CUDA, Docker",
                ]
            )
        ],
        labels=profile_labels(
            name="Ali Hassan",
            email="ali.hassan@example.com",
            phone="+92 312 3456789",
            location="Islamabad, Pakistan",
            headline="Machine Learning Engineer",
            education=[{"institution": "NUST", "degree": "MS Artificial Intelligence"}],
            experience=[{"title": "Machine Learning Engineer", "organization": "Afiniti"}],
            projects=[{"name": "UrduASR"}],
            skills=["PyTorch", "Transformers", "Python", "CUDA", "Docker"],
            links=[
                {"url": "https://huggingface.co/alihassan", "kind": "code_repository"},
                {"url": "https://www.kaggle.com/alihassan", "kind": "code_repository"},
                {"url": "https://github.com/alihassan", "kind": "code_repository"},
                {"url": "https://huggingface.co/alihassan/urdu-asr", "kind": "code_repository"},
            ],
        ),
    ),
    Case(
        slug="senior_four_pages",
        note="Four-page senior CV: sections that continue across pages, repeated page footers",
        pages=[
            column(
                [
                    ("Kamran Akhtar", {"bold": True, "size": 16}),
                    "Engineering Manager",
                    "kamran.akhtar@example.com | +92 300 8889990 | Lahore, Pakistan",
                    None,
                    ("SUMMARY", H),
                    "Engineering manager with 14 years building payment platforms.",
                    None,
                    ("EXPERIENCE", H),
                    "Engineering Manager, JazzCash, Jan 2020 - Present",
                    "Led 4 teams (28 engineers) that moved payments to event-driven services.",
                    "Cut settlement time from T+2 to same day.",
                ]
            )
            + [Item(95, 285, "Page 1 of 4", size=8)],
            column(
                [
                    "Principal Engineer, Easypaisa, Mar 2016 - Dec 2019",
                    "Designed the wallet ledger in Java and Kafka; 5 million users.",
                    "Senior Software Engineer, i2c Inc, Jul 2012 - Feb 2016",
                    "Built card issuing APIs in Java and Oracle.",
                ]
            )
            + [Item(95, 285, "Page 2 of 4", size=8)],
            column(
                [
                    "Software Engineer, Ovex Technologies, Jun 2010 - Jun 2012",
                    None,
                    ("EDUCATION", H),
                    "MS Computer Science, LUMS, 2008 - 2010",
                    "BS Computer Science, FAST NUCES, 2004 - 2008",
                ]
            )
            + [Item(95, 285, "Page 3 of 4", size=8)],
            column(
                [
                    ("CERTIFICATIONS", H),
                    "AWS Certified Solutions Architect - Professional, Amazon Web Services, 2021",
                    "Certified ScrumMaster, Scrum Alliance, 2018",
                    None,
                    ("SKILLS", H),
                    "Java, Kafka, Kubernetes, PostgreSQL, System Design, Team Leadership",
                ]
            )
            + [Item(95, 285, "Page 4 of 4", size=8)],
        ],
        labels=profile_labels(
            name="Kamran Akhtar",
            email="kamran.akhtar@example.com",
            phone="+92 300 8889990",
            location="Lahore, Pakistan",
            headline="Engineering Manager",
            education=[
                {"institution": "LUMS", "degree": "MS Computer Science"},
                {"institution": "FAST NUCES", "degree": "BS Computer Science"},
            ],
            experience=[
                {"title": "Engineering Manager", "organization": "JazzCash"},
                {"title": "Principal Engineer", "organization": "Easypaisa"},
                {"title": "Senior Software Engineer", "organization": "i2c Inc"},
                {"title": "Software Engineer", "organization": "Ovex Technologies"},
            ],
            certifications=[
                {"name": "AWS Certified Solutions Architect - Professional"},
                {"name": "Certified ScrumMaster"},
            ],
            skills=[
                "Java",
                "Kafka",
                "Kubernetes",
                "PostgreSQL",
                "System Design",
                "Team Leadership",
            ],
        ),
    ),
    Case(
        slug="bullets_and_symbols",
        note="Unicode bullets, arrows, ligatures and en dashes everywhere",
        pages=[
            column(
                [
                    ("Rabia Khalid", {"bold": True, "size": 16}),
                    "Full Stack Developer",
                    "\u2709 rabia.khalid@example.com  \u260e +92 334 2223334  "
                    "\u2302 Hyderabad, Pakistan",
                    None,
                    ("▌EXPERIENCE", H),
                    "\u25b8 Full Stack Developer — Venturedive (Feb 2022 – Present)",
                    "   \u25e6 Built a Next.js and NestJS ofﬁce booking platform.",
                    "\u25b8 Junior Developer — Techlogix (Aug 2020 – Jan 2022)",
                    None,
                    ("▌EDUCATION", H),
                    "\u25b8 BS Software Engineering — Mehran UET (2016 – 2020)",
                    None,
                    ("▌SKILLS", H),
                    "\u2713 TypeScript  \u2713 Next.js  \u2713 NestJS  "
                    "\u2713 PostgreSQL  \u2713 Docker",
                ]
            )
        ],
        labels=profile_labels(
            name="Rabia Khalid",
            email="rabia.khalid@example.com",
            phone="+92 334 2223334",
            location="Hyderabad, Pakistan",
            headline="Full Stack Developer",
            education=[{"institution": "Mehran UET", "degree": "BS Software Engineering"}],
            experience=[
                {"title": "Full Stack Developer", "organization": "Venturedive"},
                {"title": "Junior Developer", "organization": "Techlogix"},
            ],
            skills=["TypeScript", "Next.js", "NestJS", "PostgreSQL", "Docker"],
        ),
    ),
    Case(
        slug="career_change_gap",
        note="Career change with a gap year and a freelance period; volunteering section",
        pages=[
            column(
                [
                    ("Usman Ghani", {"bold": True, "size": 16}),
                    "usman.ghani@example.com | +92 321 4445556 | Quetta, Pakistan",
                    None,
                    ("EXPERIENCE", H),
                    "Junior Web Developer, Ideagist, 2023 - Present",
                    "Freelance WordPress Developer, Fiverr, 2021 - 2023",
                    "Career break (family care), 2020 - 2021",
                    "Accounts Officer, Habib Bank Limited, 2015 - 2020",
                    None,
                    ("EDUCATION", H),
                    "BCom, University of Balochistan, 2011 - 2015",
                    None,
                    ("VOLUNTEERING", H),
                    "Code instructor, Code for Pakistan, 2022",
                    None,
                    ("SKILLS", H),
                    "PHP, WordPress, JavaScript, HTML, CSS",
                ]
            )
        ],
        labels=profile_labels(
            name="Usman Ghani",
            email="usman.ghani@example.com",
            phone="+92 321 4445556",
            location="Quetta, Pakistan",
            education=[{"institution": "University of Balochistan", "degree": "BCom"}],
            experience=[
                {"title": "Junior Web Developer", "organization": "Ideagist"},
                {"title": "Freelance WordPress Developer", "organization": "Fiverr"},
                {"title": "Accounts Officer", "organization": "Habib Bank Limited"},
            ],
            skills=["PHP", "WordPress", "JavaScript", "HTML", "CSS"],
        ),
    ),
    Case(
        slug="year_first_entries",
        note="Dates written before each entry, and a stated career break between two jobs",
        pages=[
            column(
                [
                    ("Hina Baig", {"bold": True, "size": 16}),
                    "hina.baig@example.com | 0333 7654321 | Rawalpindi",
                    None,
                    ("WORK HISTORY", H),
                    "2022 - Present  Data Analyst, Jazz",
                    "2019 - 2021  Career break, caring for a parent",
                    "2016 - 2019  MIS Officer, Askari Bank",
                    None,
                    ("EDUCATION", H),
                    "2012 - 2016  BS Statistics, Quaid-i-Azam University",
                    None,
                    ("SKILLS", H),
                    "SQL, Python, Power BI, Excel",
                ]
            )
        ],
        labels=profile_labels(
            name="Hina Baig",
            email="hina.baig@example.com",
            phone="0333 7654321",
            location="Rawalpindi",
            education=[{"institution": "Quaid-i-Azam University", "degree": "BS Statistics"}],
            experience=[
                {"title": "Data Analyst", "organization": "Jazz"},
                {"title": "MIS Officer", "organization": "Askari Bank"},
            ],
            skills=["SQL", "Python", "Power BI", "Excel"],
        ),
    ),
    Case(
        slug="certificate_heavy",
        note="Certificates with verification links, IDs and issuers in varied orders",
        pages=[
            column(
                [
                    ("Nida Shah", {"bold": True, "size": 16}),
                    "Cloud Engineer",
                    "nida.shah@example.com | +92 300 7778889 | Islamabad, Pakistan",
                    None,
                    ("CERTIFICATIONS", H),
                    (
                        "AWS Certified Developer - Associate (Credly)",
                        {
                            "link": "https://www.credly.com/badges/1a2b3c4d-1111-2222-3333-444455556666"
                        },
                    ),
                    "Amazon Web Services, issued Mar 2023",
                    (
                        "Google Cloud Professional Cloud Architect",
                        {"link": "https://www.credential.net/7f3e9a21-aaaa-bbbb-cccc-0123456789ab"},
                    ),
                    "Google Cloud, 2022, Credential ID 7F3E9A21",
                    (
                        "Deep Learning Specialization",
                        {
                            "link": "https://www.coursera.org/account/accomplishments/specialization/ABCD1234EFGH"
                        },
                    ),
                    "DeepLearning.AI on Coursera, 2021",
                    None,
                    ("EXPERIENCE", H),
                    "Cloud Engineer, Systems Limited, 2021 - Present",
                    None,
                    ("EDUCATION", H),
                    "BS Computer Science, Quaid-i-Azam University, 2017 - 2021",
                ]
            )
        ],
        labels=profile_labels(
            name="Nida Shah",
            email="nida.shah@example.com",
            phone="+92 300 7778889",
            location="Islamabad, Pakistan",
            headline="Cloud Engineer",
            education=[{"institution": "Quaid-i-Azam University", "degree": "BS Computer Science"}],
            experience=[{"title": "Cloud Engineer", "organization": "Systems Limited"}],
            certifications=[
                {"name": "AWS Certified Developer - Associate"},
                {"name": "Google Cloud Professional Cloud Architect"},
                {"name": "Deep Learning Specialization"},
            ],
            links=[
                {
                    "url": "https://www.credly.com/badges/1a2b3c4d-1111-2222-3333-444455556666",
                    "kind": "certificate",
                },
                {
                    "url": "https://www.credential.net/7f3e9a21-aaaa-bbbb-cccc-0123456789ab",
                    "kind": "certificate",
                },
                {
                    "url": "https://www.coursera.org/account/accomplishments/specialization/ABCD1234EFGH",
                    "kind": "certificate",
                },
            ],
        ),
    ),
    Case(
        slug="one_line_entries",
        note="Dense CV where every entry is a single line and sections have no blank lines",
        pages=[
            column(
                [
                    ("Saad Mehmood", {"bold": True, "size": 14}),
                    "saad.mehmood@example.com · 0300 1234123 · Sialkot",
                    ("EXPERIENCE", H),
                    "Backend Developer at Contour Software (2022–Present)",
                    "Software Engineer at Netsol (2020–2022)",
                    ("EDUCATION", H),
                    "BS CS from GCU Lahore (2016–2020)",
                    ("PROJECTS", H),
                    "InvoiceBot: Telegram bot that reads invoices with OCR (Python)",
                    "QuizHub: Quiz platform in Laravel with 5k users",
                    ("SKILLS", H),
                    "Python · Laravel · Redis · RabbitMQ",
                ],
                step=5.6,
            )
        ],
        labels=profile_labels(
            name="Saad Mehmood",
            email="saad.mehmood@example.com",
            phone="0300 1234123",
            location="Sialkot",
            education=[{"institution": "GCU Lahore", "degree": "BS CS"}],
            experience=[
                {"title": "Backend Developer", "organization": "Contour Software"},
                {"title": "Software Engineer", "organization": "Netsol"},
            ],
            projects=[{"name": "InvoiceBot"}, {"name": "QuizHub"}],
            skills=["Python", "Laravel", "Redis", "RabbitMQ"],
        ),
    ),
    Case(
        slug="no_links_minimal",
        note="Non-technical role with no links: verification must have nothing to fetch",
        pages=[
            column(
                [
                    ("Mehwish Anwar", {"bold": True, "size": 16}),
                    "HR Generalist",
                    "mehwish.anwar@example.com | 0333 2221110 | Lahore",
                    None,
                    ("EXPERIENCE", H),
                    "HR Generalist, Nestle Pakistan, 2019 - Present",
                    "Ran campus hiring for 120 trainees a year.",
                    None,
                    ("EDUCATION", H),
                    "MBA Human Resource Management, University of the Punjab, 2017 - 2019",
                    None,
                    ("SKILLS", H),
                    "Recruitment, Onboarding, HRIS, Employee Relations",
                ]
            )
        ],
        labels=profile_labels(
            name="Mehwish Anwar",
            email="mehwish.anwar@example.com",
            phone="0333 2221110",
            location="Lahore",
            headline="HR Generalist",
            education=[
                {
                    "institution": "University of the Punjab",
                    "degree": "MBA Human Resource Management",
                }
            ],
            experience=[{"title": "HR Generalist", "organization": "Nestle Pakistan"}],
            skills=["Recruitment", "Onboarding", "HRIS", "Employee Relations"],
        ),
    ),
]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    labels = {}
    for case in CASES:
        render(case, args.out)
        labels[case.slug] = {**case.labels, "note": case.note}
    (args.out / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    print(f"Wrote {len(CASES)} CVs to {args.out}")


if __name__ == "__main__":
    main()
