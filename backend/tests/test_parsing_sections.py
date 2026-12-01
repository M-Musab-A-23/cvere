"""The rule-based section parser: headings, multi-line entries and every section."""

from agents.parsing.extract import extract_document
from agents.parsing.sections import heading_of, parse_rules, split_sections

from .parsing_pdfs import write_pdf

CV = """Aisha Rahman
Senior Backend Engineer
aisha.rahman@example.com | +92 300 1234567
Location: Lahore, Pakistan
Portfolio: aisharahman.dev
Code: github.com/aisha/evidence-checker

SUMMARY
Backend engineer with five years building evidence pipelines.

EDUCATION
BSc Computer Science
NUST, 2019 - 2023
CGPA: 3.8/4.0
MSc Software Engineering
LUMS, 2023 - 2025

EXPERIENCE
Senior Software Engineer
Acme Corp
Jan 2023 - Present
- Built the verification service
- Led a team of four
Software Engineer
Beta Systems, 2021 - 2023
Built APIs

PROJECTS
Evidence Checker
Built an evidence verification pipeline.
Tech: Python, FastAPI, React
Portfolio Site
A personal site.
Tech: Next.js, Tailwind

SKILLS
Languages: Python, TypeScript, SQL
Frameworks: FastAPI, React, Next.js

PUBLICATIONS
Evidence Chains for Hiring
IEEE Conference on Software Engineering, 2024

CERTIFICATIONS
Deep Learning Specialization by Coursera, 2023
Credential ID CRD-9911

AWARDS
Dean's List, 2022
Best Final Year Project, 2023

LANGUAGES
English (Native), Urdu (Fluent)

INTERESTS
Open source, Chess
"""


def test_headings_are_recognised_with_inline_content():
    assert heading_of("EDUCATION") == ("education", None)
    assert heading_of("Education: BSc Computer Science, NUST") == (
        "education",
        "BSc Computer Science, NUST",
    )
    assert heading_of("Technical Skills") == ("skills", None)
    assert heading_of("Not a heading line") is None


def test_labelled_link_is_not_a_section_heading():
    assert heading_of("Portfolio: aisharahman.dev") is None
    assert heading_of("Portfolio: https://aisharahman.dev") is None
    assert heading_of("Portfolio") == ("projects", None)


def test_header_keeps_contact_fields_and_headline():
    header, sections = split_sections(CV)
    assert header[0] == "Aisha Rahman"
    assert "Portfolio: aisharahman.dev" in header
    assert "summary" in sections and "education" in sections


def test_education_blocks_keep_degree_and_institution():
    profile = parse_rules(CV)
    assert [entry.institution for entry in profile.education] == ["NUST", "LUMS"]
    assert [entry.degree for entry in profile.education] == [
        "BSc Computer Science",
        "MSc Software Engineering",
    ]
    assert [(entry.start, entry.end) for entry in profile.education] == [
        ("2019", "2023"),
        ("2023", "2025"),
    ]
    assert profile.education[0].grade == "3.8/4.0"


def test_experience_blocks_keep_organization_and_descriptions():
    profile = parse_rules(CV)
    assert [entry.title for entry in profile.experience] == [
        "Senior Software Engineer",
        "Software Engineer",
    ]
    assert [entry.organization for entry in profile.experience] == ["Acme Corp", "Beta Systems"]
    assert profile.experience[0].start == "Jan 2023"
    assert profile.experience[0].end == "Present"
    assert "verification service" in profile.experience[0].description
    assert "Led a team" in profile.experience[0].description


def test_projects_keep_technologies_and_descriptions():
    profile = parse_rules(CV)
    assert [project.name for project in profile.projects] == ["Evidence Checker", "Portfolio Site"]
    assert profile.projects[0].technologies == ["Python", "FastAPI", "React"]
    assert "evidence verification" in profile.projects[0].description


def test_skills_categories_are_flattened():
    profile = parse_rules(CV)
    assert profile.skills == ["Python", "TypeScript", "SQL", "FastAPI", "React", "Next.js"]


