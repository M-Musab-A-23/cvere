"""Regression cases for the parsing defects found on a real two-section CV.

The CV below mirrors the shapes that broke: day-first date ranges, an institution line
above its degree, a role line with no title keyword, bulleted project descriptions,
skills written as labelled categories, a headline followed by a link line, and a model
answer that borrowed a location, a grade and a project's technologies.
"""

import json

from agents.parsing import structure
from agents.parsing.extract import extract_document
from agents.parsing.sections import parse_rules
from agents.parsing.text import extraction_problems

from .parsing_pdfs import write_pdf

CV = """Abdul Rehman
+92 300 3701066 | arehman@example.com | linkedin.com/in/abdulrehman |
github.com/arshahliani
MERN Stack Developer | AI/ML Engineer

Objective
Computer Science undergraduate at NUST focused on AI engineering and full-stack development.

Education
National University of Sciences and Technology (NUST) Sep 2023 - Present
Bachelor of Computer Science
Akhuwat College Kasur Oct 2021 - Jul 2023
FSc Pre-Medical (A+ Grade)

Experience
SAIL Lab 29 Jun 2026 - 21 Aug 2026
AI/ML Intern

- Contributed to assigned research and development activities in a technical lab environment.
Nokia 20 Jul 2026 - 31 Aug 2026
Network Planning Intern

- Studied network planning principles, including coverage and capacity planning.
Chadar Society Sep 2024 - May 2026
Community Service

- Organized community service initiatives, including donation drives and welfare campaigns.

Projects
FYP: CVere - Evidence-Verifying Multi-Agent Hiring Pipeline Ongoing

- Developing a multi-agent hiring pipeline that supports candidate screening and shortlisting.
CHAOS-SME - Network Fault Injection and Resilience Testing Tool Feb 2026 - May 2026

- Developed a Java-based Windows desktop application that operates as a transparent TCP proxy.
RentWise Islamabad - MERN-Stack Web Platform Apr 2025

- Developed a property insights platform integrating MySQL and MongoDB for rent trends.

Technical Skills

- AI & Machine Learning: Machine Learning, Deep Learning, NLP
- Programming: Python, Java, C/C++
- Frameworks & Development: React, Next.js, Node.js
- Developer Tools: Git, GitHub, VS Code

Certifications

- Supervised Machine Learning: Regression and Classification by DeepLearning.AI, Coursera
- Network Addressing and Basic Troubleshooting
"""


def reply(monkeypatch, value):
    monkeypatch.setattr(
        structure.llm,
        "generate_json",
        lambda *a, **k: value if isinstance(value, str) else json.dumps(value),
    )


def test_day_first_date_ranges_are_read_in_both_orders():
    profile = parse_rules(CV)
    assert [(entry.start, entry.end) for entry in profile.experience] == [
        ("29 Jun 2026", "21 Aug 2026"),
        ("20 Jul 2026", "31 Aug 2026"),
        ("Sep 2024", "May 2026"),
    ]


def test_an_institution_line_above_its_degree_stays_in_one_entry():
    profile = parse_rules(CV)
    assert [entry.institution for entry in profile.education] == [
        "National University of Sciences and Technology (NUST)",
        "Akhuwat College Kasur",
    ]
    assert [entry.degree for entry in profile.education] == [
        "Bachelor of Computer Science",
        "FSc Pre-Medical",
    ]
    assert profile.education[0].field == "Computer Science"
    assert profile.education[1].grade == "A+"


def test_a_role_without_a_title_keyword_is_kept():
    profile = parse_rules(CV)
    assert [(entry.title, entry.organization) for entry in profile.experience] == [
        ("AI/ML Intern", "SAIL Lab"),
        ("Network Planning Intern", "Nokia"),
        ("Community Service", "Chadar Society"),
    ]


def test_bulleted_descriptions_do_not_become_projects():
    profile = parse_rules(CV)
    assert [project.name for project in profile.projects] == [
        "CVere",
        "CHAOS-SME",
        "RentWise Islamabad",
    ]
    assert all(project.technologies == [] for project in profile.projects)
    assert "multi-agent hiring pipeline" in (profile.projects[0].description or "")


