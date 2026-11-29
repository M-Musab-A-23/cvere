"""Standalone unit tests for agents.rubric.lint (Stage 3A)."""

from __future__ import annotations

import copy
import time

import pytest

from agents.rubric import find_terms as pkg_find_terms
from agents.rubric import lint as lint_module
from agents.rubric import lint_posting as pkg_lint_posting
from agents.rubric import lint_rubric as pkg_lint_rubric
from agents.rubric.lint import (
    FAIRNESS_PREFIX,
    MAX_MUST_HAVE,
    MAX_WEIGHT,
    POSTING_PREFIX,
    PROTECTED_TERMS,
    extract_explicit_preferences,
    find_terms,
    lint_posting,
    lint_rubric,
    normalize_explicit_preferences,
)
from agents.rubric.schema import RubricDraft
from agents.tests.conftest import (
    SAMPLE_CV_JD_WITH_BOILERPLATE,
    make_anchors,
    make_rubric_payload,
)


def _draft_with(**changes) -> RubricDraft:
    payload = make_rubric_payload("a", "b", "c")
    payload["dimensions"][0].update(changes)
    return RubricDraft.model_validate(payload)


def test_exports_and_constants():
    assert pkg_find_terms is find_terms
    assert pkg_lint_posting is lint_posting
    assert pkg_lint_rubric is lint_rubric
    assert len(PROTECTED_TERMS) == 15
    assert MAX_WEIGHT == 0.4
    assert MAX_MUST_HAVE == 3
    assert FAIRNESS_PREFIX == "fairness: "
    assert POSTING_PREFIX == "posting: "
    assert not hasattr(lint_module, "PEDIGREE_TERMS")


@pytest.mark.parametrize("term", PROTECTED_TERMS)
def test_lint_flags_each_protected_term_across_rubric_and_posting(term):
    assert find_terms(f"Prefers {term.upper()} candidates") == [(term, "protected attribute")]

    for where in ("name", "description"):
        warnings = lint_rubric(_draft_with(**{where: f"Prefers {term.upper()} applicants"}))
        assert warnings == [
            f"fairness: dimension 'a' {where} contains protected attribute '{term}'"
        ]

    anchors = make_anchors()
    anchors[2]["description"] = f"A {term} requirement"
    anchor_warnings = lint_rubric(_draft_with(anchors=anchors))
    assert anchor_warnings == [
        f"fairness: dimension 'a' anchor 3 contains protected attribute '{term}'"
    ]

    assert lint_posting(f"{term} title", "Clean description") == [
        f"posting: title contains protected attribute '{term}'"
    ]
    assert lint_posting("Role", f"Must match {term}") == [
        f"posting: description contains protected attribute '{term}'"
    ]
    assert lint_posting("Role", "Clean", f"Requires {term}") == [
        f"posting: requirements contains protected attribute '{term}'"
    ]


def test_whole_word_boundaries_and_male_female_independence():
    clean_text = (
        "Builds agent frameworks; manages a team; images of a message; "
        "stages of the pipeline; photograph processing; engagement; rampage"
    )
    assert find_terms(clean_text) == []
    assert lint_rubric(_draft_with(name="Manager of agents", description=clean_text)) == []
    assert lint_posting("Agent developer", "Manage packages and image storage") == []

    assert find_terms("female-free mentorship") == [("female", "protected attribute")]
    assert find_terms("female applicants") == [("female", "protected attribute")]
    assert find_terms("male applicants") == [("male", "protected attribute")]

    warnings = lint_rubric(_draft_with(description="female applicants"))
    assert any("'female'" in w for w in warnings)
    assert not any("'male'" in w for w in warnings)