def test_publication_title_and_venue_are_split():
    profile = parse_rules(CV)
    assert len(profile.publications) == 1
    publication = profile.publications[0]
    assert publication.title == "Evidence Chains for Hiring"
    assert publication.venue == "IEEE Conference on Software Engineering"
    assert publication.year == "2024"


def test_certification_credential_id_on_the_next_line():
    profile = parse_rules(CV)
    assert len(profile.certifications) == 1
    certification = profile.certifications[0]
    assert certification.name == "Deep Learning Specialization"
    assert certification.issuer == "Coursera"
    assert certification.date == "2023"
    assert certification.credential_id == "CRD-9911"


def test_awards_languages_and_interests():
    profile = parse_rules(CV)
    assert profile.awards == ["Dean's List, 2022", "Best Final Year Project, 2023"]
    assert profile.languages == ["English (Native)", "Urdu (Fluent)"]
    assert profile.interests == ["Open source", "Chess"]


def test_location_and_headline_come_from_the_header():
    profile = parse_rules(CV)
    assert profile.location == "Lahore, Pakistan"
    assert profile.headline == "Senior Backend Engineer"


def test_no_headings_falls_back_to_the_whole_text_with_a_warning():
    text = (
        "Jane Doe\njane@example.com\n+92 300 1234567\nLahore, Pakistan\n"
        "BSc Computer Science, NUST, 2019 - 2023\n"
        "Software Engineer at Acme, 2021 - 2023\n"
        "Python, Django, PostgreSQL, AWS\n"
    )
    profile = parse_rules(text)
    assert profile.name == "Jane Doe"
    assert profile.location == "Lahore, Pakistan"
    assert [entry.title for entry in profile.experience] == ["Software Engineer"]
    assert profile.education
    assert profile.skills == ["Python", "Django", "PostgreSQL", "AWS"]
    assert profile.headline is None
    assert any("No section headings" in warning for warning in profile.warnings)


def test_unlabelled_city_and_country_is_read_from_the_header():
    profile = parse_rules("Jane Doe\njane@example.com\nLahore, Pakistan\n")
    assert profile.location == "Lahore, Pakistan"
    assert profile.headline is None


def test_a_credential_line_never_becomes_a_certificate():
    profile = parse_rules(
        "Jane Doe\n"
        "CERTIFICATIONS\n"
        "AWS Certified Solutions Architect\n"
        "Amazon Web Services, 2023\n"
        "Credential ID AWS-12345\n"
        "Credential: https://credly.com/badges/AWS-12345\n"
        "Certified Kubernetes Administrator\n"
        "Cloud Native Computing Foundation, 2022\n"
        "Credential ID CKA-9988\n"
    )
    assert [
        (cert.name, cert.issuer, cert.date, cert.credential_id) for cert in profile.certifications
    ] == [
        ("AWS Certified Solutions Architect", "Amazon Web Services", "2023", "AWS-12345"),
        (
            "Certified Kubernetes Administrator",
            "Cloud Native Computing Foundation",
            "2022",
            "CKA-9988",
        ),
    ]


def test_a_link_only_line_does_not_become_a_project():
    profile = parse_rules(
        "Jane Doe\n"
        "PROJECTS\n"
        "Evidence Checker\n"
        "An evidence verification pipeline.\n"
        "https://github.com/jane/evidence-checker\n"
    )
    assert [project.name for project in profile.projects] == ["Evidence Checker"]
    assert "https://github.com/jane/evidence-checker" not in (profile.projects[0].description or "")


def test_section_parser_records_the_page_of_an_entry(tmp_path):
    path = write_pdf(
        tmp_path / "cv.pdf",
        [
            [(10, 20, "Jane Doe"), (10, 30, "Summary"), (10, 40, "A short summary.")],
            [
                (10, 20, "Experience"),
                (10, 30, "Software Engineer"),
                (10, 40, "Acme Corp, 2021 - 2023"),
            ],
        ],
    )
    document = extract_document(path)
    profile = parse_rules(document.text, document)
    assert profile.experience[0].page == 2
    assert "Software Engineer" in profile.experience[0].source_text
