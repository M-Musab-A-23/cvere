"""Tests for the evaluation harness (evaluation/m4): metrics, the labelled set and the scorer."""

import json

import pytest

from agents.assessment.aggregate import DimensionOutcome, fit_adjusted
from evaluation.m4 import make_labelled_set as labelled
from evaluation.m4 import metrics as m
from evaluation.m4 import run_eval


# ---------- metrics on tiny known examples ----------
def test_exact_and_within_one_treat_null_as_its_own_class():
    assert m.exact(3, 3) and not m.exact(3, 4) and m.exact(None, None) and not m.exact(None, 1)
    assert m.within_one(3, 4) and m.within_one(5, 4) and not m.within_one(2, 4)
    assert m.within_one(None, None)
    assert not m.within_one(None, 1) and not m.within_one(1, None)


def test_accuracy_over_pairs():
    pairs = [(3, 3), (3, 4), (1, 4), (None, None)]
    assert m.accuracy(pairs) == 0.5
    assert m.accuracy(pairs, m.within_one) == 0.75
    assert m.accuracy([]) is None


def test_null_precision_and_recall():
    pairs = [(None, None), (None, 2), (3, None), (4, 4)]
    # predicted null twice, one right; truly null twice, one found
    assert m.null_precision_recall(pairs) == (0.5, 0.5)
    assert m.null_precision_recall([(3, 3)]) == (None, None)


def test_level_spread_ignores_null():
    assert m.level_spread([3, 3, 3, None]) == 0.0
    assert m.level_spread([1, 5]) == 2.0
    assert m.level_spread([None]) is None