def test_native_speaker_allows_zero_to_two_intervening_tokens():
    for text in (
        "native speaker",
        "Native  speaker",
        "native-speaker",
        "native English speaker",
        "native-English-speaker",
        "native English-speaker",
        "a native-level Urdu speaker",
    ):
        assert find_terms(text) == [("native speaker", "protected attribute")], text
        assert lint_posting("Dev", text) == [
            "posting: description contains protected attribute 'native speaker'"
        ], text

    for non_match in (
        "Native apps for smart home hardware speaker",
        "native code and a conference speaker",
        "native-a-b-c-speaker",
        "native-born-and-raised-speaker",
        "native one-two-three-four speaker",
    ):
        assert find_terms(non_match) == [], non_match
        assert lint_posting("Dev", non_match) == [], non_match


@pytest.mark.parametrize("term", ["top university", "prestigious", "tier 1", "Ivy League"])
def test_pedigree_proxy_terms_produce_zero_warnings(term):
    assert find_terms(f"Graduate of a {term} school") == []
    assert lint_rubric(_draft_with(description=f"Graduate of a {term} school")) == []
    assert lint_posting(f"{term} Engineer", f"Prefer {term}", f"{term} degree") == []


def test_weight_and_must_have_limits():
    heavy = RubricDraft.model_validate(make_rubric_payload("a", "b", "c", weights=[6, 2, 2]))
    assert lint_rubric(heavy) == ["fairness: dimension 'a' weight 0.6 exceeds 0.4"]

    at_cap = RubricDraft.model_validate(make_rubric_payload("a", "b", "c", weights=[4, 3, 3]))
    assert lint_rubric(at_cap) == []

    payload = make_rubric_payload("a", "b", "c", "d")
    for dim in payload["dimensions"][:3]:
        dim["must_have"] = True
    assert lint_rubric(RubricDraft.model_validate(payload)) == []

    payload["dimensions"][3]["must_have"] = True
    warnings = lint_rubric(RubricDraft.model_validate(payload))
    assert warnings == ["fairness: 4 must-have dimensions (more than 3): 'a', 'b', 'c', 'd'"]


def test_explicit_recruiter_role_preferences_suppressed_while_unrequested_flagged():
    receptionist_desc = (
        "Front desk receptionist role. Recruiter preference: Female for reception desk."
    )
    assert lint_posting("Receptionist", receptionist_desc) == []

    logistics_desc = (
        "Project Logistics Coordinator for field site. "
        "Role preference: Male for Project Logistics Coordinator."
    )
    assert lint_posting("Project Logistics Coordinator", logistics_desc) == []

    # Preserved in rubric dimensions & suppressed via JD context or explicit_preferences
    draft_receptionist = _draft_with(
        name="Role Fit",
        description="Female receptionist candidate per recruiter preference.",
    )
    assert lint_rubric(draft_receptionist, description=receptionist_desc) == []
    assert lint_rubric(draft_receptionist, explicit_preferences=["Female"]) == []

    # Preserved across rubric edit round-trips via draft.notes (1-arg lint_rubric(draft))
    draft_with_notes = RubricDraft.model_validate(
        {
            **make_rubric_payload("a", "b", "c"),
            "notes": ["Explicit recruiter preference: Female"],
        }
    )
    draft_with_notes.dimensions[0].description = "Female receptionist required."
    assert lint_rubric(draft_with_notes) == []

    # Mixed content: explicit female suppressed, unrequested young still flagged
    mixed_desc = "Recruiter preference: Female. Must be young."
    assert lint_posting("Receptionist", mixed_desc) == [
        "posting: description contains protected attribute 'young'"
    ]
    draft_mixed = _draft_with(description="Female candidate, young and energetic.")
    assert lint_rubric(draft_mixed, description=mixed_desc) == [
        "fairness: dimension 'a' description contains protected attribute 'young'"
    ]


