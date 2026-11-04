import json
import threading
import time

import httpx

from agents.assessment import agents
from agents.assessment.agents import DimResult, SectionResult, relevant_dimensions, run_section
from agents.assessment.aggregate import Evidence, aggregate
from agents.assessment.assess import assess_profile
from agents.assessment.claims import Claim
from agents.assessment.fallback import fallback_dimension, key_terms
from backend.app import llm


def dim(key, name=None, weight=0.25, must_have=False, sources=("cv",)):
    return {
        "key": key,
        "name": name or key.replace("_", " ").title(),
        "description": f"About {key}.",
        "weight": weight,
        "must_have": must_have,
        "evidence_sources": list(sources),
        "anchors": [{"level": n, "description": f"Level {n} of {key}."} for n in range(1, 6)],
    }


def claim(cid, text="x", section="experience", kind="experience"):
    return Claim(id=cid, kind=kind, section=section, text=text)


CLAIMS = [claim("exp-0", "Built APIs with FastAPI."), claim("exp-1", "Worked at a shop.")]
VERDICTS = {"exp-0": "supported", "exp-1": "unverifiable"}
DIMS = [dim("api_development"), dim("databases")]


def reply(*items):
    return json.dumps({"dimensions": list(items)})


def item(key, level, cited, rationale="Clear work."):
    return {"dimension_key": key, "level": level, "cited_claims": cited, "rationale": rationale}


def patch_model(monkeypatch, fake):
    monkeypatch.setattr(agents.llm, "generate_json", fake)


# ---------- dimension relevance ----------
def test_dimensions_are_matched_to_sections_by_evidence_source():
    dims = [
        dim("a", sources=["cv"]),
        dim("b", sources=["code_repos"]),
        dim("c", sources=["certifications"]),
        dim("d", sources=["interview"]),
        dim("e", sources=["links", "publications"]),
    ]

    def keys(section):
        return [d["key"] for d in relevant_dimensions(section, dims)]

    assert keys("education") == ["a"] and keys("skills") == ["a"]
    assert keys("projects") == ["a", "b", "e"]
    assert keys("credentials") == ["a", "b", "c", "e"]


def test_no_call_without_claims_or_relevant_dimensions(monkeypatch):
    patch_model(monkeypatch, lambda *a, **k: 1 / 0)
    assert run_section("experience", [], {}, DIMS) is None
    assert run_section("experience", CLAIMS, VERDICTS, [dim("x", sources=["interview"])]) is None


# ---------- citation validation ----------
def test_valid_answer_is_kept(monkeypatch):
    patch_model(monkeypatch, lambda *a, **k: reply(item("api_development", 4, ["exp-0"])))
    result = run_section("experience", CLAIMS, VERDICTS, DIMS)
    assert result.source == "llm"
    by_key = {r.dimension_key: r for r in result.results}
    assert by_key["api_development"].level == 4
    assert by_key["api_development"].cited_claims == ["exp-0"]
    assert by_key["databases"].level is None  # not returned


def test_unknown_dimensions_and_claim_ids_are_dropped(monkeypatch):
    answer = reply(
        item("api_development", 4, ["exp-0", "exp-99"]),
        item("invented", 5, ["exp-0"]),
    )
    patch_model(monkeypatch, lambda *a, **k: answer)
    result = run_section("experience", CLAIMS, VERDICTS, DIMS)
    assert [r.dimension_key for r in result.results] == ["api_development", "databases"]
    first = result.results[0]
    assert first.cited_claims == ["exp-0"] and first.level == 4
    assert any("exp-99" in n for n in first.notes)
    assert any("invented" in n for n in result.notes)


def test_a_level_without_remaining_citations_becomes_null(monkeypatch):
    answer = reply(item("api_development", 5, ["nope"]), item("databases", 3, []))
    patch_model(monkeypatch, lambda *a, **k: answer)
    result = run_section("experience", CLAIMS, VERDICTS, DIMS)
    for r in result.results:
        assert r.level is None and "no cited evidence" in r.notes


def test_rationale_is_trimmed_and_flagged_for_protected_or_prestige_wording(monkeypatch):
    text = "A strong female candidate. From a prestigious university. A third sentence."
    patch_model(monkeypatch, lambda *a, **k: reply(item("api_development", 3, ["exp-0"], text)))
    result = run_section("experience", CLAIMS, VERDICTS, DIMS)
    first = result.results[0]
    assert first.rationale.endswith("university.") and "third" not in first.rationale
    assert any("protected" in n for n in first.notes)
    assert any("prestige" in n for n in first.notes)
    assert {f["type"] for f in result.flags} == {"rationale_flagged"}


def test_invalid_answer_is_retried_with_errors_then_used(monkeypatch):
    prompts = []

    def fake(prompt, **kwargs):
        prompts.append(prompt)
        assert kwargs["temperature"] == 0.1 and kwargs["timeout"] == 600
        if len(prompts) == 1:
            return reply(item("api_development", 9, ["exp-0"]))  # level out of range
        return reply(item("api_development", 3, ["exp-0"]))

    patch_model(monkeypatch, fake)
    result = run_section("experience", CLAIMS, VERDICTS, DIMS)
    assert result.source == "llm" and result.results[0].level == 3
    assert len(prompts) == 2 and "previous answer was invalid" in prompts[1]


