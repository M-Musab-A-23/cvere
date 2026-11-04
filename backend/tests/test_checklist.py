import json
from datetime import date

import httpx
import pytest

from agents.assessment import checklist
from agents.assessment.agents import DimResult, SectionResult
from agents.assessment.aggregate import Evidence, aggregate
from agents.assessment.assess import assess_profile
from agents.assessment.checklist import (
    Check,
    batches,
    checklist_level,
    parse_answer,
    run_section_checklist,
    validate_answer,
)
from agents.assessment.claims import Claim

TODAY = date(2026, 11, 1)


def dim(key, name, weight=0.5, sources=("cv",)):
    return {
        "key": key,
        "name": name,
        "description": f"About {name}.",
        "weight": weight,
        "must_have": False,
        "evidence_sources": list(sources),
        "anchors": [{"level": n, "description": f"Anchor {n} of {name}."} for n in range(1, 6)],
    }


PYTHON = dim("python_proficiency", "Python proficiency")
DOCKER = dim("docker_experience", "Docker experience")


def claim(cid, text, section="experience", kind="experience", **meta):
    return Claim(id=cid, kind=kind, section=section, text=text, meta=meta)


JOB = claim(
    "exp-0",
    "Worked as Engineer at Acme from Mar 2022 to Aug 2026. Described work: Python services.",
    start="Mar 2022",
    end="Aug 2026",
)
OTHER = claim("exp-1", "Worked as Clerk at a shop from Jan 2019 to Dec 2019.")
VERDICTS = {"exp-0": "unverifiable", "exp-1": "unverifiable"}


def met(*levels, cited=("exp-0",)):
    return {lv: Check(True, list(cited)) for lv in levels}


# ---------- the level rule ----------
def test_no_relevant_claim_means_null_whatever_the_model_says():
    assert checklist_level(met(2, 3, 4, 5), []) == (None, [])


def test_relevant_claim_with_no_level_met_is_level_one():
    assert checklist_level({}, ["exp-0"]) == (1, ["exp-0"])
    assert checklist_level({2: Check(False, [])}, ["exp-0"]) == (1, ["exp-0"])


def test_level_is_the_highest_with_every_lower_level_met():
    assert checklist_level(met(2), ["exp-0"])[0] == 2
    assert checklist_level(met(2, 3), ["exp-0"])[0] == 3
    assert checklist_level(met(2, 3, 4, 5), ["exp-0"])[0] == 5


def test_a_gap_stops_the_climb():
    assert checklist_level(met(2, 4, 5), ["exp-0"])[0] == 2
    assert checklist_level(met(3, 4), ["exp-0"])[0] == 1  # level 2 never met


def test_a_level_met_without_citation_does_not_count():
    checks = {2: Check(True, ["exp-0"]), 3: Check(True, []), 4: Check(True, ["exp-0"])}
    assert checklist_level(checks, ["exp-0"])[0] == 2


def test_cited_claims_are_those_behind_the_met_levels():
    checks = {2: Check(True, ["a"]), 3: Check(True, ["b", "a"]), 4: Check(False, ["c"])}
    assert checklist_level(checks, ["a", "b", "c"]) == (3, ["a", "b"])


# ---------- parsing ----------
def answer(**dims):
    return json.dumps(dims)


def levels(*met_levels, cited=("exp-0",)):
    return {
        str(n): {"met": n in met_levels, "cited": list(cited) if n in met_levels else []}
        for n in (2, 3, 4, 5)
    }


def test_parse_accepts_strings_for_booleans_and_a_single_cited_id():
    raw = answer(python_proficiency={"2": {"met": "yes", "cited": "exp-0"}, "3": False})
    parsed = parse_answer(raw, ["python_proficiency"])["python_proficiency"]
    assert parsed[2] == Check(True, ["exp-0"])
    assert parsed[3] == Check(False, [])


def test_parse_rejects_an_answer_with_none_of_the_dimensions():
    with pytest.raises(ValueError):
        parse_answer(answer(other={}), ["python_proficiency"])
    with pytest.raises(ValueError):
        parse_answer("[1, 2]", ["python_proficiency"])


def test_validation_drops_citations_that_do_not_mention_the_dimension():
    raw = answer(python_proficiency=levels(2, 3, cited=("exp-1", "nope")))
    (result,), _ = validate_answer(raw, [JOB, OTHER], [PYTHON])
    # exp-1 never mentions Python and "nope" does not exist: both met levels lose their citation
    assert result.level == 1
    assert any("ignored citations" in n for n in result.notes)
    assert any("no cited evidence" in n for n in result.notes)