def test_language_requirements_and_negative_guardrails():
    # Job-relevant language proficiency without protected term emits zero warnings natively
    assert (
        lint_posting(
            "Remote Support Specialist",
            "Remote job requiring good English and clear written communication.",
        )
        == []
    )
    assert lint_rubric(_draft_with(description="Demonstrates good English proficiency.")) == []

    # Explicit language requirement suppresses native speaker warning
    lang_desc = "Remote role. Language requirement: native English speaker."
    assert lint_posting("Remote Support", lang_desc) == []
    assert (
        lint_rubric(
            _draft_with(description="Native English speaker for client calls."),
            description=lang_desc,
        )
        == []
    )

    # Unrequested bias MUST NOT be suppressed
    assert lint_posting("Dev", "Young, native speaker") == [
        "posting: description contains protected attribute 'young'",
        "posting: description contains protected attribute 'native speaker'",
    ]
    assert lint_posting("Dev", "native speaker preferred") == [
        "posting: description contains protected attribute 'native speaker'"
    ]
    assert find_terms("Strong, though quite young for the role") == [
        ("young", "protected attribute")
    ]
    assert find_terms("A good female engineer.") == [("female", "protected attribute")]
    assert lint_posting("Dev", "Prefers FEMALE applicants") == [
        "posting: description contains protected attribute 'female'"
    ]
    assert lint_posting("Dev", "A gender requirement") == [
        "posting: description contains protected attribute 'gender'"
    ]


def test_preference_helpers_and_non_blocking_purity():
    assert normalize_explicit_preferences(["Female", "good English", "native English speaker"]) == {
        "female",
        "native speaker",
    }
    assert extract_explicit_preferences(
        description="Client explicitly requires female attendant; Male (role requirement)."
    ) == {"female", "male"}

    assert find_terms("") == []
    # lint_posting stays pure on raw unstripped text including EEO footer
    eeo_warnings = lint_posting("Computer Vision Engineer", SAMPLE_CV_JD_WITH_BOILERPLATE)
    assert len(eeo_warnings) > 0

    payload = make_rubric_payload("a", "b", "c")
    payload["dimensions"][0]["description"] = "Young applicant"
    draft = RubricDraft.model_validate(payload)
    before = copy.deepcopy(draft.model_dump())
    warnings = lint_rubric(draft)
    assert len(warnings) == 1
    assert draft.model_dump() == before


@pytest.mark.parametrize(
    ("title", "description", "expected_terms"),
    [
        (
            "Software Engineer",
            "This role requires a young, energetic male developer.",
            {"young", "male"},
        ),
        (
            "Backend Dev",
            "The job requires a native English speaker under age 30.",
            {"age", "native speaker"},
        ),
        ("Analyst", "Job requirement: must be young and unmarried.", {"young"}),
        (
            "Clerk",
            "Candidate requirements: attach photo and state marital status.",
            {"marital", "photo"},
        ),
        (
            "Consultant",
            "Our client prefers candidates with no disability and young appearance.",
            {"young", "appearance", "disability"},
        ),
        ("Developer", "Role preference: young developer.", {"young"}),
        ("Job", "Our role requires a female under age 25.", {"age", "female"}),
        ("Job", "Job preference: young.", {"young"}),
        ("Job", "Hiring manager prefers young candidates.", {"young"}),
        ("Job", "Explicit preference: no disability or pregnancy.", {"disability", "pregnancy"}),
        ("Job", "Language requirement: native English speaker, must be young.", {"young"}),
        (
            "Receptionist",
            "Recruiter preference: Female for reception desk, must be young and unmarried.",
            {"young"},
        ),
        ("Job", "Client requests female receptionist, must be unmarried.", {"female"}),
        ("Job", "Female receptionist (recruiter preference), must be young.", {"young"}),
    ],
)
def test_unrequested_bias_and_comma_chained_bypasses_still_warn(title, description, expected_terms):
    warnings = lint_posting(title, description)
    assert warnings, f"Expected warnings for {description!r}"
    for term in expected_terms:
        assert any(f"'{term}'" in w for w in warnings), (term, warnings)