def test_skill_categories_are_flattened_whatever_the_label_length():
    profile = parse_rules(CV)
    assert profile.skills == [
        "Machine Learning",
        "Deep Learning",
        "NLP",
        "Python",
        "Java",
        "C/C++",
        "React",
        "Next.js",
        "Node.js",
        "Git",
        "GitHub",
        "VS Code",
    ]
    assert "AI & Machine Learning" not in profile.skills
    assert "Frameworks & Development" not in profile.skills


def test_the_headline_is_the_role_line_not_a_link_line():
    profile = parse_rules(CV)
    assert profile.headline == "MERN Stack Developer | AI/ML Engineer"
    assert profile.location is None


def test_extraction_problems_flag_glued_words_but_not_normal_text():
    assert extraction_problems(CV) == []
    glued = "Abdul Rehman ComputerScienceundergraduateatNUST focused on AI engineering " * 4
    problems = extraction_problems(glued)
    assert problems and "spaces are probably missing" in problems[0]


def test_structure_reconciles_location_grade_headline_and_projects(monkeypatch):
    reply(
        monkeypatch,
        {
            "location": "Islamabad",
            "headline": (
                "Computer Science undergraduate at NUST focused on AI engineering and "
                "full-stack development."
            ),
            "education": [
                {
                    "institution": "NUST",
                    "degree": "Bachelor of Computer Science",
                    "grade": "Ongoing",
                },
                {
                    "institution": "Akhuwat College Kasur",
                    "degree": "FSc Pre-Medical",
                    "grade": "Ongoing",
                },
            ],
            "experience": [
                {
                    "title": "AI/ML Intern",
                    "organization": "SAIL Lab",
                    "source_text": "AI/ML Intern",
                }
            ],
            "projects": [
                {
                    "name": "FYDP: CVere - Evidence-Verifying Multi-Agent Hiring Pipeline",
                    "description": "Multi-agent hiring pipeline",
                    "technologies": ["Python", "React", "Git"],
                }
            ],
            "skills": ["Python", "AI & Machine Learning", "Framework & Development"],
            "certifications": [
                {
                    "name": "Supervised Machine Learning: Regression and Classification",
                    "issuer": "DeepLearning.AI, Coursera",
                }
            ],
        },
    )
    result = structure.structure_profile_detailed(CV)
    profile = result.profile

    # A place named in a project is not the candidate's location.
    assert profile.location is None
    # The objective is not a headline; the deterministic role line wins.
    assert profile.headline == "MERN Stack Developer | AI/ML Engineer"

    # "Ongoing" is a status, not a grade. The rule parser knows the real one.
    assert [entry.grade for entry in profile.education] == [None, "A+"]
    assert len(profile.education) == 2

    # The model stopped after one experience and one project; the rest are restored.
    assert [entry.title for entry in profile.experience] == [
        "AI/ML Intern",
        "Network Planning Intern",
        "Community Service",
    ]
    assert [project.name for project in profile.projects] == [
        "CVere",
        "CHAOS-SME",
        "RentWise Islamabad",
    ]

    # Technologies from the global skills list do not belong to a project that never names them.
    assert profile.projects[0].technologies == []
    # The full CV block is kept as provenance, not just the model's title.
    assert "Contributed to assigned research" in (profile.experience[0].source_text or "")
    assert "Evidence-Verifying" in (profile.projects[0].source_text or "")

    # A skill category label is not a skill, and the model's list is merged with the rules.
    assert "AI & Machine Learning" not in profile.skills
    assert "Framework & Development" not in profile.skills
    assert profile.skills.count("Python") == 1
    assert "C/C++" in profile.skills

    assert len(profile.certifications) == 2