def test_two_bad_answers_fall_back(monkeypatch):
    calls = []
    patch_model(monkeypatch, lambda *a, **k: calls.append(1) or "{not json")
    result = run_section("experience", CLAIMS, VERDICTS, [dim("fastapi")])
    assert len(calls) == 2
    assert result.source == "fallback" and result.results[0].source == "fallback"


def test_prompt_carries_blinded_text_and_verdicts_only(monkeypatch):
    seen = {}
    patch_model(monkeypatch, lambda p, **k: seen.update(prompt=p, **k) or reply())
    run_section("experience", CLAIMS, VERDICTS, DIMS)
    assert '"verdict": "unverifiable"' in seen["prompt"]
    assert "Level 3 of api_development" in seen["prompt"]
    assert "prestige" in seen["system"]


# ---------- fallback ----------
def test_fallback_levels_follow_the_matching_claims():
    d = dim("fastapi", "FastAPI development")
    assert key_terms(d) == ["fastapi"]
    assert fallback_dimension(d, CLAIMS, VERDICTS)["level"] == 3
    only_unverifiable = {"exp-0": "unverifiable", "exp-1": "unverifiable"}
    got = fallback_dimension(d, CLAIMS, only_unverifiable)
    assert got["level"] == 2 and got["cited_claims"] == ["exp-0"]
    none = fallback_dimension(dim("rust"), CLAIMS, VERDICTS)
    assert none["level"] is None and none["cited_claims"] == []
    contradicted = {"exp-0": "contradicted", "exp-1": "unverifiable"}
    assert fallback_dimension(d, CLAIMS, contradicted)["level"] is None


def test_connection_failure_falls_back_and_skips_the_model_afterwards(monkeypatch):
    calls = []

    def down(*a, **k):
        calls.append(1)
        raise httpx.ConnectError("refused")

    patch_model(monkeypatch, down)
    first = run_section("experience", CLAIMS, VERDICTS, DIMS)
    assert first.source == "fallback" and first.model_down and len(calls) == 1
    second = run_section(
        "skills",
        [claim("skill-a", section="skills")],
        {"skill-a": "supported"},
        DIMS,
        model_down=True,
    )
    assert second.source == "fallback" and len(calls) == 1


def test_timeout_falls_back_without_retry_or_marking_server_down(monkeypatch):
    def slow(*a, **k):
        raise httpx.ReadTimeout("slow")

    patch_model(monkeypatch, slow)
    result = run_section("experience", CLAIMS, VERDICTS, DIMS)
    assert result.source == "fallback" and not result.model_down