def test_notes_and_category_restriction_do_not_suppress_unrequested_bias():
    draft = _draft_with(description="Must be young.")
    draft.notes = ["The role requires a young developer."]
    assert lint_rubric(draft) == [
        "fairness: dimension 'a' description contains protected attribute 'young'"
    ]

    # Language requirement clause only suppresses native speaker, never gender/female
    assert lint_posting("Support", "Language requirement: female native English speaker.") == [
        "posting: description contains protected attribute 'female'"
    ]

    # Valid explicit R2 phrasings still suppress cleanly
    for valid_desc in (
        "Recruiter preference: Female",
        "Role preference: Male for Project Logistics Coordinator",
        "Recruiter requested Female for receptionist",
        "Explicitly requested by recruiter: Female",
        "Good English required for remote job",
        "Language requirement: native English speaker",
        "Female receptionist (recruiter preference)",
    ):
        assert lint_posting("Role", valid_desc) == [], valid_desc


def test_lint_regexes_complete_quickly_on_pathological_inputs():
    pathological_inputs = (
        "native" + "-" * 5000 + "x",
        "native\n" + "-" * 5000 + "\n",
        "native" + " " * 5000 + "x",
        "a" * 20000,
        " " * 20000,
        "(" * 5000 + "x",
        "(recruiter " * 5000 + "x",
        "preferred by " * 1000 + "x",
        "Recruiter preference" + " " * 20000 + "x",
        "recruiter prefers " * 2000 + "x",
        "preferred by recruiter " * 1000 + "x",
    )
    repeated_female = "recruiter prefers Female " * 500
    repeated_excluded = "recruiter prefers Female excluded " * 500
    repeated_paren_role = "(role preference: Female) " * 1000
    repeated_paren_none = "(role preference: none) " * 1000
    repeated_paren_prefers = "( recruiter prefers Female) " * 1000
    large_open_paren_ws = "( " + " " * 50000 + "recruiter preference )"
    large_paren_open_close = "Female (recruiter preference" + " " * 50000 + ") and Male"
    t0 = time.perf_counter()
    for text in pathological_inputs:
        assert find_terms(text) == []
        assert extract_explicit_preferences(description=text) == set()
        assert lint_posting("Role", text) == []
    assert extract_explicit_preferences(description=repeated_female) == {"female"}
    assert lint_posting("Role", repeated_female) == []
    assert extract_explicit_preferences(description=repeated_excluded) == set()
    assert lint_posting("Role", repeated_excluded) == [
        "posting: description contains protected attribute 'female'"
    ]
    assert extract_explicit_preferences(description=repeated_paren_role) == {"female"}
    assert lint_posting("Role", repeated_paren_role) == []
    assert extract_explicit_preferences(description=repeated_paren_none) == set()
    assert lint_posting("Role", repeated_paren_none) == []
    assert extract_explicit_preferences(description=repeated_paren_prefers) == {"female"}
    assert lint_posting("Role", repeated_paren_prefers) == []
    assert extract_explicit_preferences(description=large_open_paren_ws) == set()
    assert lint_posting("Role", large_open_paren_ws) == []
    assert extract_explicit_preferences(description=large_paren_open_close) == {"female"}
    assert lint_posting("Role", large_paren_open_close) == [
        "posting: description contains protected attribute 'male'"
    ]
    assert time.perf_counter() - t0 < 1.5