def test_each_certificate_gets_the_link_drawn_on_its_own_line(tmp_path, monkeypatch):
    path = write_pdf(
        tmp_path / "certs.pdf",
        [
            [
                (10, 20, "Jane Doe"),
                (10, 30, "Certifications"),
                (10, 40, "Cloud Fundamentals", "https://coursera.org/verify/AAA111"),
                (10, 50, "[Certificate]", "https://coursera.org/verify/AAA111"),
                (10, 60, "Network Basics", "https://coursera.org/verify/BBB222"),
                (10, 70, "[Certificate]", "https://coursera.org/verify/BBB222"),
            ]
        ],
    )
    document = extract_document(path)
    reply(monkeypatch, {"name": "Jane Doe"})
    profile = structure.structure_profile(
        document.text, [annotation.uri for annotation in document.annotations], document
    )
    links = {certification.name: certification.link for certification in profile.certifications}
    assert links == {
        "Cloud Fundamentals": "https://coursera.org/verify/AAA111",
        "Network Basics": "https://coursera.org/verify/BBB222",
    }


def test_a_missing_identifying_field_is_filled_from_the_rule_entry(monkeypatch):
    reply(
        monkeypatch,
        {
            "education": [
                {"institution": None, "degree": "FSc Pre-Medical", "grade": "A+Grade"},
            ],
            "experience": [
                {"title": None, "organization": "Nokia", "start": "20 Jul 2026"},
            ],
        },
    )
    profile = structure.structure_profile(CV)

    fsc = next(entry for entry in profile.education if entry.degree == "FSc Pre-Medical")
    assert fsc.institution == "Akhuwat College Kasur"
    assert fsc.grade == "A+"

    nokia = next(entry for entry in profile.experience if entry.organization == "Nokia")
    assert nokia.title == "Network Planning Intern"
    assert nokia.start == "20 Jul 2026"


def test_certificate_status_words_are_not_fields_and_links_do_not_repeat(tmp_path, monkeypatch):
    path = write_pdf(
        tmp_path / "certs.pdf",
        [
            [
                (10, 20, "Jane Doe"),
                (10, 30, "Certifications"),
                (10, 40, "Cloud Fundamentals", "https://coursera.org/verify/AAA111"),
                (10, 50, "[Certificate]", "https://coursera.org/verify/AAA111"),
                (10, 60, "Network Basics", "https://coursera.org/verify/BBB222"),
                (10, 70, "[Certificate]", "https://coursera.org/verify/BBB222"),
            ]
        ],
    )
    document = extract_document(path)
    reply(
        monkeypatch,
        {
            "certifications": [
                {
                    "name": "Cloud Fundamentals",
                    "issuer": "Ongoing",
                    "date": "Ongoing",
                    "credential_id": "Certificate",
                    "link": "https://coursera.org/verify/AAA111",
                },
                {
                    "name": "Network Basics",
                    "issuer": "Ongoing",
                    "date": "Ongoing",
                    "credential_id": "Certificate",
                    "link": "https://coursera.org/verify/aaa111",
                },
            ]
        },
    )
    profile = structure.structure_profile(
        document.text, [annotation.uri for annotation in document.annotations], document
    )

    for certification in profile.certifications:
        assert certification.issuer is None
        assert certification.date is None
        assert certification.credential_id is None
    # The model copied the first certificate link onto both; the annotation on each own line wins.
    assert {certification.name: certification.link for certification in profile.certifications} == {
        "Cloud Fundamentals": "https://coursera.org/verify/AAA111",
        "Network Basics": "https://coursera.org/verify/BBB222",
    }


def test_model_supplied_warnings_are_ignored(monkeypatch):
    reply(monkeypatch, {"name": "Abdul Rehman", "warnings": ["invented model warning"]})
    profile = structure.structure_profile(CV)
    assert not any("invented model warning" in warning for warning in profile.warnings)


def test_an_unknown_model_link_kind_does_not_throw_away_the_answer(monkeypatch):
    reply(
        monkeypatch,
        {
            "name": "Abdul Rehman",
            "links": [{"url": "https://invented.example/x", "kind": "short_link"}],
        },
    )
    result = structure.structure_profile_detailed(CV)

    assert result.used_fallback is False
    assert result.profile.name == "Abdul Rehman"
    assert all(link.url != "https://invented.example/x" for link in result.profile.links)


