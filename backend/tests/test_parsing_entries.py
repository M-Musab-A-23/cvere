"""Entry-level rules that real CVs need: dates, degrees, roles, certificates, publications,
normalised values, provenance and account identities. Each case is a layout that broke an
earlier version of the parser."""

import json

import pytest

from agents.parsing.links import find_links, identities
from agents.parsing.normalise import canonical_skill, normalise_date, normalise_skills
from agents.parsing.schema import Link
from agents.parsing.sections import (
    date_range,
    parse_certifications,
    parse_education,
    parse_experience,
    parse_projects,
    parse_publications,
    parse_rules,
    parse_skills,
    strip_dates,
)
from agents.parsing.structure import MODEL_SCHEMA, _profile_from_model, attach_spans


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("09/2021 - Present", ("09/2021", "Present")),
        ("Sept'14 - Jun'18", ("Sept'14", "Jun'18")),
        ("Mar 2021 – till date", ("Mar 2021", "till date")),
        ("2018-19", ("2018", "2019")),
        ("2022–Present", ("2022", "Present")),
    ],
)
def test_date_ranges_in_the_forms_cvs_use(text, expected):
    assert date_range(text) == expected


def test_stripping_dates_leaves_no_empty_brackets_or_separators():
    assert strip_dates("Venturedive (Feb 2022 – Present)") == "Venturedive"
    assert strip_dates("Mobile Intern | Folio3 | Summer 2018") == "Mobile Intern | Folio3"


@pytest.mark.parametrize(
    ("line", "degree", "institution"),
    [
        (
            "BS Software Engineering — Mehran UET (2016 – 2020)",
            "BS Software Engineering",
            "Mehran UET",
        ),
        ("BS CS from GCU Lahore (2016–2020)", "BS CS", "GCU Lahore"),
        (
            "FSc Pre-Engineering, Punjab Group of Colleges, 2018 - 2020",
            "FSc Pre-Engineering",
            "Punjab Group of Colleges",
        ),
        (
            "Matric (Science), Islamabad Model School, 2016 - 2018",
            "Matric (Science)",
            "Islamabad Model School",
        ),
        ("BCom, University of Balochistan, 2011 - 2015", "BCom", "University of Balochistan"),
        (
            "BS Computer Science | Bahauddin Zakariya University | Sept'14 - Jun'18",
            "BS Computer Science",
            "Bahauddin Zakariya University",
        ),
    ],
)
def test_degree_and_institution_are_split_whatever_the_separator(line, degree, institution):
    [entry] = parse_education([line])
    assert (entry.degree, entry.institution) == (degree, institution)


def test_an_education_table_row_is_split_by_the_listed_institution():
    entries = parse_education(
        [
            "Degree Institution Year CGPA",
            "MS Data Science ITU Lahore 2022 3.71",
            "BS Statistics University of Agriculture 2019 3.55",
        ]
    )
    assert [(e.degree, e.institution, e.end, e.grade) for e in entries] == [
        ("MS Data Science", "ITU Lahore", "2022", "3.71"),
        ("BS Statistics", "University of Agriculture", "2019", "3.55"),
    ]


def test_roles_without_a_title_word_and_compact_entries_are_kept():
    entries = parse_experience(
        [
            "HR Generalist, Nestle Pakistan, 2019 - Present",
            "Ran campus hiring for 120 trainees a year.",
            "Flutter Developer | Arbisoft | 09/2021 - Present",
            "Mobile Intern | Folio3 | Summer 2018",
        ]
    )
    assert [(e.title, e.organization, e.end) for e in entries] == [
        ("HR Generalist", "Nestle Pakistan", "Present"),
        ("Flutter Developer", "Arbisoft", "Present"),
        ("Mobile Intern", "Folio3", "Summer 2018"),
    ]


def test_unicode_bullets_start_entries_and_split_skills():
    entries = parse_experience(
        [
            "\u25b8 Full Stack Developer — Venturedive (Feb 2022 – Present)",
            "\u25e6 Built a booking platform.",
            "\u25b8 Junior Developer — Techlogix (Aug 2020 – Jan 2022)",
        ]
    )
    assert [(e.title, e.organization) for e in entries] == [
        ("Full Stack Developer", "Venturedive"),
        ("Junior Developer", "Techlogix"),
    ]
    assert parse_skills(["\u2713 TypeScript \u2713 Next.js \u2713 Docker"]) == [
        "TypeScript",
        "Next.js",
        "Docker",
    ]


