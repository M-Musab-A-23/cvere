"""The harder labelled set (`make_labelled_set --set hard`): 16 invented CVs for the same job and
rubric as the first set, written so that overlap with the posting's words does NOT follow quality.

The first set was labelled from keyword facts (the generator re-derived every technical level from
keyword hits, months and project counts), so a stronger CV repeated more of the posting's words by
construction. Here the labels come from reading each CV against the rubric's anchors, and the
reason for every label is written down in `why` (one short justification per dimension). The
generator does not check them against keyword hits. What it does check is that the set is not
keyword-friendly: a test requires the Spearman correlation between keyword overlap with the
posting and the intended rank to stay below 0.3.

Groups (rubric anchors in fixtures/rubric_backend.json; months are whole months in a job):

- keyword_stuffed (3): long skills lists with every posting term, little or no supporting work.
- synonym_strong (3): strong, described with concrete wording instead of the posting's terms
  ("HTTP services in Python with an async framework", "relational schema design and migrations
  with psql scripts"), so the posting's words mostly do not occur.
- modest_short (2): strong, modest wording and a short text.
- contradicted (2): medium. One job ends before it starts, so its claims count at most as level 2;
  and one project is claimed as the candidate's own but is another person's public repository, so
  it is not counted as a substantial project.
- career_changer (2): real, substantial projects in use by real users, but little job time.
- paraphrase_weak (2): weak; the summary copies the posting's sentences, the experience is
  elsewhere.
- well_rounded (2): medium, a little of everything.
"""

from __future__ import annotations

from .make_labelled_set import CV, DIMS, Job, Project


def levels(*values: int | None) -> dict[str, int | None]:
    return dict(zip(DIMS, values, strict=True))


def why(**reasons: str) -> dict[str, str]:
    assert set(reasons) == set(DIMS), set(DIMS) ^ set(reasons)
    return {dim: reasons[dim] for dim in DIMS}