def test_validation_gives_level_and_a_fixed_rationale():
    raw = answer(python_proficiency=levels(2, 3))
    (result,), _ = validate_answer(raw, [JOB, OTHER], [PYTHON])
    assert result.level == 3 and result.cited_claims == ["exp-0"]
    assert result.rationale.startswith("Shows level 3 (")
    assert "exp-0" in result.rationale and "Level 4 is not shown" in result.rationale


# ---------- section agent ----------
def patch_model(monkeypatch, fake):
    monkeypatch.setattr(checklist.llm, "generate_json", fake)


def test_only_dimensions_the_section_mentions_are_asked(monkeypatch):
    prompts = []

    def fake(prompt, **kwargs):
        prompts.append(prompt)
        return answer(python_proficiency=levels(2, 3, 4))

    patch_model(monkeypatch, fake)
    result = run_section_checklist(
        "experience", [JOB, OTHER], VERDICTS, [PYTHON, DOCKER], today=TODAY
    )
    assert len(prompts) == 1
    assert "python_proficiency" in prompts[0] and "docker_experience" not in prompts[0]
    assert '"duration_months": 54' in prompts[0]  # Mar 2022 to Aug 2026, both months counted
    assert "Does the evidence show: Anchor 4 of Python proficiency." in prompts[0]
    assert "Anchor 1 of" not in prompts[0]
    by_key = {r.dimension_key: r for r in result.results}
    assert by_key["python_proficiency"].level == 4
    assert by_key["docker_experience"].level is None  # nothing mentions it: null, no question


def test_no_model_call_when_nothing_in_the_section_mentions_any_dimension(monkeypatch):
    def fake(*args, **kwargs):
        raise AssertionError("the model must not be called")

    patch_model(monkeypatch, fake)
    result = run_section_checklist("experience", [OTHER], VERDICTS, [PYTHON], today=TODAY)
    assert [r.level for r in result.results] == [None]


def test_malformed_answer_is_retried_once_then_succeeds(monkeypatch):
    replies = iter(["not json", answer(python_proficiency=levels(2))])
    prompts = []

    def fake(prompt, **kwargs):
        prompts.append(prompt)
        return next(replies)

    patch_model(monkeypatch, fake)
    result = run_section_checklist("experience", [JOB], VERDICTS, [PYTHON], today=TODAY)
    assert result.source == "llm" and result.results[0].level == 2
    assert "previous answer was invalid" in prompts[1]


def test_two_bad_answers_fall_back_to_keywords(monkeypatch):
    patch_model(monkeypatch, lambda *a, **k: "{}")
    result = run_section_checklist("experience", [JOB], VERDICTS, [PYTHON], today=TODAY)
    assert result.source == "fallback" and "Invalid answer" in result.error


def test_unreachable_model_falls_back_and_flags_model_down(monkeypatch):
    def fake(*args, **kwargs):
        raise httpx.ConnectError("down")

    patch_model(monkeypatch, fake)
    result = run_section_checklist("experience", [JOB], VERDICTS, [PYTHON], today=TODAY)
    assert result.source == "fallback" and result.model_down


# ---------- whole pipeline ----------
PROFILE = {
    "name": "Ayesha Khan",
    "experience": [
        {
            "title": "Engineer",
            "organization": "Acme",
            "start": "Mar 2022",
            "end": "Aug 2026",
            "description": "Wrote Python services.",
        }
    ],
    "skills": ["Python"],
}


def test_checklist_pipeline_end_to_end(monkeypatch):
    def fake(prompt, **kwargs):
        if "Section: work experience" in prompt:
            return answer(python_proficiency=levels(2, 3, 4, 5, cited=("exp-0",)))
        return answer(python_proficiency=levels(cited=()))

    patch_model(monkeypatch, fake)
    result = assess_profile(PROFILE, [PYTHON], mode="checklist", today=TODAY)
    outcome = result.aggregate.outcomes[0]
    assert outcome.level == 5 and outcome.features is None
    assert result.aggregate.fit_adjusted == 100.0


def test_hybrid_pipeline_moves_a_low_checklist_level_one_step(monkeypatch):
    # The model shows only level 2, but the job is 54 months long and mentions Python:
    # the features say 4, two levels away, so the level moves one step to 3.
    patch_model(monkeypatch, lambda p, **k: answer(python_proficiency=levels(2)))
    result = assess_profile(PROFILE, [PYTHON], mode="hybrid", today=TODAY)
    outcome = result.aggregate.outcomes[0]
    assert outcome.level == 3
    assert outcome.features["months"] == 54
    assert any(n.startswith("hybrid: checklist level 2 moved to 3") for n in outcome.notes)


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError):
        assess_profile(PROFILE, [PYTHON], mode="magic")


def test_aggregate_still_caps_a_checklist_level_backed_only_by_contradicted_claims():
    section = SectionResult("experience", "llm", [DimResult("python_proficiency", 5, ["exp-0"])])
    out = aggregate([PYTHON], [section], {"exp-0": Evidence("contradicted", 0.8)})
    assert out.outcomes[0].level == 2