def test_certificates_keep_their_level_and_read_issuer_lines():
    entries = parse_certifications(
        [
            "AWS Certified Developer - Associate (Credly)",
            "Amazon Web Services, issued Mar 2023",
            "Google Cloud Professional Cloud Architect",
            "Google Cloud, 2022, Credential ID 7F3E9A21",
            "Deep Learning Specialization",
            "DeepLearning.AI on Coursera, 2021",
        ]
    )
    assert [(e.name, e.issuer, e.date) for e in entries] == [
        ("AWS Certified Developer - Associate", "Amazon Web Services", "2023"),
        ("Google Cloud Professional Cloud Architect", "Google", "2022"),
        ("Deep Learning Specialization", "DeepLearning.AI", "2021"),
    ]
    assert entries[1].credential_id == "7F3E9A21"


def test_a_one_line_certificate_with_its_year_is_kept():
    [entry] = parse_certifications(
        ["Associate Android Developer, Google, 2020", "Credential ID: AAD-2020-77431"]
    )
    assert (entry.name, entry.issuer, entry.credential_id) == (
        "Associate Android Developer",
        "Google",
        "AAD-2020-77431",
    )


def test_numbered_publications_lose_the_number_and_the_authors():
    entries = parse_publications(
        [
            "[1] S. Iqbal, A. Khan. Explainable Screening of Job Applicants. IEEE Access, 2022.",
            "doi:10.1109/ACCESS.2022.3141592",
            "[2] S. Iqbal. Fairness Audits for Ranking Systems. Information Sciences, 2021.",
        ]
    )
    assert [(e.title, e.venue, e.year) for e in entries] == [
        ("Explainable Screening of Job Applicants", "IEEE Access", "2022"),
        ("Fairness Audits for Ranking Systems", "Information Sciences", "2021"),
    ]


def test_one_line_projects_each_become_an_entry():
    entries = parse_projects(
        ["InvoiceBot: Telegram bot that reads invoices", "QuizHub: Quiz platform in Laravel"]
    )
    assert [e.name for e in entries] == ["InvoiceBot", "QuizHub"]


def test_dates_skills_and_institutions_are_normalised_beside_the_written_values():
    assert normalise_date("Sept'14").iso == "2014-09"
    assert normalise_date("09/2021").iso == "2021-09"
    assert normalise_date("Summer 2018").iso == "2018"
    assert normalise_date("till date").current
    assert normalise_skills(["JS", "JavaScript", "reactjs", "k8s", "Fancy Tool"]) == [
        "JavaScript",
        "React",
        "Kubernetes",
        "Fancy Tool",
    ]
    assert canonical_skill("cv") is None and canonical_skill("CV") == "Computer Vision"

    profile = parse_rules(
        "Ali Raza\nali@example.com\nEDUCATION\nBS Computer Science, NUST SEECS, Sept'14 - Jun'18\n"
        "EXPERIENCE\nData Analyst, Jazz, 2019 - Present\n"
        "VOLUNTEERING\nTutor, The Citizens Foundation, 2018\n"
    )
    from agents.parsing.normalise import normalise_profile

    normalise_profile(profile)
    education = profile.education[0]
    assert education.institution == "NUST SEECS"
    assert education.institution_canonical == "National University of Sciences and Technology"
    assert (education.start_iso, education.end_iso) == ("2014-09", "2018-06")
    job = profile.experience[0]
    assert (job.start_iso, job.end_iso, job.is_current) == ("2019", None, True)
    assert profile.extra_sections == {"Volunteering": ["Tutor, The Citizens Foundation, 2018"]}
    assert all(entry.origin == "rules" for entry in [education, job])


def test_every_entry_points_at_its_own_text():
    text = (
        "EXPERIENCE\nEngineer, Acme, 2020 - 2021\nBuilt things.\nEngineer, Beta, 2021 - Present\n"
    )
    profile = parse_rules(text)
    attach_spans(profile, text)
    first, second = (entry.span for entry in profile.experience)
    assert text[first[0] : first[1]] == "Engineer, Acme, 2020 - 2021\nBuilt things."
    assert text[second[0] :].startswith("Engineer, Beta")


def test_the_model_can_neither_see_nor_fill_program_fields():
    schema = json.dumps(MODEL_SCHEMA)
    for name in (
        "start_iso",
        "institution_canonical",
        "skills_normalised",
        "identities",
        "span",
        "origin",
        "links",
        "warnings",
    ):
        assert f'"{name}"' not in schema
    profile = _profile_from_model(
        json.dumps(
            {
                "education": [{"degree": "BS", "start_iso": "1990", "origin": "rules"}],
                "identities": {"github": "someone-else"},
                "skills": None,
                "interests": "chess, hiking",
                "publications": [{"title": "A paper title", "year": 2021}, None],
            }
        )
    )
    assert profile.education[0].start_iso is None and profile.education[0].origin is None
    assert profile.identities == {}
    assert profile.skills == [] and profile.interests == ["chess", "hiking"]
    assert profile.publications[0].year == "2021"