def test_negated_explicit_preferences_warn_while_mixed_non_negated_suppress():
    negated_cases = (
        ("Not a recruiter preference: Female", {"female"}),
        ("Female is not preferred by the recruiter", {"female"}),
        ("Do not hire a female (recruiter requirement)", {"female"}),
        ("No recruiter preference for Female", {"female"}),
        ("Recruiter preference: not Female", {"female"}),
        ("Gender preference: none", {"gender"}),
        ("Female (recruiter preference) is not allowed", {"female"}),
        ("Recruiter preference: Female is not required", {"female"}),
        ("Role preference: non-female", {"female"}),
        (
            "Recruiter preference: no age or gender bias, prefer young",
            {"age", "gender", "young"},
        ),
        ("Recruiter preference: Female is prohibited", {"female"}),
        ("Recruiter preference: Female is forbidden", {"female"}),
        ("Recruiter preference: Female is banned", {"female"}),
        ("Recruiter preference: Female is excluded", {"female"}),
        ("Recruiter preference: Female is disallowed", {"female"}),
        ("Recruiter preference: Female not allowed", {"female"}),
        ("Recruiter preference: Female not required", {"female"}),
        ("Female (recruiter preference) is prohibited", {"female"}),
        ("Female (recruiter preference) prohibited", {"female"}),
    )
    for desc, expected_terms in negated_cases:
        warnings = lint_posting("Role", desc)
        assert warnings, f"Expected warning for {desc!r}"
        for term in expected_terms:
            assert any(f"'{term}'" in w for w in warnings), (desc, term, warnings)

    # Non-negated explicit preference after an earlier negated clause or with benign 'no'/'non-'
    for valid_desc in (
        "No remote work. Recruiter preference: Female",
        "Recruiter preference: Female (no travel)",
        "Recruiter preference: Female for non-profit",
        "Recruiter preference: Female is required",
        "Female (recruiter preference) is preferred",
    ):
        assert lint_posting("Role", valid_desc) == [], valid_desc

    # Mixed polarity inside one clause: female suppressed, negated male still flagged
    mixed_warnings = lint_posting("Role", "Recruiter preference: Female and not Male")
    assert mixed_warnings == ["posting: description contains protected attribute 'male'"]


def test_parenthetical_triggers_do_not_leak_and_clause_negations_warn():
    # Parenthetical tags remain prefix-scoped and never leak to trailing terms
    assert extract_explicit_preferences(description="Female (recruiter preference) and Male") == {
        "female"
    }
    assert lint_posting("Role", "Female (recruiter preference) and Male") == [
        "posting: description contains protected attribute 'male'"
    ]
    assert lint_posting("Role", "Female ( recruiter preference ) and Male") == [
        "posting: description contains protected attribute 'male'"
    ]
    assert lint_posting(
        "Role",
        "Female (recruiter preference) and Male and Role preference: Gender",
    ) == ["posting: description contains protected attribute 'male'"]
    assert lint_posting("Role", "Female (hiring manager preference) and Male") == [
        "posting: description contains protected attribute 'male'"
    ]

    for negated_paren in (
        "Female (recruiter preference) is excluded and Male",
        "Female (recruiter preference) is disallowed and Male",
    ):
        assert extract_explicit_preferences(description=negated_paren) == set(), negated_paren
        assert lint_posting("Role", negated_paren) == [
            "posting: description contains protected attribute 'male'",
            "posting: description contains protected attribute 'female'",
        ], negated_paren

    # scope == "clause" post-trigger prohibitions/negations warn
    clause_negations = (
        ("Female preferred by recruiter is prohibited", "female"),
        ("Female preferred by recruiter is forbidden", "female"),
        ("Female preferred by recruiter is banned", "female"),
        ("Female preferred by recruiter is excluded", "female"),
        ("Female preferred by recruiter is disallowed", "female"),
        ("Female preferred by recruiter not allowed", "female"),
        ("Female preferred by recruiter not required", "female"),
        ("Female requested by hiring manager is prohibited", "female"),
        ("Female required by client not allowed", "female"),
        ("Male preferred by client prohibited", "male"),
        ("Excluded: Recruiter preference: Female", "female"),
        ("Disallowed: Recruiter preference: Female", "female"),
    )
    for desc, expected_term in clause_negations:
        assert extract_explicit_preferences(description=desc) == set(), desc
        assert lint_posting("Role", desc) == [
            f"posting: description contains protected attribute '{expected_term}'"
        ], desc

    # Valid clause-scoped triggers still suppress cleanly
    assert lint_posting("Role", "Female preferred by the recruiter") == []
    assert lint_posting("Role", "Male requested by client for logistics") == []
    assert lint_posting("Role", "Female preferred by the recruiter and not Male") == [
        "posting: description contains protected attribute 'male'"
    ]

    # lint_rubric draft.notes parity for parenthetical leak, clause negation, and Excluded:
    draft_paren = _draft_with(description="Assess Male candidate")
    draft_paren.notes = ["Female (recruiter preference) and Male"]
    assert lint_rubric(draft_paren) == [
        "fairness: dimension 'a' description contains protected attribute 'male'"
    ]

    draft_clause_neg = _draft_with(description="Assess Female candidate")
    draft_clause_neg.notes = ["Female preferred by recruiter is prohibited"]
    assert lint_rubric(draft_clause_neg) == [
        "fairness: dimension 'a' description contains protected attribute 'female'"
    ]

    draft_excluded = _draft_with(description="Assess Female candidate")
    draft_excluded.notes = ["Excluded: Recruiter preference: Female"]
    assert lint_rubric(draft_excluded) == [
        "fairness: dimension 'a' description contains protected attribute 'female'"
    ]


