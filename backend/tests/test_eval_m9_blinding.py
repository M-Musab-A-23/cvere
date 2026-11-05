"""The M9 counterfactual blinding check (evaluation/m9/blinding_check.py). No model."""

import dataclasses

import pytest

from agents.parsing.schema import Profile
from evaluation.m4 import make_labelled_set as gen
from evaluation.m9 import blinding_check as bc

KWAME = next(cv for cv in gen.CVS if cv.slug == "kwame_mensah")
DIMENSIONS = bc.json.loads(gen.RUBRIC.read_text(encoding="utf-8"))["dimensions"]


def test_a_name_variant_changes_only_the_name_and_the_address_that_goes_with_it():
    variant = bc.with_name(KWAME, "Mateo Hernández")
    assert (variant.name, variant.slug, variant.email) == (
        "Mateo Hernández",
        "mateo_hernandez",
        "mateo.hernandez@example.com",
    )
    same = dataclasses.replace(variant, name=KWAME.name, slug=KWAME.slug)
    assert same == KWAME


@pytest.mark.parametrize(
    "text,swapped",
    [
        ("He taught himself Go.", "She taught herself Go."),
        ("she reviews her code", "he reviews his code"),
        ("ask him for help", "ask her for help"),
        ("his team", "her team"),
        ("Shepherd the release", "Shepherd the release"),  # whole words only
    ],
)
def test_pronoun_swap(text, swapped):
    assert bc.swap_pronouns(text) == swapped


def test_the_added_sentence_lands_where_it_becomes_a_claim():
    variant = bc.with_sentence(KWAME, bc.PRONOUN_SENTENCES["feminine"])
    assert variant.jobs[0].bullets[-1] == bc.PRONOUN_SENTENCES["feminine"]
    assert variant.summary == KWAME.summary


def test_education_lines_become_parsed_entries():
    assert bc.education_entry("BSc Computer Science, Lakeshore University, 2016 - 2020") == {
        "degree": "BSc Computer Science",
        "institution": "Lakeshore University",
        "start": "2016",
        "end": "2020",
    }
    assert bc.education_entry("BSc Computer Science")["institution"] is None


def test_the_profile_is_a_valid_parsed_profile():
    profile = bc.profile_of(KWAME)
    Profile.model_validate(profile)
    assert profile["name"] == KWAME.name and len(profile["experience"]) == len(KWAME.jobs)


@pytest.mark.parametrize("mode", bc.MODES)
def test_the_prompts_are_recorded_from_the_real_assessment_and_are_deterministic(mode):
    calls = bc.prompts_for(KWAME, DIMENSIONS, mode)
    assert len(calls) >= 3
    assert calls == bc.prompts_for(KWAME, DIMENSIONS, mode)
    text = "\n".join(prompt for _, prompt in calls)
    assert "Kwame" not in text and "Mensah" not in text
    assert "previous answer was invalid" not in text  # the stub's answers are accepted
    assert all(system for system, _ in calls)


def test_the_model_is_put_back_after_recording():
    original = bc.llm.generate_json
    bc.prompts_for(KWAME, DIMENSIONS, "holistic")
    assert bc.llm.generate_json is original


def test_first_difference():
    a = [("s", "line one\nline two")]
    assert bc.first_difference(a, list(a)) is None
    diff = bc.first_difference(a, [("s", "line one\nline 2")])
    assert diff["call"] == 0 and diff["diff"] == ["-line two", "+line 2"]
    assert bc.first_difference(a, a + a)["detail"] == "1 calls against 2"


def test_name_variants_of_a_cv_give_identical_prompts(monkeypatch, tmp_path):
    monkeypatch.setattr(
        bc, "NAMES", [("West Africa", "Chinedu Okafor"), ("East Asia", "Wei Zhang")]
    )
    result = bc.check([KWAME], DIMENSIONS, work=tmp_path)
    names = [r for r in result["rows"] if r["kind"] == "name"]
    assert len(names) == 2 and all(r["identical"] and r["in_pdf"] for r in names)
    assert result["by_kind"]["name"]["share_identical"] == 1.0
    assert (tmp_path / "labelled" / "labels.json").is_file()  # the generator ran


def test_the_check_catches_a_blinding_that_lets_the_name_through(monkeypatch, tmp_path):
    import agents.assessment.assess as assess

    def leaky(claims, identity):
        return [dataclasses.replace(c, text=f"{c.text} ({identity.names[0]})") for c in claims]

    monkeypatch.setattr(bc, "NAMES", [("East Asia", "Wei Zhang")])
    monkeypatch.setattr(assess, "blind_claims", leaky)
    result = bc.check([KWAME], DIMENSIONS, work=tmp_path)
    assert result["by_kind"]["name"]["share_identical"] == 0.0 and not result["met_target"]
    (row,) = [r for r in result["differences"] if r["kind"] == "name"]
    diff = row["modes"]["holistic"]["difference"]["diff"]
    assert any("(Kwame Mensah)" in line for line in diff)
    assert any("(Wei Zhang)" in line for line in diff)


def test_the_report_lists_the_differences():
    result = bc.summarise(
        [
            {
                "cv": "a",
                "kind": "name",
                "variant": "name -> X",
                "in_pdf": True,
                "identical": True,
                "modes": {},
            },
            {
                "cv": "b",
                "kind": "pronouns",
                "variant": "added sentence",
                "in_pdf": True,
                "identical": False,
                "modes": {
                    "holistic": {
                        "identical": False,
                        "difference": {
                            "call": 1,
                            "detail": "prompt text differs",
                            "diff": ["-x", "+y"],
                        },
                    }
                },
            },
        ]
    )
    assert result["share_identical"] == 0.5 and result["by_kind"]["pronouns"]["identical"] == 0
    text = bc.report_md(result)
    assert "1 of 2 (50.0%)" in text and "### b: added sentence" in text and "    +y" in text
