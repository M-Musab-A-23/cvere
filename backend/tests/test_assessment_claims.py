from datetime import date

import pytest

from agents.assessment.blind import (
    Identity,
    blind_claims,
    blind_text,
    prestige_mentions,
    protected_mentions,
)
from agents.assessment.claims import extract_claims
from agents.assessment.corroborate import corroborate
from agents.verification.dates import parse_moment
from agents.verification.merge import merge
from agents.verification.runner import make_context, run_verifiers

TODAY = date(2026, 11, 4)

PROFILE = {
    "name": "Ayesha Khan",
    "email": "ayesha.khan@example.com",
    "phone": "+92 300 1234567",
    "education": [
        {
            "institution": "NUST",
            "degree": "BSc",
            "field": "Computer Science",
            "start": "2019",
            "end": "2023",
        }
    ],
    "experience": [
        {
            "title": "Backend Developer",
            "organization": "Acme",
            "start": "Jan 2023",
            "end": "Present",
            "description": "Built REST APIs with FastAPI and PostgreSQL.",
        },
        {"title": "Intern", "organization": "Beta", "start": "2022", "end": "2022"},
    ],
    "projects": [
        {
            "name": "shop-api",
            "description": "Orders service using Docker.",
            "technologies": ["Python"],
            "link": "https://github.com/ayeshakhan/shop-api",
        },
        {"name": "notes", "description": "A notes app."},
    ],
    "skills": ["Python", "FastAPI", "Rust", "python"],
    "certifications": [{"name": "AWS Cloud Practitioner", "issuer": "Amazon"}],
    "publications": [{"title": "On APIs", "link": "https://doi.org/10.1/abc"}],
    "links": [
        {
            "url": "https://github.com/ayeshakhan/shop-api",
            "kind": "code_repository",
            "source": "cv",
        },
        {"url": "https://github.com/ayeshakhan", "kind": "code_repository", "source": "form"},
        {"url": "https://doi.org/10.1/abc", "kind": "publication", "source": "cv"},
    ],
}


def by_id(claims):
    return {c.id: c for c in claims}


# ---------- claims ----------
def test_claim_ids_are_stable_and_cover_every_part_of_the_profile():
    first = [c.id for c in extract_claims(PROFILE)]
    assert first == [c.id for c in extract_claims(PROFILE)]
    assert first == [
        "edu-0",
        "exp-0",
        "exp-1",
        "proj-0",
        "proj-1",
        "skill-python",
        "skill-fastapi",
        "skill-rust",
        "cert-0",
        "pub-0",
        "link-github",
        "link-github-2",
        "link-doi",
    ]


def test_claims_carry_section_source_text_and_link_refs():
    claims = by_id(extract_claims(PROFILE))
    assert claims["edu-0"].section == "education" and "NUST" in claims["edu-0"].text
    assert claims["skill-rust"].section == "skills"
    assert claims["cert-0"].section == "credentials"
    assert claims["link-github-2"].source == "form"
    assert claims["proj-0"].refs == ["link-github"]
    assert claims["pub-0"].refs == ["link-doi"]
    assert claims["proj-1"].refs == []
    assert "Built REST APIs" in claims["exp-0"].text


def test_empty_profile_has_no_claims():
    assert extract_claims({}) == []


# ---------- corroboration ----------
def verdicts(profile, today=TODAY):
    """What the assessment stores: the CV-only verdict merged with the checks that need no
    network (the date checks), which run in every verification mode except "off"."""
    claims = extract_claims(profile)
    internal = corroborate(claims, today)
    checked = run_verifiers(claims, make_context(claims, today), "offline")
    return {k: merge(v, checked.get(k, [])) for k, v in internal.items()}


def test_dates_are_not_checked_by_the_cv_only_rules():
    claims = extract_claims({"experience": [{"title": "Dev", "start": "2022", "end": "2020"}]})
    assert corroborate(claims, TODAY)["exp-0"].verdict == "unverifiable"


def test_skill_supported_when_mentioned_otherwise_unverifiable():
    result = verdicts(PROFILE)
    assert result["skill-fastapi"].verdict == "supported"
    assert result["skill-python"].verdict == "supported"  # project technologies count
    assert result["skill-rust"].verdict == "unverifiable"
    assert 0 <= result["skill-rust"].confidence <= 1 and result["skill-rust"].reason


