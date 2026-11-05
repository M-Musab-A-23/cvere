"""The interview kit generator with a scripted model: validation, the lint and the fallback."""

import json

from agents.interview.kit import (
    MAX_QUESTIONS,
    MIN_QUESTIONS,
    PURPOSES,
    SYSTEM_PROMPT,
    ClaimRef,
    KitDimension,
    KitInput,
    build_prompt,
    fallback_kit,
    generate_kit,
    lint_question,
)

ANCHORS = {
    1: "No Python work is mentioned.",
    2: "Lists Python as a skill.",
    3: "A course project in Python.",
    4: "A deployed Python service with tests.",
    5: "Several maintained Python services with public code.",
}


def kit_input() -> KitInput:
    return KitInput(
        stage="Technical",
        job_title="Backend engineer",
        duration_minutes=60,
        dimensions=[
            KitDimension(
                key="python",
                name="Python",
                description="Builds services in Python.",
                anchors=ANCHORS,
                level=3,
                confidence=0.4,
                to_check=[ClaimRef("proj-0", "Built a payments API in FastAPI", "unverifiable")],
                supporting=[ClaimRef("exp-0", "Two years as a Python developer", "supported")],
            ),
            KitDimension(
                key="sql",
                name="SQL",
                description="Designs relational schemas.",
                anchors={k: v.replace("Python", "SQL") for k, v in ANCHORS.items()},
                level=None,
                must_have_gap=True,
            ),
        ],
    )


def q(text, purpose="probe depth", claim_id=None, strong="Shows a deployed service."):
    return {"text": text, "purpose": purpose, "claim_id": claim_id, "strong_answer": strong}


def scripted(answer):
    calls = []

    def call(prompt, system):
        calls.append((prompt, system))
        return answer if isinstance(answer, str) else json.dumps(answer)

    call.calls = calls
    return call


def questions(result, key):
    return next(d for d in result.dimensions if d["key"] == key)["questions"]


GOOD = {
    "dimensions": [
        {
            "key": "python",
            "questions": [
                q("Tell me about the payments API you built.", "verify a claim", "proj-0"),
                q("How did you test your last Python service?"),
            ],
        },
        {
            "key": "sql",
            "questions": [
                q("Describe a schema you designed.", "fill a gap"),
                q("How would you index a table of orders?", "fill a gap"),
                q("When would you denormalise?", "probe depth"),
            ],
        },
    ]
}


def test_the_prompt_is_blinded_input_only_and_carries_anchors_and_claims():
    prompt = build_prompt(kit_input())
    assert "Built a payments API in FastAPI" in prompt and "proj-0" in prompt
    assert ANCHORS[5] in prompt
    # the level itself is not given to the model, so it cannot leak into a question
    assert '"level"' not in prompt and "0.4" not in prompt
    assert "Never mention levels" in SYSTEM_PROMPT


def test_a_good_model_answer_is_kept_with_ids_purposes_and_claim_text():
    result = generate_kit(kit_input(), call=scripted(GOOD))
    assert result.source == "llm" and result.notes == []
    python = questions(result, "python")
    assert [x["id"] for x in python] == ["python-q1", "python-q2"]
    assert python[0]["purpose"] == "verify a claim" and python[0]["claim_id"] == "proj-0"
    assert python[0]["claim_text"] == "Built a payments API in FastAPI"
    assert all(x["purpose"] in PURPOSES for d in result.dimensions for x in d["questions"])
    assert all(MIN_QUESTIONS <= len(d["questions"]) <= MAX_QUESTIONS for d in result.dimensions)
    assert result.dimensions[0]["anchors"]["5"] == ANCHORS[5]


def test_unknown_dimensions_and_claim_ids_are_removed():
    answer = {
        "dimensions": [
            {"key": "leadership", "questions": [q("Who did you lead?"), q("How?")]},
            {
                "key": "python",
                "questions": [
                    q("Tell me about the CLI tool.", "verify a claim", "proj-99"),
                    q("Which Python libraries do you know well?"),
                ],
            },
        ]
    }
    result = generate_kit(kit_input(), call=scripted(answer))
    assert {d["key"] for d in result.dimensions} == {"python", "sql"}
    python = questions(result, "python")
    assert python[0]["claim_id"] is None and python[0]["purpose"] == "probe depth"
    assert any("unknown dimension 'leadership'" in n for n in result.notes)
    assert any("unknown claim id 'proj-99'" in n for n in result.notes)