def test_kendall_tau_on_a_known_example():
    assert m.kendall_tau([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert m.kendall_tau([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    # one swapped pair out of six: (5 concordant - 1 discordant) / 6
    assert m.kendall_tau([1, 3, 2, 4], [1, 2, 3, 4]) == pytest.approx(4 / 6)
    assert m.kendall_tau([1, 1, 1], [1, 2, 3]) is None  # constant prediction


def test_kendall_tau_b_with_ties():
    # one pair tied in a, two concordant: 2 / sqrt((2 + 1) * (2 + 0))
    assert m.kendall_tau([1, 1, 2], [1, 2, 3]) == pytest.approx(2 / 6**0.5)


def test_pairwise_accuracy_counts_ties_as_half():
    truth = [4, 3, 2, 1]
    assert m.pairwise_accuracy([4, 3, 2, 1], truth) == 1.0
    assert m.pairwise_accuracy([1, 2, 3, 4], truth) == 0.0
    assert m.pairwise_accuracy([4, 3, 1, 2], truth) == pytest.approx(5 / 6)
    assert m.pairwise_accuracy([1, 1, 1, 1], truth) == 0.5
    assert m.pairwise_accuracy([1, 2], [5, 5]) is None  # nothing to order


def test_rank_of_gives_ties_the_better_rank():
    scores = {"a": 9, "b": 7, "c": 7, "d": 1}
    assert [m.rank_of(scores, k) for k in "abcd"] == [1, 2, 2, 4]


def test_summarise_and_targets():
    labels = {
        "a": {"levels": {"x": 5, "y": None}, "intended_rank": 1},
        "b": {"levels": {"x": 3, "y": 2}, "intended_rank": 2},
        "c": {"levels": {"x": 1, "y": None}, "intended_rank": 3},
    }
    predictions = {"a": {"x": 5, "y": None}, "b": {"x": 4, "y": 2}, "c": {"x": 2, "y": 1}}
    out = m.summarise(
        predictions,
        labels,
        ["x", "y"],
        fit={"a": 5, "b": 3, "c": 1.5},
        fit_adjusted={"a": 50, "b": 70, "c": 30},
        modest_slug="b",
    )
    assert out["per_dimension"]["x"]["exact"] == pytest.approx(1 / 3)
    assert out["per_dimension"]["x"]["within_1"] == 1.0
    assert out["per_dimension"]["y"]["null_recall"] == 0.5
    assert out["pairwise_fit"] == 1.0
    assert out["pairwise_fit_adjusted"] == pytest.approx(2 / 3)
    assert out["modest_rank"] == 1
    met = m.targets_met(out)
    assert met["within1_macro"] is True and met["pairwise_fit_adjusted"] is False
    assert met["modest_in_top_4"] is True


# ---------- fit_adjusted ----------
def outcome(weight, level):
    return DimensionOutcome("k", "K", weight, False, level, None)


def test_fit_adjusted_counts_unscored_dimensions_as_zero():
    assert fit_adjusted([outcome(0.5, 5), outcome(0.5, 5)]) == 100.0
    assert fit_adjusted([outcome(0.5, 5), outcome(0.5, None)]) == 50.0
    assert fit_adjusted([outcome(0.25, 4), outcome(0.75, 2)]) == 50.0  # (1 + 1.5) / 5
    assert fit_adjusted([outcome(1.0, None)]) == 0.0
    assert fit_adjusted([]) == 0.0


# ---------- labelled set ----------
def test_every_label_follows_from_the_cv_facts():
    labelled.check(labelled.CVS)


def test_set_composition_and_distinct_ranking():
    groups = [cv.group for cv in labelled.CVS]
    assert len(groups) == 12
    expected = {
        "strong": 2,
        "medium": 3,
        "career_changer": 2,
        "weak": 2,
        "contradiction": 1,
        "sparse": 1,
        "modest_strong": 1,
    }
    assert {g: groups.count(g) for g in set(groups)} == expected
    rubric = json.loads(labelled.RUBRIC.read_text(encoding="utf-8"))
    weights = {d["key"]: d["weight"] for d in rubric["dimensions"]}
    ranking = labelled.intended_ranking(labelled.CVS, weights)
    assert len(set(ranking)) == 12
    assert ranking.index(run_eval.MODEST_SLUG) < 4  # the modest strong candidate belongs near top


def test_each_dimension_has_a_spread_of_levels_and_most_have_a_null():
    with_null = 0
    for dim in labelled.DIMS:
        seen = {cv.labels[dim] for cv in labelled.CVS}
        assert {1, 2, 3, 4, 5} <= seen, dim
        with_null += None in seen
    assert with_null >= 6


def test_generator_writes_pdfs_labels_and_rubric(tmp_path):
    labelled.build(tmp_path)
    assert len(list(tmp_path.glob("*.pdf"))) == 12
    labels = json.loads((tmp_path / "labels.json").read_text(encoding="utf-8"))
    assert sorted(v["intended_rank"] for v in labels.values()) == list(range(1, 13))
    assert (tmp_path / "rubric_backend.json").is_file()
    from agents.parsing.extract import extract_text_and_links

    text, _ = extract_text_and_links(str(tmp_path / "aisha_rahman.pdf"))
    assert "Ledgerly Payments" in text and "Mar 2022 - Aug 2026" in text


def test_fixture_rubric_is_valid():
    from agents.rubric.schema import RubricDraft

    rubric = json.loads(run_eval.FIXTURE_RUBRIC.read_text(encoding="utf-8"))
    draft = RubricDraft.model_validate({"dimensions": rubric["dimensions"]})
    assert [d.key for d in draft.dimensions] == labelled.DIMS


# ---------- scoring a run ----------
def test_score_ranks_failures_last_and_reports_time(tmp_path):
    labels = {
        "a": {"name": "A", "levels": {"x": 4}, "intended_rank": 1},
        "b": {"name": "B", "levels": {"x": 2}, "intended_rank": 2},
    }
    records = [
        {
            "slug": "a",
            "error": None,
            "levels": {"x": 4},
            "overall_fit": 4.0,
            "fit_adjusted": 80.0,
            "seconds": 10.0,
            "model_calls": 5,
            "cache_hits": 2,
        },
        {
            "slug": "b",
            "error": "boom",
            "seconds": 2.0,
            "model_calls": 1,
            "cache_hits": 0,
        },
    ]
    out = run_eval.score(records, labels, ["x"])
    assert out["failed"] == ["b"]
    assert out["mean_seconds"] == 6.0 and out["total_seconds"] == 12.0
    assert out["model_calls"] == 6 and out["cache_hits"] == 2
    assert out["pairwise_fit_adjusted"] == 1.0
    md = run_eval.render_markdown(
        {"name": "r", "mode": "hybrid", "model": "m", "cache": True}, out, labels, records
    )
    assert "Failed CVs: b" in md and "| x |" in md


# ---------- comparing runs ----------
def fake_run(root, name, mode, levels, batch_size=None):
    run = root / name
    run.mkdir()
    claims = [
        {
            "id": "exp-0",
            "kind": "experience",
            "section": "experience",
            "text": "Worked as Engineer at Acme. Described work: Python services.",
            "source": "cv",
            "refs": [],
            "meta": {},
        }
    ]
    record = {
        "slug": "a",
        "error": None,
        "levels": {"python_proficiency": levels},
        "claims": claims,
        "outcomes": [
            {
                "dimension_key": "python_proficiency",
                "notes": [f"{mode}: checklist: x"],
                "level": levels,
            }
        ],
    }
    (run / "a.json").write_text(json.dumps(record), encoding="utf-8")
    metrics = {
        "run": {"mode": mode, "model": "m", "batch_size": batch_size},
        "targets_met": {k: True for k in run_eval.m.TARGETS} | {"modest_in_top_4": False},
        "pairwise_fit_adjusted": 0.9,
        "mean_seconds": 10.0,
        "model_calls": 4,
    }
    (run / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")


def test_compare_lists_every_run_and_an_example_where_modes_disagree(tmp_path):
    from evaluation.m4 import compare

    fake_run(tmp_path, "one", "holistic", 3)
    fake_run(tmp_path, "two", "checklist", 5, batch_size=0)
    data = tmp_path / "data"
    data.mkdir()
    rubric = json.loads(run_eval.FIXTURE_RUBRIC.read_text(encoding="utf-8"))
    (data / "rubric_backend.json").write_text(json.dumps(rubric), encoding="utf-8")
    labels = {"a": {"name": "Alex", "levels": {"python_proficiency": 5}, "intended_rank": 1}}
    (data / "labels.json").write_text(json.dumps(labels), encoding="utf-8")

    out = tmp_path / "cmp.md"
    compare.main(
        [str(tmp_path / "one"), str(tmp_path / "two"), "--out", str(out), "--data", str(data)]
    )
    text = out.read_text(encoding="utf-8")
    assert "| one | holistic | m |" in text
    assert "| two | checklist (whole section per call) | m |" in text
    assert "Example 1: Alex, Python proficiency" in text
    assert "Intended level: **5**" in text and "Python services" in text
    assert "| one | 3 |" in text and "| two | 5 |" in text
