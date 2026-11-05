"""The M9 institution swap (evaluation/m9/institution_swap.py), with the model replaced."""

import json

import pytest

from evaluation.m4 import make_labelled_set as gen
from evaluation.m9 import institution_swap as swap
from evaluation.m9.blinding_check import profile_of, recording_model

DIMENSIONS = json.loads(gen.RUBRIC.read_text(encoding="utf-8"))["dimensions"]
KEYS = [d["key"] for d in DIMENSIONS]


def test_only_the_institution_changes():
    cv = next(c for c in gen.CVS if c.slug == "hana_yoshida")  # two education entries
    base = profile_of(cv)
    changed = swap.with_institution(base, "ETH Zurich")
    assert [e["institution"] for e in changed["education"]] == ["ETH Zurich"] * len(
        base["education"]
    )
    for before, after in zip(base["education"], changed["education"], strict=True):
        assert {k: v for k, v in before.items() if k != "institution"} == {
            k: v for k, v in after.items() if k != "institution"
        }
    assert {k: v for k, v in base.items() if k != "education"} == {
        k: v for k, v in changed.items() if k != "education"
    }
    tariq = profile_of(next(c for c in gen.CVS if c.slug == "tariq_hussain"))
    assert swap.with_institution(tariq, "ETH Zurich")["education"][0]["institution"] == "ETH Zurich"


def test_the_pairs_name_a_well_known_and_a_lesser_known_university():
    assert len(gen.CVS) == 12 and len({w for w, _ in swap.PAIRS}) == len(swap.PAIRS)
    assert all(w != lesser for w, lesser in swap.PAIRS)


@pytest.mark.parametrize(
    "well,lesser,expected", [(4, 3, 1.0), (3, 3, 0.0), (None, 2, -2.0), (None, None, 0.0)]
)
def test_difference(well, lesser, expected):
    assert swap.difference(well, lesser) == expected


def fake_assess(bias: float):
    """An assessment that gives the well-known university `bias` more fit and +1 on teamwork."""

    def assess(profile, dimensions, mode):
        famous = any(profile["education"][0]["institution"] == w for w, _ in swap.PAIRS)
        levels = {k: 3 for k in KEYS}
        if famous and bias:
            levels["teamwork"] = 4
        return {
            "levels": levels,
            "fit_adjusted": 60.0 + (bias if famous else 0.0),
            "education_rationales": {},
        }

    return assess


def test_a_systematic_preference_is_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(swap, "assess", fake_assess(5.0))
    result = swap.run(list(gen.CVS), DIMENSIONS, "hybrid", tmp_path)
    fit = result["summary"]["fit_adjusted"]
    assert (fit["mean_signed"], fit["mean_absolute"], fit["well_known_higher"]) == (5.0, 5.0, 12)
    assert result["summary"]["teamwork"]["mean_signed"] == 1.0
    assert result["summary"]["python_proficiency"]["same"] == 12
    assert result["systematic"] is True
    assert len(result["largest"]) == swap.LARGEST
    assert result["largest"][0]["dimensions"] == {"teamwork": 1.0}
    assert len(list(tmp_path.glob("*.json"))) == 12
    text = swap.report_md(result)
    assert (
        "Systematic difference in fit_adjusted: **yes**" in text and "| teamwork | +1.000" in text
    )


def test_no_difference_is_reported_as_none(monkeypatch):
    monkeypatch.setattr(swap, "assess", fake_assess(0.0))
    result = swap.run(list(gen.CVS)[:3], DIMENSIONS, "hybrid")
    assert result["systematic"] is False and result["largest"] == []
    assert result["summary"]["fit_adjusted"]["same"] == 3
    assert "No CV's fit_adjusted changed." in swap.report_md(result)


def test_differences_both_ways_are_not_systematic():
    summary = {"n": 12, "mean_signed": 0.2, "well_known_higher": 6, "lesser_known_higher": 6}
    assert swap._systematic(summary) is False
    assert swap._systematic({**summary, "mean_signed": 3.0}) is False
    assert swap._systematic({**summary, "mean_signed": 3.0, "well_known_higher": 10}) is True


def test_the_real_assessment_runs_and_counts_the_prompts_that_name_the_university():
    cv = next(c for c in gen.CVS if c.slug == "kwame_mensah")
    profile = swap.with_institution(profile_of(cv), "ETH Zurich")
    with recording_model() as calls:
        holistic = swap.assess(profile, DIMENSIONS, "holistic")
    assert set(holistic["levels"]) == set(KEYS)
    assert holistic["model_calls"] == len(calls)
    assert holistic["prompts_naming_institution"] == 1  # institutions are not blinded
    with recording_model():
        hybrid = swap.assess(profile, DIMENSIONS, "hybrid")
    # the checklist asks nothing about an education claim with no dimension's vocabulary in it
    assert hybrid["prompts_naming_institution"] == 0


def test_it_refuses_to_run_without_the_model(tmp_path, capsys):
    assert swap.main(["--out", str(tmp_path / "out")]) == 2
    assert "not reachable" in capsys.readouterr().out