def test_platform_links_and_identities():
    links = find_links(
        "DeepLearning.AI on Coursera, 2021\nhuggingface.co/alihassan\n"
        "kaggle.com/alihassan\nGitHub.com"
    )
    assert [(link.url, link.kind) for link in links] == [
        ("https://huggingface.co/alihassan", "code_repository"),
        ("https://kaggle.com/alihassan", "code_repository"),
    ]
    assert identities(
        [
            Link(url="https://github.com/hamza/smartattend"),
            Link(url="https://github.com/hamza"),
            Link(url="https://www.linkedin.com/in/hamza-t"),
            Link(url="https://github.com/orgs/acme"),
        ]
    ) == {"github": "hamza", "linkedin": "hamza-t"}
    # Two different accounts: the platform is left out rather than guessed.
    assert (
        identities([Link(url="https://github.com/one"), Link(url="https://github.com/two")]) == {}
    )
    # The application form wins over the CV.
    assert identities(
        [
            Link(url="https://github.com/cv-name"),
            Link(url="https://github.com/form-name", source="form"),
        ]
    ) == {"github": "form-name"}


def test_a_description_that_mentions_a_date_stays_in_its_job():
    entries = parse_experience(
        [
            "Software Engineer, Acme, 2019 - Present",
            "\u2022 Worked with the lead engineer on billing, 2020",
            "\u2022 Deployed Mar 2021 - Jun 2021 release to production",
            "Mobile Intern | Folio3 | Summer 2018",
        ]
    )
    assert [(e.title, e.organization) for e in entries] == [
        ("Software Engineer", "Acme"),
        ("Mobile Intern", "Folio3"),
    ]
    assert "Deployed Mar 2021 - Jun 2021" in entries[0].description
    assert entries[1].description is None


@pytest.mark.parametrize(
    ("line", "skills"),
    [
        (
            "System: Linux, Windows Languages: Python, SQL Tools: Git, Docker",
            ["Linux", "Windows", "Python", "SQL", "Git", "Docker"],
        ),
        ("Operating Systems: Linux, macOS", ["Linux", "macOS"]),
        (
            "Python, Tools and Techniques, Cloud Computing",
            ["Python", "Tools and Techniques", "Cloud Computing"],
        ),
    ],
)
def test_several_skill_categories_on_one_line(line, skills):
    from agents.parsing.sections import parse_skills

    assert parse_skills([line]) == skills


def test_a_job_with_an_employer_and_dates_but_no_title_is_kept():
    from agents.parsing.sections import parse_experience_and_breaks

    lines = [
        "IOT Citadel June 2025 – Aug 2025",
        "\u2022 Implemented embedded applications on STM32 using bare-metal C.",
        "\u2022 Developed and tested firmware using STM32CubeIDE.",
    ]
    [job], breaks = parse_experience_and_breaks(lines)
    assert (job.title, job.organization, job.start, job.end) == (
        None,
        "IOT Citadel",
        "June 2025",
        "Aug 2025",
    )
    assert job.description.startswith("Implemented embedded applications")
    assert breaks == []
    # An undated line with no title is still not a job.
    assert parse_experience_and_breaks(["Charity drives in our neighbourhood"])[0] == []


def test_a_bulleted_label_line_under_a_degree_is_not_a_section():
    from agents.parsing.sections import classify_heading

    assert classify_heading("\u2022 Coursework: Object Oriented Programming, Circuits") is None
    assert classify_heading("\u2022 SKILLS") == ("skills", None, True)
    assert classify_heading("Coursework: Object Oriented Programming")[0] == "extra"


def test_detail_lines_under_a_degree_stay_out_of_its_name():
    from agents.parsing.sections import parse_education

    [entry] = parse_education(
        [
            "National University of Sciences & Technology , BS in Electrical Engineering "
            "Sept 2023 – May 2027",
            "\u2022 CGPA: 3.35/4.0",
            "\u2022 Coursework: Object Oriented Programming, Digital Logic",
        ]
    )
    assert entry.degree == "BS in Electrical Engineering"
    assert entry.institution == "National University of Sciences & Technology"
    assert entry.grade == "3.35/4.0"


def test_a_bare_category_label_is_not_a_skill():
    from agents.parsing.sections import clean_skill_values

    values = ["System", "OS", "Operating Systems", "Linux", "DevOps", "Systems Design"]
    assert clean_skill_values(values) == ["Linux", "DevOps", "Systems Design"]