def test_dates_ok_missing_and_contradicted():
    base = {"title": "Dev", "organization": "X"}
    cases = {
        "ok": ({"start": "2020", "end": "2022"}, "unverifiable"),
        "backwards": ({"start": "2022", "end": "2020"}, "contradicted"),
        "backwards_months": ({"start": "Mar 2022", "end": "Jan 2022"}, "contradicted"),
        "future": ({"start": "2024", "end": "2027"}, "contradicted"),
        "future_month": ({"start": "2024", "end": "Dec 2026"}, "contradicted"),
        "this_year_is_fine": ({"start": "2024", "end": "2026"}, "unverifiable"),
        "this_month_is_fine": ({"start": "2024", "end": "Nov 2026"}, "unverifiable"),
        "present": ({"start": "2024", "end": "Present"}, "unverifiable"),
        "missing_end": ({"start": "2024"}, "partly_supported"),
        "missing_both": ({}, "partly_supported"),
    }
    for name, (dates, expected) in cases.items():
        result = verdicts({"experience": [{**base, **dates}]})["exp-0"]
        assert result.verdict == expected, name
    contradicted = verdicts({"experience": [{**base, "start": "2022", "end": "2020"}]})["exp-0"]
    assert contradicted.confidence >= 0.7 and "before" in contradicted.reason


def test_future_education_is_an_expected_date_not_a_contradiction():
    result = verdicts({"education": [{"institution": "U", "start": "2023", "end": "2027"}]})
    assert result["edu-0"].verdict == "partly_supported"
    backwards = verdicts({"education": [{"institution": "U", "start": "2023", "end": "2021"}]})
    assert backwards["edu-0"].verdict == "contradicted"


def test_project_and_certification_links():
    result = verdicts(PROFILE)
    assert result["proj-0"].verdict == "partly_supported"
    assert result["proj-1"].verdict == "unverifiable"
    assert result["cert-0"].verdict == "unverifiable"
    assert result["pub-0"].verdict == "partly_supported"
    assert result["link-github"].verdict == "unverifiable"


def test_overlapping_jobs_are_allowed_but_noted():
    profile = {
        "experience": [
            {"title": "Dev", "start": "2020", "end": "2023"},
            {"title": "Engineer", "start": "2021", "end": "2024"},
            {"title": "Intern", "start": "2021", "end": "2022"},
        ]
    }
    result = verdicts(profile)
    assert result["exp-0"].verdict == "unverifiable"
    assert any("exp-1" in n for n in result["exp-0"].notes)
    assert any("exp-0" in n for n in result["exp-1"].notes)
    assert result["exp-2"].notes == []  # an internship alongside a job is not noted


def test_back_to_back_jobs_are_not_noted():
    profile = {
        "experience": [
            {"title": "Dev", "start": "Jan 2020", "end": "Jun 2021"},
            {"title": "Engineer", "start": "Jul 2021", "end": "2023"},
        ]
    }
    assert verdicts(profile)["exp-0"].notes == []


def test_parse_moment_formats():
    assert parse_moment("2022") == (2022, None)
    assert parse_moment("March 2022") == (2022, 3)
    assert parse_moment("03/2022") == (2022, 3)
    assert parse_moment("2022-03") == (2022, 3)
    assert parse_moment("Present") == "ongoing"
    assert parse_moment("sometime") is None and parse_moment(None) is None


# ---------- blinding ----------
IDENTITY = Identity.from_profile(PROFILE, account_name="Ayesha Khan", phone="0300 1234567")


def test_name_is_replaced_inside_project_descriptions_and_urls():
    text = "Ayesha Khan built the shop; Khan's repo is github.com/ayeshakhan/shop-api."
    blinded = blind_text(text, IDENTITY)
    assert "Ayesha" not in blinded and "Khan" not in blinded and "ayeshakhan" not in blinded
    assert blinded.startswith("the candidate built the shop")
    assert "github.com/user/shop-api" in blinded


def test_pronouns_and_gender_words_are_neutralised():
    blinded = blind_text(
        "She led her team and he thanked him. A female engineer. Mr. Ali.", IDENTITY
    )
    for word in ("She", "her", "he", "him", "female", "Mr"):
        assert word not in blinded.split()
    assert "They led their team" in blinded
    assert "engineer" in blinded


@pytest.mark.parametrize(
    "feminine,masculine,blinded",
    [
        (
            "colleagues ask her for help",
            "colleagues ask him for help",
            "colleagues ask them for help",
        ),
        ("we thanked her.", "we thanked him.", "we thanked them."),
        ("gave her the keys", "gave him the keys", "gave them the keys"),
        ("reviews her own code", "reviews his own code", "reviews their own code"),
        ("Her manager", "His manager", "Their manager"),
    ],
)
def test_feminine_and_masculine_pronouns_blind_to_the_same_text(feminine, masculine, blinded):
    assert blind_text(feminine, IDENTITY) == blind_text(masculine, IDENTITY) == blinded


def test_email_and_phone_are_removed_from_text():
    blinded = blind_text(
        "Reach ayesha.khan@example.com or +92 300 1234567 or other@site.org / 0300-1234567.",
        IDENTITY,
    )
    assert "@" not in blinded and "1234567" not in blinded


def test_year_ranges_survive_phone_removal():
    assert "2019 2020 2021 2022" in blind_text("Years: 2019 2020 2021 2022", IDENTITY)