def test_questions_with_protected_terms_are_dropped_and_noted():
    answer = {
        "dimensions": [
            {
                "key": "python",
                "questions": [
                    q("Are you married, and could you travel?"),
                    q("What is your age and when did you start programming?"),
                    q("Did you go to a top university for Python?"),
                    q("How did you test your last Python service?"),
                ],
            },
            GOOD["dimensions"][1],
        ]
    }
    result = generate_kit(kit_input(), call=scripted(answer))
    texts = [x["text"] for x in questions(result, "python")]
    assert "How did you test your last Python service?" in texts
    assert not any("married" in t or "age" in t.split() or "top university" in t for t in texts)
    assert len(result.dropped) == 3
    assert {p for d in result.dropped for p in d["problems"]} >= {
        "protected attribute 'married'",
        "protected attribute 'age'",
        "pedigree proxy 'top university'",
    }
    assert sum("Dropped a Python question" in n for n in result.notes) == 3
    # one usable question left: topped up to two from the templates
    assert len(questions(result, "python")) == MIN_QUESTIONS


def test_a_question_that_reveals_the_score_is_dropped():
    assert lint_question("You scored level 2 on Python; why?")
    assert lint_question("Our assessment rated you low.")
    assert lint_question("How did you test your last Python service?") == []
    answer = {
        "dimensions": [
            {
                "key": "python",
                "questions": [
                    q("Why is your Python only level 3?"),
                    *GOOD["dimensions"][0]["questions"],
                ],
            },
            GOOD["dimensions"][1],
        ]
    }
    result = generate_kit(kit_input(), call=scripted(answer))
    assert not any("level 3" in x["text"] for x in questions(result, "python"))
    assert any("mentions the assessment or a score" in n for n in result.notes)


def test_more_than_three_questions_are_cut_and_a_missing_dimension_gets_the_fallback():
    many = [q(f"Question number {i} about Python?") for i in range(5)]
    result = generate_kit(
        kit_input(), call=scripted({"dimensions": [{"key": "python", "questions": many}]})
    )
    assert len(questions(result, "python")) == MAX_QUESTIONS
    sql = questions(result, "sql")
    assert sql and all(x["source"] == "fallback" for x in sql)
    assert sql[0]["purpose"] == "fill a gap"  # the dimension has a must-have gap


def test_an_unknown_purpose_is_replaced():
    answer = json.loads(json.dumps(GOOD))
    answer["dimensions"][0]["questions"][1]["purpose"] = "small talk"
    result = generate_kit(kit_input(), call=scripted(answer))
    assert questions(result, "python")[1]["purpose"] == "probe depth"


def test_without_the_model_the_fallback_is_used():
    def down(prompt, system):
        raise ConnectionError("model server unreachable")

    result = generate_kit(kit_input(), call=down)
    assert result.source == "fallback"
    assert result.notes[0].startswith("Template questions")
    python = questions(result, "python")
    assert python[0]["purpose"] == "probe depth"
    assert python[1]["text"].startswith('Tell me more about "Built a payments API in FastAPI"')
    assert python[1]["claim_id"] == "proj-0" and python[1]["purpose"] == "verify a claim"
    assert ANCHORS[4][:-1].lower() in python[0]["strong_answer"].lower()
    sql = questions(result, "sql")
    assert [x["purpose"] for x in sql] == ["fill a gap", "probe depth"]


def test_bad_json_from_the_model_gives_the_fallback():
    result = generate_kit(kit_input(), call=scripted("this is not json"))
    assert result.source == "fallback"
    result = generate_kit(kit_input(), call=scripted("[1, 2]"))
    assert result.source == "fallback"