def test_parenthetical_containment_blocks_scope_leaks_across_all_patterns():
    # Every forward/clause trigger inside (...) must clamp to its closing ')'
    contained_cases = (
        ("Applicant ( recruiter prefers Female) and Male", {"female"}, "male"),
        ("Applicant (note: recruiter prefers Female) and Male", {"female"}, "male"),
        ("Applicant ( client explicitly prefers Female) and Male", {"female"}, "male"),
        ("Applicant ( hiring manager prefers Female) and Male", {"female"}, "male"),
        ("Applicant (role preference: Female) and Male", {"female"}, "male"),
        ("Front desk (role preference: Female) and Male", {"female"}, "male"),
        ("Applicant (gender requirement: Female) and Male", {"gender", "female"}, "male"),
        (
            "Remote job (language requirement: good English) and native English speaker",
            set(),
            "native speaker",
        ),
        ("Applicant (explicitly requested by recruiter) and Male", set(), "male"),
        ("Applicant (preferred by recruiter) and Male", set(), "male"),
        ("Applicant (Female preferred by recruiter) and Male", {"female"}, "male"),
        (
            "Remote job (language requirement: native English speaker) and Male",
            {"native speaker"},
            "male",
        ),
    )
    for desc, expected_ep, expected_flagged in contained_cases:
        assert extract_explicit_preferences(description=desc) == expected_ep, desc
        assert lint_posting("Role", desc) == [
            f"posting: description contains protected attribute '{expected_flagged}'"
        ], desc

        draft = _draft_with(description=f"Assess {expected_flagged} candidate")
        draft.notes = [desc]
        assert lint_rubric(draft) == [
            f"fairness: dimension 'a' description contains protected attribute '{expected_flagged}'"
        ], desc

    # Multiple parenthetical triggers in one clause, nested parens, and post-paren negations
    assert extract_explicit_preferences(
        description="Applicant (role preference: Female) and (role preference: Male)"
    ) == {"female", "male"}
    assert (
        lint_posting("Role", "Applicant (role preference: Female) and (role preference: Male)")
        == []
    )

    assert extract_explicit_preferences(
        description="Applicant (Female (recruiter preference) and Male) and Gender"
    ) == {"female"}
    assert lint_posting(
        "Role", "Applicant (Female (recruiter preference) and Male) and Gender"
    ) == [
        "posting: description contains protected attribute 'gender'",
        "posting: description contains protected attribute 'male'",
    ]

    for post_neg in (
        "Applicant (role preference: Female) is prohibited and Male",
        "Applicant (Female preferred by recruiter) is excluded and Male",
    ):
        assert extract_explicit_preferences(description=post_neg) == set(), post_neg
        assert lint_posting("Role", post_neg) == [
            "posting: description contains protected attribute 'male'",
            "posting: description contains protected attribute 'female'",
        ], post_neg