def test_personal_fields_nationality_and_marital_status_are_removed():
    text = (
        "Date of Birth: 12.05.2000\nAddress: 5 Mall Road, Lahore\nGender: Female\n"
        "Pakistani national, married. Passport-size photo attached. Speaks German."
    )
    blinded = blind_text(text, IDENTITY)
    for word in ("2000", "Mall Road", "Female", "Pakistani", "married", "photo"):
        assert word not in blinded
    assert "Speaks German" in blinded


def test_institution_names_are_kept_even_if_they_look_like_nationalities():
    identity = Identity.from_profile(
        {"name": "Ali Raza", "education": [{"institution": "Indian Institute of Technology"}]}
    )
    assert "Indian Institute of Technology" in blind_text(
        "Studied at Indian Institute of Technology.", identity
    )


def test_ordinary_words_are_not_damaged():
    blinded = blind_text("Built a single-page app in MS Excel and Python.", IDENTITY)
    assert blinded == "Built a single-page app in MS Excel and Python."


def test_blind_claims_keep_ids_and_blind_text_only():
    claims = extract_claims(PROFILE)
    blinded = blind_claims(claims, IDENTITY)
    assert [c.id for c in blinded] == [c.id for c in claims]
    assert all("ayeshakhan" not in c.text for c in blinded)
    assert any("ayeshakhan" in c.text for c in claims)  # originals are untouched


def test_rationale_checks_find_protected_and_prestige_wording():
    assert "female" in protected_mentions("A strong female candidate")
    assert protected_mentions("Clear API work with tests.") == []
    assert "prestigious" in prestige_mentions("Studied at a prestigious university")
    assert prestige_mentions("Studied at NUST.") == []


def _long_profile(pronoun: str) -> dict:
    # The pronoun sits before the cut, and "she"/"he" differ in length from the blinded "they".
    filler = " ".join(f"word{i}" for i in range(60))
    description = f"Colleagues say {pronoun} mentors joiners and {pronoun} reviews code. {filler}"
    return {
        "name": "Ana Costa",
        "experience": [{"title": "Engineer", "organization": "Acme", "description": description}],
        "projects": [{"name": "Tool", "technologies": ["Python"], "description": description}],
    }


@pytest.mark.parametrize("index", [0, 1])
def test_a_long_claim_blinds_to_the_same_text_whichever_pronoun_it_has(index):
    texts = []
    for pronoun in ("she", "he"):
        profile = _long_profile(pronoun)
        identity = Identity.from_profile(profile)
        claims = blind_claims(extract_claims(profile), identity)
        texts.append([c.text for c in claims])
    assert texts[0] == texts[1]
    description = texts[0][index].split("Described work: ", 1)[1]
    assert len(description) <= 400
    assert description.endswith("…")  # the claim really was cut


def test_the_stored_claim_is_still_cut_to_the_limit_before_blinding():
    claim = extract_claims(_long_profile("she"))[0]
    assert len(claim.text.split("Described work: ", 1)[1]) <= 400


ORG_PROFILE = {
    "name": "Ana Costa",
    "education": [{"institution": "Instituto Costa Pereira", "degree": "BSc"}],
    "experience": [{"title": "Engineer", "organization": "Costa e Filhos"}],
    "certifications": [{"name": "Cloud Practitioner", "issuer": "Costa Training"}],
}


def test_a_surname_stays_inside_organisation_names_but_not_in_free_text():
    identity = Identity.from_profile(ORG_PROFILE)
    texts = {c.id: c.text for c in blind_claims(extract_claims(ORG_PROFILE), identity)}
    assert "at Instituto Costa Pereira" in texts["edu-0"]
    assert "at Costa e Filhos" in texts["exp-0"]
    assert "from Costa Training" in texts["cert-0"]
    assert (
        blind_text("Reference: Costa wrote this.", identity)
        == "Reference: the candidate wrote this."
    )


def test_the_full_name_and_first_name_are_still_removed_inside_organisation_names():
    profile = {
        **ORG_PROFILE,
        "experience": [
            {"title": "Engineer", "organization": "Ana Costa Consulting"},
            {"title": "Analyst", "organization": "Ana Pereira Ltd"},
        ],
    }
    identity = Identity.from_profile(profile)
    texts = {c.id: c.text for c in blind_claims(extract_claims(profile), identity)}
    assert texts["exp-0"] == "Worked as Engineer at the candidate Consulting."
    assert texts["exp-1"] == "Worked as Analyst at the candidate Pereira Ltd."


def test_changing_only_the_name_does_not_change_prompts_with_a_family_business():
    prompts = []
    for name in ("Ana Costa", "Wei Zhang"):
        profile = {**ORG_PROFILE, "name": name}
        identity = Identity.from_profile(profile)
        prompts.append([c.text for c in blind_claims(extract_claims(profile), identity)])
    assert prompts[0] == prompts[1]