def test_the_fallback_asks_about_at_most_two_claims_per_dimension():
    data = kit_input()
    data.dimensions[0].to_check = [
        ClaimRef(f"c{i}", f"Claim {i}", "unverifiable") for i in range(4)
    ]
    result = fallback_kit(data)
    claims = [x for x in questions(result, "python") if x["purpose"] == "verify a claim"]
    assert [x["claim_id"] for x in claims] == ["c0", "c1"]


# ---------- third person strong answers and the mix of purposes ----------
def test_the_prompt_asks_for_third_person_evidence_and_a_mix_of_purposes():
    assert (
        "third person" in SYSTEM_PROMPT and "Describes a specific API they built" in SYSTEM_PROMPT
    )
    assert 'at least one "verify a claim"' in SYSTEM_PROMPT
    assert 'at least one "fill a gap"' in SYSTEM_PROMPT


def test_a_strong_answer_in_the_candidates_voice_is_replaced_and_noted():
    answer = {
        "dimensions": [
            {
                "key": "python",
                "questions": [
                    q("Tell me about the payments API.", "verify a claim", "proj-0", "I built it"),
                    q("How did you test it?", "probe depth", None, "Describes the tests they ran."),
                ],
            },
            GOOD["dimensions"][1],
        ]
    }
    result = generate_kit(kit_input(), call=scripted(answer))
    python = questions(result, "python")
    assert python[0]["strong_answer"].startswith("Shows ")
    assert " I " not in f" {python[0]['strong_answer']} "
    assert python[1]["strong_answer"] == "Describes the tests they ran."
    assert any("candidate's voice" in n for n in result.notes)


def test_a_missing_verify_a_claim_question_is_added_from_a_template_and_noted():
    answer = {
        "dimensions": [
            {
                "key": "python",
                "questions": [q("How do you test Python code?"), q("What do you use for typing?")],
            },
            GOOD["dimensions"][1],
        ]
    }
    result = generate_kit(kit_input(), call=scripted(answer))
    python = questions(result, "python")
    verify = [x for x in python if x["purpose"] == "verify a claim"]
    assert len(verify) == 1 and verify[0]["claim_id"] == "proj-0"
    assert verify[0]["source"] == "fallback"
    assert any('Python: no "verify a claim" question' in n for n in result.notes)
    assert len(python) <= MAX_QUESTIONS


def test_a_full_dimension_gives_up_a_surplus_question_for_the_missing_purpose():
    answer = {
        "dimensions": [
            {
                "key": "python",
                "questions": [q(f"Question number {i} about Python?") for i in range(3)],
            },
            GOOD["dimensions"][1],
        ]
    }
    result = generate_kit(kit_input(), call=scripted(answer))
    python = questions(result, "python")
    assert len(python) == MAX_QUESTIONS
    assert [x["purpose"] for x in python].count("verify a claim") == 1


def test_a_dimension_with_a_gap_gets_a_fill_a_gap_question_if_the_model_gave_none():
    answer = {
        "dimensions": [
            GOOD["dimensions"][0],
            {
                "key": "sql",
                "questions": [
                    q("Describe a schema you designed."),
                    q("When would you denormalise?"),
                ],
            },
        ]
    }
    result = generate_kit(kit_input(), call=scripted(answer))
    sql = questions(result, "sql")
    assert any(x["purpose"] == "fill a gap" for x in sql)
    assert any('SQL: no "fill a gap" question' in n for n in result.notes)


def test_a_dimension_without_claims_or_gaps_needs_no_particular_purpose():
    data = kit_input()
    data.dimensions[0].to_check = []
    answer = {
        "dimensions": [
            {"key": "python", "questions": [q("How do you test Python code?"), q("Why FastAPI?")]},
            GOOD["dimensions"][1],
        ]
    }
    result = generate_kit(data, call=scripted(answer))
    assert not any("Python: no" in n for n in result.notes)
    assert all(x["purpose"] == "probe depth" for x in questions(result, "python"))


def test_the_fallback_kit_covers_the_required_purposes():
    result = fallback_kit(kit_input())
    assert any(x["purpose"] == "verify a claim" for x in questions(result, "python"))
    assert any(x["purpose"] == "fill a gap" for x in questions(result, "sql"))