def test_urls_and_link_labels_are_not_skills(monkeypatch):
    reply(
        monkeypatch,
        {
            "skills": [
                "Python",
                "Node.js",
                "ASP.NET",
                "github.com/arshahliani",
                "coursera.org/verify/ABC123",
                "Links",
                "Click here for my resume",
            ]
        },
    )
    profile = structure.structure_profile(CV)

    assert "Python" in profile.skills
    assert "Node.js" in profile.skills
    assert "ASP.NET" in profile.skills
    for value in (
        "github.com/arshahliani",
        "coursera.org/verify/ABC123",
        "Links",
        "Click here for my resume",
    ):
        assert value not in profile.skills


def test_a_bare_certificate_link_is_not_a_certificate_name(monkeypatch):
    reply(
        monkeypatch,
        {
            "certifications": [
                {
                    "name": "coursera.org/verify/ABC123",
                    "link": "https://coursera.org/verify/ABC123",
                }
            ]
        },
    )
    profile = structure.structure_profile(CV)

    assert all(
        "coursera.org/verify" not in (certification.name or "")
        for certification in profile.certifications
    )
    # The deterministic certificates from the CV are still present.
    assert {certification.name for certification in profile.certifications} == {
        "Supervised Machine Learning: Regression and Classification",
        "Network Addressing and Basic Troubleshooting",
    }


def test_model_cannot_invent_an_absent_list_section(monkeypatch):
    reply(
        monkeypatch,
        {
            "name": "Abdul Rehman",
            "awards": ["Best Project"],
            "languages": ["English"],
            "interests": ["AI Engineering"],
        },
    )
    profile = structure.structure_profile(CV)

    assert profile.awards == []
    assert profile.languages == []
    assert profile.interests == []


def test_one_certificate_link_is_not_reused_for_another_certificate(monkeypatch):
    uris = ["https://www.coursera.org/account/accomplishments/verify/X1"]
    # The model gives both certificates the same issuer, which used to tie both to the link.
    reply(
        monkeypatch,
        {
            "certifications": [
                {"name": "DL", "issuer": "Coursera"},
                {"name": "ML", "issuer": "Coursera"},
            ]
        },
    )
    profile = structure.structure_profile("Jane Doe", uris)

    assert [certification.link for certification in profile.certifications] == [uris[0], None]


def test_a_copied_certificate_link_is_kept_by_one_certificate(monkeypatch):
    uris = ["https://www.coursera.org/account/accomplishments/verify/X1"]
    # The model copies the first certificate's link onto the second.
    reply(
        monkeypatch,
        {
            "certifications": [
                {"name": "DL", "link": uris[0]},
                {"name": "ML", "link": uris[0]},
            ]
        },
    )
    profile = structure.structure_profile("Jane Doe", uris)

    assert [certification.link for certification in profile.certifications] == [uris[0], None]


def test_a_link_annotation_goes_to_the_certificate_on_its_own_line(tmp_path, monkeypatch):
    path = write_pdf(
        tmp_path / "certs.pdf",
        [
            [
                (10, 20, "Jane Doe"),
                (10, 30, "Certifications"),
                (10, 40, "Cloud Fundamentals", "https://coursera.org/verify/AAA111"),
                (10, 50, "[Certificate]", "https://coursera.org/verify/AAA111"),
                (10, 60, "Network Basics"),
            ]
        ],
    )
    document = extract_document(path)
    reply(
        monkeypatch,
        {
            "name": "Jane Doe",
            "certifications": [
                {"name": "Cloud Fundamentals", "link": "https://coursera.org/verify/AAA111"},
                {"name": "Network Basics", "link": "https://coursera.org/verify/AAA111"},
            ],
        },
    )
    profile = structure.structure_profile(
        document.text, [annotation.uri for annotation in document.annotations], document
    )

    links = {certification.name: certification.link for certification in profile.certifications}
    assert links == {
        "Cloud Fundamentals": "https://coursera.org/verify/AAA111",
        "Network Basics": None,
    }