# ---------- the model lock ----------
def test_model_calls_are_serialised_by_a_global_lock(monkeypatch):
    active, peak = [0], [0]
    guard = threading.Lock()

    class Response:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"response": "{}"}

    def post(*a, **k):
        with guard:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        with guard:
            active[0] -= 1
        return Response()

    monkeypatch.setattr(llm.httpx, "post", post)
    threads = [threading.Thread(target=llm.generate_json, args=("p",)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak[0] == 1


# ---------- aggregation ----------
def sec(name, *results, source="llm"):
    return SectionResult(name, source, list(results))


def res(key, level, cited, source="llm", rationale="Because."):
    return DimResult(key, level, cited, rationale, source)


EVIDENCE = {
    "s": Evidence("supported", 0.8),
    "p": Evidence("partly_supported", 0.5),
    "u": Evidence("unverifiable", 0.3),
    "c": Evidence("contradicted", 0.8),
}


def agg(dimensions, sections, evidence=None):
    return aggregate(dimensions, sections, EVIDENCE if evidence is None else evidence)


def only(result):
    return result.outcomes[0]


def test_level_is_the_highest_backed_by_a_non_contradicted_claim():
    sections = [
        sec("experience", res("a", 3, ["s"])),
        sec("projects", res("a", 4, ["p"])),
        sec("skills", res("a", 5, ["c"])),  # contradicted only: capped, below the others
    ]
    outcome = only(agg([dim("a")], sections))
    assert outcome.level == 4
    assert outcome.cited_claims == ["s", "p", "c"]
    assert set(outcome.rationales) == {"experience", "projects", "skills"}


def test_only_contradicted_support_is_capped_at_2_with_a_note():
    outcome = only(agg([dim("a")], [sec("experience", res("a", 5, ["c"]))]))
    assert outcome.level == 2 and "backed only by contradicted claims" in outcome.notes
    low = only(agg([dim("a")], [sec("experience", res("a", 1, ["c"]))]))
    assert low.level == 1


def test_no_level_means_null_not_one():
    outcome = only(agg([dim("a")], [sec("experience", res("a", None, []))]))
    assert outcome.level is None and outcome.confidence is None
    assert only(agg([dim("a")], [])).level is None


def test_a_level_whose_citations_are_unknown_is_not_scored():
    assert only(agg([dim("a")], [sec("experience", res("a", 4, ["ghost"]))])).level is None


def test_confidence_is_mean_of_cited_claims_and_penalised_when_all_unverifiable():
    mixed = only(agg([dim("a")], [sec("e", res("a", 3, ["s", "p"]))]))
    assert mixed.confidence == 0.65
    unverifiable = only(agg([dim("a")], [sec("e", res("a", 3, ["u"]))]))
    assert unverifiable.confidence == 0.1  # 0.3 - 0.2, floor 0.1
    floor = only(
        agg([dim("a")], [sec("e", res("a", 3, ["u"]))], {"u": Evidence("unverifiable", 0.2)})
    )
    assert floor.confidence == 0.1


def test_fallback_results_are_marked_and_capped_at_point_four():
    outcome = only(agg([dim("a")], [sec("e", res("a", 3, ["s"], "fallback"), source="fallback")]))
    assert outcome.source == "fallback" and outcome.confidence == 0.4
    mixed = only(
        agg(
            [dim("a")],
            [sec("e", res("a", 3, ["s"], "fallback")), sec("p", res("a", 2, ["s"], "llm"))],
        )
    )
    assert mixed.source == "llm" and mixed.confidence == 0.8


def test_must_have_gap_flags_null_and_level_one_only():
    dims = [dim(k, must_have=True, weight=0.25) for k in ("a", "b", "c")] + [dim("d")]
    sections = [
        sec("e", res("a", None, []), res("b", 1, ["s"]), res("c", 2, ["s"]), res("d", 1, ["s"]))
    ]
    result = agg(dims, sections)
    gaps = [f for f in result.flags if f["type"] == "must_have_gap"]
    assert {f["dimension_key"] for f in gaps} == {"a", "b"}
    assert "not a rejection" in gaps[0]["detail"]


def test_contradicted_claims_are_flagged():
    result = agg([dim("a")], [])
    assert [f for f in result.flags if f["type"] == "contradicted_claim"] == [
        {
            "type": "contradicted_claim",
            "claim_id": "c",
            "detail": "The CV contradicts itself on this entry.",
        }
    ]


def test_unconfirmed_ownership_is_flagged_apart_from_contradictions_and_changes_no_level():
    sections = [sec("e", res("a", 3, ["c"]))]
    plain = agg([dim("a")], sections, {"c": Evidence("unverifiable", 0.3)})
    owned = agg(
        [dim("a")], sections, {"c": Evidence("unverifiable", 0.3, flags=["ownership_check"])}
    )
    kinds = [f["type"] for f in owned.flags]
    assert "ownership_check" in kinds and "contradicted_claim" not in kinds
    flag = next(f for f in owned.flags if f["type"] == "ownership_check")
    assert flag["claim_id"] == "c" and "Check with candidate" in flag["detail"]
    assert [(o.level, o.confidence) for o in owned.outcomes] == [
        (o.level, o.confidence) for o in plain.outcomes
    ]
    assert not [f for f in plain.flags if f["type"] == "ownership_check"]
    supported = agg(
        [dim("a")], sections, {"c": Evidence("supported", 0.9, flags=["ownership_check"])}
    )
    assert not [f for f in supported.flags if f["type"] == "ownership_check"]


def test_overall_fit_renormalises_over_scored_dimensions_and_reports_coverage():
    dims = [dim("a", weight=0.5), dim("b", weight=0.3), dim("c", weight=0.2)]
    sections = [sec("e", res("a", 4, ["s"]), res("b", 2, ["s"]), res("c", None, []))]
    result = agg(dims, sections)
    assert result.overall_fit == round((0.5 * 4 + 0.3 * 2) / 0.8, 3)
    assert result.coverage == 0.8
    empty = agg(dims, [])
    assert empty.overall_fit is None and empty.coverage == 0


# ---------- whole pipeline with the model mocked ----------
PROFILE = {
    "name": "Ayesha Khan",
    "experience": [
        {
            "title": "Dev",
            "start": "2022",
            "end": "2024",
            "description": "Ayesha Khan built FastAPI services.",
        }
    ],
    "skills": ["FastAPI"],
}


def test_pipeline_blinds_prompts_and_scores(monkeypatch):
    prompts = []

    def fake(prompt, **kwargs):
        prompts.append(prompt)
        return reply(item("api_development", 4, ["exp-0"]))

    patch_model(monkeypatch, fake)
    result = assess_profile(PROFILE, [dim("api_development")], account_name="Ayesha Khan")
    assert prompts and all("Ayesha" not in p and "Khan" not in p for p in prompts)
    assert any("the candidate built FastAPI" in p for p in prompts)
    assert only(result.aggregate).level == 4
    assert result.corroboration["skill-fastapi"].verdict == "supported"


def test_pipeline_survives_an_unreachable_model():
    result = assess_profile(PROFILE, [dim("fastapi", "FastAPI")], account_name="Ayesha Khan")
    outcome = only(result.aggregate)
    assert outcome.source == "fallback" and outcome.level == 3 and outcome.confidence <= 0.4