# ---------- dimensions whose name matches no known vocabulary ----------
LANGUAGES = dim("languages", "Programming languages")


def test_unknown_vocabulary_dimension_is_always_asked_and_relevance_comes_from_citations(
    monkeypatch,
):
    prompts = []

    def fake(prompt, **kwargs):
        prompts.append(prompt)
        return answer(languages=levels(2, 3, cited=("exp-1",)))

    patch_model(monkeypatch, fake)
    result = run_section_checklist("experience", [JOB, OTHER], VERDICTS, [LANGUAGES], today=TODAY)
    assert len(prompts) == 1
    assert result.results[0].level == 3 and result.results[0].cited_claims == ["exp-1"]


def test_unknown_vocabulary_dimension_is_null_when_the_model_cites_nothing(monkeypatch):
    patch_model(monkeypatch, lambda *a, **k: answer(languages=levels()))
    result = run_section_checklist("experience", [JOB], VERDICTS, [LANGUAGES], today=TODAY)
    assert result.results[0].level is None


def test_unknown_vocabulary_dimension_ignores_ids_that_do_not_exist(monkeypatch):
    patch_model(monkeypatch, lambda *a, **k: answer(languages=levels(2, cited=("nope",))))
    result = run_section_checklist("experience", [JOB], VERDICTS, [LANGUAGES], today=TODAY)
    assert result.results[0].level is None


# ---------- batching ----------
def test_batches_split_dimensions_for_separate_calls():
    dims = [{"key": k} for k in "abcde"]
    assert [[d["key"] for d in b] for b in batches(dims, 2)] == [["a", "b"], ["c", "d"], ["e"]]
    assert [len(b) for b in batches(dims, 0)] == [5]  # 0: the whole section in one call
    assert [len(b) for b in batches(dims, 9)] == [5]


def test_each_batch_is_its_own_model_call(monkeypatch):
    monkeypatch.setattr(checklist.settings, "checklist_batch_size", 1)
    seen = []

    def fake(prompt, **kwargs):
        seen.append(prompt)
        key = "python_proficiency" if "python_proficiency" in prompt else "docker_experience"
        return answer(**{key: levels(2)})

    patch_model(monkeypatch, fake)
    job = claim("exp-0", "Used Python and Docker daily.")
    result = run_section_checklist("experience", [job], {"exp-0": "supported"}, [PYTHON, DOCKER])
    assert len(seen) == 2
    assert [r.level for r in result.results] == [2, 2]


def test_the_whole_section_can_go_in_one_call(monkeypatch):
    monkeypatch.setattr(checklist.settings, "checklist_batch_size", 0)
    seen = []

    def fake(prompt, **kwargs):
        seen.append(prompt)
        return answer(python_proficiency=levels(2, 3), docker_experience=levels(2))

    patch_model(monkeypatch, fake)
    job = claim("exp-0", "Used Python and Docker daily.")
    result = run_section_checklist("experience", [job], {"exp-0": "supported"}, [PYTHON, DOCKER])
    assert len(seen) == 1
    assert [r.level for r in result.results] == [3, 2]


def test_a_failed_batch_sends_the_whole_section_to_the_fallback(monkeypatch):
    monkeypatch.setattr(checklist.settings, "checklist_batch_size", 1)
    replies = iter([answer(python_proficiency=levels(2)), "{}", "{}"])
    patch_model(monkeypatch, lambda *a, **k: next(replies))
    job = claim("exp-0", "Used Python and Docker daily.")
    result = run_section_checklist("experience", [job], {"exp-0": "supported"}, [PYTHON, DOCKER])
    assert result.source == "fallback" and "Invalid answer" in result.error


def test_a_failed_batch_is_asked_again_one_dimension_at_a_time(monkeypatch):
    monkeypatch.setattr(checklist.settings, "checklist_batch_size", 2)
    prompts = []

    def fake(prompt, **kwargs):
        prompts.append(prompt)
        both = "python_proficiency" in prompt and "docker_experience" in prompt
        if both:
            raise httpx.HTTPStatusError(
                "500", request=httpx.Request("POST", "http://x"), response=httpx.Response(500)
            )
        key = "python_proficiency" if "python_proficiency" in prompt else "docker_experience"
        return answer(**{key: levels(2, 3)})

    patch_model(monkeypatch, fake)
    job = claim("exp-0", "Used Python and Docker daily.")
    result = run_section_checklist("experience", [job], {"exp-0": "supported"}, [PYTHON, DOCKER])
    assert result.source == "llm" and [r.level for r in result.results] == [3, 3]
    assert len(prompts) == 3 and any("one dimension at a time" in n for n in result.notes)