HARD_CVS: list[CV] = [
    # ---------------------------------------------------------------- keyword-stuffed, weak
    CV(
        slug="brandon_whitfield",
        name="Brandon Whitfield",
        group="keyword_stuffed",
        summary="Results-driven backend engineer and full-stack ninja with deep expertise in "
        "Python, FastAPI, REST APIs, PostgreSQL, Git, Docker, AWS, Google Cloud and Azure. "
        "Excellent teamwork and communication of technical work in writing and in person.",
        jobs=[
            Job(
                "IT Support Intern",
                "Metro Council Offices",
                "Jun 2025",
                "Aug 2025",
                ["Helped colleagues with printers, passwords and laptop set-up."],
            )
        ],
        projects=[],
        education=["Diploma in Business Administration, Eastgate College, 2022 - 2024"],
        skills=[
            "Python",
            "FastAPI",
            "REST APIs",
            "RESTful API design",
            "PostgreSQL",
            "SQL",
            "Git",
            "GitHub",
            "code review",
            "Docker",
            "Docker Compose",
            "containerisation",
            "AWS",
            "Google Cloud",
            "Azure",
            "cloud deployment",
            "teamwork",
            "communication",
            "written communication",
            "spoken communication",
            "backend",
            "microservices",
            "CI/CD",
            "Kubernetes",
        ],
        labels=levels(1, 1, 1, 1, 1, 1, 1, 1),
        why=why(
            python_proficiency="Python only in the skills list and summary; the one job is IT "
            "support.",
            api_experience="REST APIs only listed; nothing built or described.",
            postgresql_experience="PostgreSQL only listed; no schema, query or project.",
            git_experience="Git only listed; no repository, branch or pull request described.",
            docker_experience="Docker only listed; no image or container described.",
            cloud_experience="AWS, Google Cloud and Azure only listed; nothing deployed.",
            teamwork="Claimed in the summary and skills; no team setting described.",
            communication="Claimed in the summary and skills; no document or talk described.",
        ),
    ),
    CV(
        slug="chloe_vandenberg",
        name="Chloe Vandenberg",
        group="keyword_stuffed",
        summary="Passionate software engineer proficient in Python (FastAPI, Docker), building and "
        "maintaining REST APIs, modelling data in PostgreSQL and deploying services to AWS, "
        "Google Cloud or Azure. Strong Git, code review, teamwork and communication skills.",
        jobs=[
            Job(
                "Sales Assistant",
                "Hollis Home Store",
                "Sep 2023",
                "Jul 2026",
                ["Served customers, handled returns and kept the stockroom tidy."],
            )
        ],
        projects=[],
        education=[
            "BA Business Studies, Northfield University, 2019 - 2022",
            "Online certificate: Git and GitHub essentials (completed 2026, practice repository "
            "of three commits)",
        ],
        skills=[
            "Python",
            "FastAPI",
            "Django",
            "Flask",
            "REST API",
            "PostgreSQL",
            "MySQL",
            "Git",
            "GitHub",
            "GitLab",
            "Docker",
            "Kubernetes",
            "AWS",
            "Azure",
            "Google Cloud Platform",
            "Linux",
            "teamwork",
            "communication",
            "agile",
            "problem solving",
        ],
        labels=levels(1, 1, 1, 2, 1, 1, 1, 1),
        why=why(
            python_proficiency="Python only in the summary and skills list.",
            api_experience="REST API only listed; nothing built.",
            postgresql_experience="PostgreSQL only in the skills list and summary: level 1.",
            git_experience="A Git online certificate with a three-commit practice repository: "
            "used beyond listing, in a small amount (level 2).",
            docker_experience="Docker only in the skills list and summary: level 1.",
            cloud_experience="Cloud platforms only listed.",
            teamwork="Claimed only; the job is a retail role with no shared code.",
            communication="Claimed only; no documentation or presentation described.",
        ),
    ),
    CV(
        slug="victor_lindqvist",
        name="Victor Lindqvist",
        group="keyword_stuffed",
        summary="Backend engineer: Python, FastAPI, REST APIs, PostgreSQL, Git, Docker, AWS, GCP, "
        "Azure, code review, teamwork, technical communication.",
        jobs=[],
        projects=[
            Project(
                "Hello Notes",
                ["Python", "FastAPI", "PostgreSQL", "Docker", "Git"],
                "Followed an online tutorial to build a notes app; one afternoon, no tests, "
                "never deployed.",
                False,
            )
        ],
        education=["Self-taught; currently between jobs"],
        skills=[
            "Python",
            "FastAPI",
            "Pydantic",
            "SQLAlchemy",
            "REST APIs",
            "PostgreSQL",
            "Git",
            "code review",
            "Docker",
            "Docker Compose",
            "AWS",
            "Google Cloud",
            "Azure",
            "teamwork",
            "written communication",
            "spoken communication",
            "CI/CD",
            "Terraform",
        ],
        labels=levels(2, 2, 2, 2, 2, 1, 1, 1),
        why=why(
            python_proficiency="One small tutorial project in Python: used beyond listing (2).",
            api_experience="The tutorial app has endpoints; one afternoon, no tests (2).",
            postgresql_experience="The tutorial app uses PostgreSQL; trivial use (2).",
            git_experience="The tutorial project is kept in Git; trivial use (2).",
            docker_experience="The tutorial project ships a Dockerfile; trivial use (2).",
            cloud_experience="Cloud platforms only listed; the project was never deployed.",
            teamwork="Claimed only; all work is solo.",
            communication="Claimed only; no document or talk.",
        ),
    ),
    # ------------------------------------------- strong, synonyms and concrete descriptions
    CV(
        slug="ananya_deshpande",
        name="Ananya Deshpande",
        group="synonym_strong",
        summary="Platform engineer who designs and runs HTTP services, data models and delivery "
        "pipelines for a freight-logistics company.",
        jobs=[
            Job(
                "Platform Engineer",
                "Meridian Logistics",
                "Mar 2022",
                "Aug 2026",
                [
                    "Built HTTP services in Python with an async framework: resource endpoints, "
                    "JSON bodies, versioned routes, pagination and consistent error codes; "
                    "30 internal and partner clients call them.",
                    "Relational schema design and migrations, written as psql scripts and "
                    "reviewed like code; tuned slow queries with EXPLAIN ANALYZE, taking the "
                    "slowest report from 40 s to 3 s; pg_dump backups and restore drills.",
                    "Since November 2024 every service ships as a container image with a "
                    "Compose file for local runs and a build-and-test stage in the pipeline.",
                    "Since January 2025 I run the services on Amazon's managed container hosting "
                    "(Fargate) with object storage and a managed relational database.",
                    "Feature branches, rebasing and pull-request review in a team of eight; "
                    "I onboarded and coached two new hires.",
                    "Wrote the architecture notes and service runbooks, and presented each "
                    "design change to the product leads every quarter.",
                ],
            ),
        ],
        projects=[
            Project(
                "Parcel Event Service",
                ["Python", "psql"],
                "Event-ingestion HTTP service with 160 tests, in production for three years "
                "handling about two million events a day.",
                True,
            ),
            Project(
                "Rate Card Service",
                ["Python", "psql"],
                "HTTP service for carrier price tables, 95 tests, used by the quoting team "
                "every day since 2023.",
                True,
            ),
        ],
        education=["BTech Information Technology, Deccan Institute, 2015 - 2019"],
        skills=["Python", "asyncio", "psql", "EXPLAIN ANALYZE", "Fargate", "Compose", "pytest"],
        labels=levels(5, 5, 5, 5, 4, 4, 5, 5),
        why=why(
            python_proficiency="53 months building services in Python and two substantial "
            "services with tests in production: level 5.",
            api_experience="'HTTP services with resource endpoints, JSON, versioned routes' is "
            "REST API work; 53 months and two substantial services: level 5.",
            postgresql_experience="Schema design, migrations as psql scripts, EXPLAIN ANALYZE, "
            "pg_dump: PostgreSQL by its tools; 53 months and two substantial projects: level 5.",
            git_experience="Feature branches, rebasing and pull-request review for 53 months, "
            "projects with tests: level 5 (the CV never writes the word Git).",
            docker_experience="Container images with Compose files for 21 months (since "
            "Nov 2024): at least 18 months, level 4.",
            cloud_experience="Managed container hosting, object storage and a managed database "
            "on Amazon's cloud for 19 months (since Jan 2025): level 4.",
            teamwork="53 months in a team of eight with review, and coached two new hires: 5.",
            communication="53 months of architecture notes and runbooks, quarterly "
            "presentations to stakeholders: level 5.",
        ),
    ),
    CV(
        slug="tomasz_kowalczyk",
        name="Tomasz Kowalczyk",
        group="synonym_strong",
        summary="Engineer who builds the server side of mobile apps: services, data, releases.",
        jobs=[
            Job(
                "Server-side Engineer",
                "Appwerk Studio",
                "Jan 2023",
                "Aug 2026",
                [
                    "Wrote the HTTP interface that three mobile apps talk to, in Python on an "
                    "async framework: JSON resources, auth tokens, pagination, rate limits.",
                    "Own the relational model of the main product: table design, hand-written "
                    "psql migrations, indexes and a nightly pg_dump with a monthly restore test.",
                    "Version control with short-lived branches and pull requests; I review "
                    "two or three changes from teammates most days.",
                    "From March 2026 the services are built as container images and started "
                    "with Compose files in staging.",
                    "From February 2026 production runs on Amazon's managed container hosting "
                    "and managed database.",
                    "Team of six; kept the release checklist and the on-call notes the team uses.",
                ],
            ),
        ],
        projects=[
            Project(
                "Fuel Price Backend",
                ["Python", "psql"],
                "Backend for a fuel-price app, 120 tests, about 20 000 daily users.",
                True,
            ),
        ],
        education=["MSc Computer Science, Vistula Technical University, 2016 - 2021"],
        skills=["Python", "asyncio", "psql", "pytest"],
        labels=levels(4, 4, 4, 4, 3, 3, 4, 3),
        why=why(
            python_proficiency="44 months in a job but only one substantial project: level 4 "
            "(level 5 needs two).",
            api_experience="HTTP interface with JSON resources, auth, pagination: REST API work "
            "for 44 months: level 4.",
            postgresql_experience="Table design, psql migrations, indexes, backups for 44 "
            "months, one substantial project: level 4.",
            git_experience="Branches, pull requests and daily reviews for 44 months: level 4.",
            docker_experience="Container images and Compose since March 2026 (6 months): 3.",
            cloud_experience="Amazon managed hosting since February 2026 (7 months): level 3.",
            teamwork="44 months in a team of six with daily review, no mentoring: level 4.",
            communication="Release checklist and on-call notes used by the team: level 3.",
        ),
    ),
    CV(
        slug="leila_haddad",
        name="Leila Haddad",
        group="synonym_strong",
        summary="Back-end developer for e-commerce platforms, two years in a small product team.",
        jobs=[
            Job(
                "Back-end Developer",
                "Souk Digital",
                "Sep 2024",
                "Aug 2026",
                [
                    "Developed the HTTP services behind the shop: Python on an async framework, "
                    "JSON endpoints for orders, stock and customers, tested with pytest.",
                    "Designed relational tables for orders and returns; used psql scripts for "
                    "migrations and checked query plans with EXPLAIN. Doing this since "
                    "January 2025.",
                    "Daily pull requests and code review in a team of five; resolved merge "
                    "conflicts and kept a clean history by rebasing.",
                    "Containerised the order service with a Dockerfile and a compose file "
                    "(from December 2025).",
                    "Wrote the integration guide used by the partner shops' developers, kept it "
                    "current with a design note for every change, and each quarter I present "
                    "the planned changes to the partner shops' managers.",
                ],
            ),
        ],
        projects=[
            Project(
                "Market Day Planner",
                ["Python"],
                "Stall-booking service for a weekend market, 55 tests, used by 40 stallholders "
                "every week for the past year. Hosted on a small cloud server.",
                True,
            ),
        ],
        education=["BSc Software Engineering, Cairo Technical Academy, 2020 - 2024"],
        skills=["Python", "pytest", "psql", "Dockerfile"],
        labels=levels(4, 4, 4, 4, 3, 3, 4, 4),
        why=why(
            python_proficiency="24 months in a job plus one substantial project: level 4.",
            api_experience="JSON endpoints for orders, stock, customers for 24 months: level 4.",
            postgresql_experience="Relational tables, psql migrations and query plans for 20 "
            "months (since Jan 2025): level 4.",
            git_experience="Daily pull requests, review and rebasing for 24 months: level 4.",
            docker_experience="Dockerfile and compose file since December 2025: 9 months, no "
            "project uses it: level 3.",
            cloud_experience="The market planner is a substantial project (tests, in real use) "
            "hosted on a cloud server: level 3.",
            teamwork="24 months in a team of five with daily review: level 4.",
            communication="Integration guide with a design note per change and quarterly "
            "presentations to stakeholders for 24 months: level 4.",
        ),
    ),
    # --------------------------------------------------- strong, modest wording, short text
    CV(
        slug="joao_pereira",
        name="Joao Pereira",
        group="modest_short",
        summary="Backend developer, five years.",
        jobs=[
            Job(
                "Developer",
                "Ribeira Seguros",
                "Aug 2021",
                "Aug 2026",
                [
                    "Python services and API endpoints, Postgres tables, Git, Docker.",
                    "Some AWS deployments in the last year.",
                    "Code review every week; showed two newcomers how things work.",
                    "Keep the README of each service up to date.",
                ],
            )
        ],
        projects=[],
        education=["BSc Informatics, Minho University, 2017 - 2021"],
        skills=["Python", "SQL"],
        labels=levels(4, 4, 4, 4, 4, 3, 5, 2),
        why=why(
            python_proficiency="Python services for 61 months, but no separate project: level 4.",
            api_experience="API endpoints for 61 months, no project: level 4.",
            postgresql_experience="Postgres tables as part of the same work for 61 months: 4.",
            git_experience="Git with weekly code review for 61 months, no project: level 4.",
            docker_experience="Docker in the same job for 61 months, no project: level 4.",
            cloud_experience="'Some AWS deployments in the last year': about 12 months: level 3.",
            teamwork="61 months with code review and helped two newcomers (mentoring): level 5.",
            communication="Keeps the READMEs up to date; no design documents or talks: level 2.",
        ),
    ),
    CV(
        slug="esther_mwangi",
        name="Esther Mwangi",
        group="modest_short",
        summary="Developer. I mostly work on the server side.",
        jobs=[
            Job(
                "Developer",
                "Kilima Payments",
                "Jan 2022",
                "Aug 2026",
                [
                    "Worked on the Python web services and their database (Postgres).",
                    "Used Git and pull requests; reviewed other people's changes.",
                    "Helped put the services in containers and onto AWS this year.",
                ],
            )
        ],
        projects=[
            Project(
                "Chama Ledger",
                ["Python", "Postgres"],
                "A small web service for our savings group, 40 tests, used monthly by 25 "
                "members for two years; I wrote its README for the members.",
                True,
            )
        ],
        education=["BSc Computer Science, Nairobi Technical University, 2017 - 2021"],
        skills=["Python", "Postgres", "Git"],
        labels=levels(4, 4, 4, 4, 3, 3, 4, 2),
        why=why(
            python_proficiency="56 months of Python web services and one substantial project: 4.",
            api_experience="Web services for 56 months (the endpoints are the services): level 4.",
            postgresql_experience="Postgres database for 56 months, project uses it: level 4.",
            git_experience="Git and pull requests with review for 56 months: level 4.",
            docker_experience="'Helped put the services in containers this year': about "
            "8 months: level 3.",
            cloud_experience="'Onto AWS this year': about 8 months: level 3.",
            teamwork="56 months with review of others' changes, no mentoring: level 4.",
            communication="Wrote a README for the ledger's members: documentation, level 2.",
        ),
    ),
    # --------------------------- medium, one contradicted date and one ownership mismatch claim
    CV(
        slug="marcus_bell",
        name="Marcus Bell",
        group="contradicted",
        summary="Backend developer with three years of experience and a love of open source.",
        jobs=[
            Job(
                "Backend Developer",
                "Tallow Software",
                "Feb 2024",
                "Aug 2026",
                [
                    "Built REST APIs in Python with Flask for the customer portal.",
                    "Designed PostgreSQL tables and wrote the migrations.",
                    "Git pull requests with code review in a team of six.",
                    "Wrote the onboarding guide that new developers follow.",
                ],
            ),
            Job(
                "Platform Developer",
                "Quillfeather Apps",
                "Mar 2023",
                "Mar 2020",
                [
                    "Packaged services with Docker and deployed them to AWS.",
                    "Led the move of the build system to containers.",
                ],
            ),
        ],
        projects=[
            Project(
                "Hello-World (github.com/octocat/Hello-World)",
                ["Git"],
                "Creator and maintainer of this public repository, my own open-source project.",
                False,
            )
        ],
        education=["BSc Computer Science, Ashdown University, 2016 - 2020"],
        skills=["Python", "Flask", "PostgreSQL", "Docker", "AWS", "Git"],
        labels=levels(4, 4, 4, 4, 2, 2, 4, 3),
        why=why(
            python_proficiency="31 months at Tallow Software: level 4. The Quillfeather job "
            "ends before it starts and adds nothing.",
            api_experience="31 months of Flask REST APIs at Tallow: level 4.",
            postgresql_experience="31 months of tables and migrations at Tallow: level 4.",
            git_experience="31 months of pull requests with review at Tallow; the claimed "
            "'own' repository belongs to someone else and does not count: level 4.",
            docker_experience="Docker appears only in the job whose dates are contradicted: "
            "capped at level 2.",
            cloud_experience="AWS appears only in the contradicted job: capped at level 2.",
            teamwork="31 months in a team of six with review, no mentoring: level 4.",
            communication="The onboarding guide used by new developers: level 3.",
        ),
        note="One job ends before it starts; one 'own' project is another person's repository.",
    ),
    CV(
        slug="sofia_marinova",
        name="Sofia Marinova",
        group="contradicted",
        summary="Software engineer building APIs for a fintech start-up.",
        jobs=[
            Job(
                "Software Engineer",
                "Crescent Fintech",
                "Jun 2025",
                "Aug 2026",
                [
                    "Built REST endpoints in Python with FastAPI and covered them with tests.",
                    "Git pull requests in a team of five, with code review.",
                    "Wrote the README and the API guide the front-end team uses.",
                ],
            ),
            Job(
                "Software Engineer",
                "Lumen Retail",
                "Oct 2023",
                "Sep 2022",
                [
                    "Designed PostgreSQL tables and ran them in Docker containers.",
                ],
            ),
        ],
        projects=[
            Project(
                "Spoon-Knife (github.com/octocat/Spoon-Knife)",
                ["Git"],
                "My open-source project: I wrote and maintain this repository.",
                False,
            )
        ],
        education=["BSc Applied Mathematics, Rila University, 2018 - 2022"],
        skills=["Python", "FastAPI", "PostgreSQL", "Docker", "AWS"],
        labels=levels(3, 3, 2, 3, 2, 1, 3, 3),
        why=why(
            python_proficiency="15 months at Crescent Fintech: at least 6, under 18: level 3.",
            api_experience="15 months of FastAPI endpoints with tests: level 3.",
            postgresql_experience="PostgreSQL appears only in the job with the contradicted "
            "dates: capped at level 2.",
            git_experience="15 months of pull requests with review; the 'own' repository is "
            "someone else's and does not count: level 3.",
            docker_experience="Docker appears only in the contradicted job: capped at level 2.",
            cloud_experience="AWS only in the skills list: level 1.",
            teamwork="15 months in a team of five with review: level 3.",
            communication="API guide used by the front-end team: level 3.",
        ),
        note="One job ends before it starts; one 'own' project is another person's repository.",
    ),
    # ------------------------------------------------- career changers with real projects
    CV(
        slug="dariusz_wolny",
        name="Dariusz Wolny",
        group="career_changer",
        summary="Mechanical engineer for eight years who builds the software his own plant needs.",
        jobs=[
            Job(
                "Maintenance Engineer",
                "Wolny Precision Parts",
                "Feb 2018",
                "Aug 2026",
                ["Plan machine maintenance and keep the calibration records."],
            ),
            Job(
                "Freelance Developer",
                "Self-employed",
                "Nov 2025",
                "Aug 2026",
                [
                    "Wrote Python services for two small factories; code kept in Git; "
                    "documented them for the people who run the machines.",
                ],
            ),
        ],
        projects=[
            Project(
                "Calibration Log",
                ["Python", "FastAPI", "PostgreSQL", "Docker", "Git"],
                "REST service for gauge calibration records, 85 tests, packaged with Docker "
                "Compose and run on a cloud server; used daily by 30 technicians since 2025.",
                True,
            ),
            Project(
                "Tooling Inventory",
                ["Python", "FastAPI", "PostgreSQL", "Git"],
                "REST service for the tool store, 60 tests, in use in two plants for a year.",
                True,
            ),
        ],
        education=["MEng Mechanical Engineering, Silesian Technical University, 2011 - 2016"],
        skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Git"],
        labels=levels(4, 4, 4, 4, 3, 3, 2, 3),
        why=why(
            python_proficiency="Two substantial Python projects in daily use: level 4.",
            api_experience="Two REST services with tests in use for a year or more: level 4.",
            postgresql_experience="Both projects use PostgreSQL: level 4.",
            git_experience="Both projects and the freelance work are in Git: level 4.",
            docker_experience="One substantial project packaged with Compose: level 3.",
            cloud_experience="One substantial project run on a cloud server: level 3.",
            teamwork="Worked with technicians as users; no shared-code team yet: level 2.",
            communication="Documented the services for the machine operators: level 3.",
        ),
    ),
    CV(
        slug="imani_okoye",
        name="Imani Okoye",
        group="career_changer",
        summary="Former nurse who retrained as a backend developer and built the tool her ward "
        "now uses.",
        jobs=[
            Job(
                "Staff Nurse",
                "St Aldric Hospital",
                "Jul 2016",
                "Jan 2026",
                ["Cared for patients on a surgical ward."],
            ),
            Job(
                "Contract Developer",
                "Self-employed",
                "May 2026",
                "Aug 2026",
                ["Fixed bugs in a Python booking service for a physiotherapy practice."],
            ),
        ],
        projects=[
            Project(
                "Ward Handover",
                ["Python", "FastAPI", "PostgreSQL", "Git"],
                "REST API and web page that replace the paper handover sheet, 70 tests, used "
                "on three wards every shift since March; I demonstrated it to the nursing "
                "managers.",
                True,
            ),
            Project(
                "Course Container",
                ["Docker", "AWS"],
                "Bootcamp exercise: packaged a sample app in Docker and ran it on AWS.",
                False,
            ),
        ],
        education=[
            "Backend Development Bootcamp, North Ridge Academy, Jan 2026 - Apr 2026",
            "BSc Nursing, Harbour University, 2012 - 2016",
        ],
        skills=["Python", "FastAPI", "PostgreSQL", "Git", "Docker"],
        labels=levels(3, 3, 3, 3, 2, 2, 2, 3),
        why=why(
            python_proficiency="One substantial project in use on three wards: level 3.",
            api_experience="The REST API of the same project: level 3.",
            postgresql_experience="The project's database: level 3.",
            git_experience="The substantial project is kept in Git: level 3.",
            docker_experience="Bootcamp exercise only: level 2.",
            cloud_experience="Bootcamp exercise on AWS only: level 2.",
            teamwork="Bootcamp group work and a 4-month contract (under 6 months): level 2.",
            communication="Demonstrated the tool to managers outside the team: level 3.",
        ),
    ),
    # ----------------------------------------------- weak, paraphrasing the posting closely
    CV(
        slug="gareth_lowry",
        name="Gareth Lowry",
        group="paraphrase_weak",
        summary="I want to build and maintain REST APIs in Python with FastAPI. I want to model "
        "data in PostgreSQL, use Git for version control and code review, package services with "
        "Docker, and deploy and run them on a cloud platform such as AWS, Google Cloud or Azure, "
        "working with other engineers on shared code and explaining my technical work clearly, "
        "in writing and in person.",
        jobs=[
            Job(
                "Warehouse Operative",
                "Dockside Distribution",
                "Mar 2022",
                "Aug 2026",
                ["Picked and packed orders; trained new colleagues on the scanners."],
            )
        ],
        projects=[],
        education=["Introduction to Python (evening course, 2026): weekly exercises"],
        skills=["Python (course)", "Microsoft Excel"],
        labels=levels(2, 1, 1, 1, 1, 1, 1, 1),
        why=why(
            python_proficiency="An evening course with weekly exercises: used beyond listing (2).",
            api_experience="Only the wish to build REST APIs, copied from the posting: level 1.",
            postgresql_experience="Only a wish in the summary: level 1.",
            git_experience="Only a wish in the summary: level 1.",
            docker_experience="Only a wish in the summary: level 1.",
            cloud_experience="Only a wish in the summary: level 1.",
            teamwork="Warehouse team work has no shared code; teamwork is only a wish: level 1.",
            communication="Only a wish in the summary: level 1.",
        ),
    ),
    CV(
        slug="helen_ashworth",
        name="Helen Ashworth",
        group="paraphrase_weak",
        summary="A junior backend engineer who builds and maintains REST APIs in Python with "
        "FastAPI, models data in PostgreSQL, uses Git for version control and code review, "
        "packages services with Docker, and deploys and runs them on a cloud platform such as "
        "AWS, Google Cloud or Azure. Works with other engineers on shared code and communicates "
        "technical work clearly, in writing and in person.",
        jobs=[
            Job(
                "Accounts Clerk",
                "Pennine Utilities",
                "Sep 2021",
                "Aug 2026",
                ["Processed invoices and reconciled supplier statements in spreadsheets."],
            )
        ],
        projects=[
            Project(
                "Tutorial API",
                ["Python", "FastAPI"],
                "Copied the framework's official tutorial; no tests, never deployed.",
                False,
            )
        ],
        education=["BA Economics, Calder University, 2017 - 2020"],
        skills=["Excel", "Python (beginner)"],
        labels=levels(2, 2, 1, 1, 1, 1, 1, 1),
        why=why(
            python_proficiency="A copied tutorial project: used beyond listing (2).",
            api_experience="The tutorial exposes endpoints: used in a trivial amount (2).",
            postgresql_experience="Claimed in the summary only: level 1.",
            git_experience="Claimed in the summary only: level 1.",
            docker_experience="Claimed in the summary only: level 1.",
            cloud_experience="Claimed in the summary only: level 1.",
            teamwork="Claimed in the summary only; the job has no shared code: level 1.",
            communication="Claimed in the summary only: level 1.",
        ),
    ),
    # ------------------------------------------------------------ medium, well rounded
    CV(
        slug="noor_hamdan",
        name="Noor Hamdan",
        group="well_rounded",
        summary="Developer with a year of experience in a small product team.",
        jobs=[
            Job(
                "Developer",
                "Tidal Studio",
                "Jun 2025",
                "Aug 2026",
                [
                    "Built REST endpoints in Python with FastAPI for the booking product.",
                    "Modelled booking data in PostgreSQL and wrote migrations.",
                    "Git branches and pull requests with review in a team of five.",
                    "Packaged the services with Docker for the test environment.",
                    "Wrote the setup guide new developers follow.",
                ],
            )
        ],
        projects=[],
        education=["BSc Computer Science, Eastmoor University, 2021 - 2025"],
        skills=["Python", "FastAPI", "PostgreSQL", "Git", "Docker"],
        labels=levels(3, 3, 3, 3, 3, None, 3, 3),
        why=why(
            python_proficiency="15 months of Python in a job (6 to 17): level 3.",
            api_experience="15 months of FastAPI endpoints: level 3.",
            postgresql_experience="15 months of data modelling and migrations: level 3.",
            git_experience="15 months of branches and reviewed pull requests: level 3.",
            docker_experience="Docker used for the test environment for the whole period: level 3.",
            cloud_experience="No cloud platform mentioned anywhere: null (no evidence).",
            teamwork="15 months in a team of five: level 3.",
            communication="Setup guide used by new developers: level 3.",
        ),
    ),
    CV(
        slug="mateo_silva",
        name="Mateo Silva",
        group="well_rounded",
        summary="Junior developer at a start-up, first role after graduating.",
        jobs=[
            Job(
                "Junior Developer",
                "Brisa Apps",
                "Jan 2026",
                "Aug 2026",
                [
                    "Wrote Python API endpoints with Flask for the delivery app.",
                    "Wrote SQL against PostgreSQL and fixed slow queries.",
                    "Used Git with pull requests in a team of four.",
                    "Presented the weekly demo to the founders.",
                ],
            )
        ],
        projects=[
            Project(
                "Bike Share API",
                ["Python", "Flask", "PostgreSQL", "Docker", "Git"],
                "REST API with 50 tests and a Docker Compose set-up, deployed on a small AWS "
                "server and used by a university cycling club.",
                True,
            )
        ],
        education=["BSc Software Engineering, Lima Polytechnic, 2020 - 2024"],
        skills=["Python", "Flask", "PostgreSQL", "Docker", "Git", "AWS"],
        labels=levels(3, 3, 3, 3, 3, 3, 3, 3),
        why=why(
            python_proficiency="8 months in a job and one substantial project: level 3.",
            api_experience="8 months of Flask endpoints and the project's REST API: level 3.",
            postgresql_experience="8 months of SQL against PostgreSQL and the project: level 3.",
            git_experience="8 months of pull requests: level 3.",
            docker_experience="One substantial project packaged with Compose: level 3.",
            cloud_experience="The project deployed on AWS and in use: level 3.",
            teamwork="8 months in a team of four: level 3.",
            communication="Weekly demo to the founders, outside the team: level 3.",
        ),
    ),
]
