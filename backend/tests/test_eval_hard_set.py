"""The harder labelled set (evaluation/m4/hard_set.py) and the --set option of the runners.

The first set was labelled from keyword facts, so keyword overlap followed quality. The hard set
is built so that it does not; the Spearman test below is the proof, and it also guards against a
later edit that makes the set keyword-friendly again."""

import json
from collections import Counter
from pathlib import Path

import pytest

from evaluation.baselines import common, run_baseline
from evaluation.baselines.b0_lexical import LexicalBaseline
from evaluation.baselines.tfidf import tokenize
from evaluation.m4 import make_labelled_set as gen
from evaluation.m4 import run_eval
from evaluation.m4.hard_set import HARD_CVS

EXPECTED_GROUPS = {
    "keyword_stuffed": 3,
    "synonym_strong": 3,
    "modest_short": 2,
    "contradicted": 2,
    "career_changer": 2,
    "paraphrase_weak": 2,
    "well_rounded": 2,
}


@pytest.fixture(scope="module")
def hard(tmp_path_factory):
    out = tmp_path_factory.mktemp("hard")
    gen.build(out, "hard")
    return out


def ranks(values: list[float]) -> list[float]:
    """Ranks 1..n, ties get the mean of their positions."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            result[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return result


def spearman(a: list[float], b: list[float]) -> float:
    ra, rb = ranks(a), ranks(b)
    mean_a, mean_b = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - mean_a) * (y - mean_b) for x, y in zip(ra, rb, strict=True))
    var_a = sum((x - mean_a) ** 2 for x in ra)
    var_b = sum((y - mean_b) ** 2 for y in rb)
    return cov / (var_a * var_b) ** 0.5


def test_spearman_on_known_examples():
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert spearman([1, 2, 3, 4], [2, 1, 4, 3]) == pytest.approx(0.6)
    assert ranks([5, 5, 1]) == [2.5, 2.5, 1]


def test_the_set_has_the_designed_groups_and_one_cv_each():
    assert len(HARD_CVS) == 16
    assert Counter(cv.group for cv in HARD_CVS) == EXPECTED_GROUPS
    assert len({cv.slug for cv in HARD_CVS}) == 16
    assert not {cv.slug for cv in HARD_CVS} & {cv.slug for cv in gen.CVS}


def test_every_label_is_justified_in_writing():
    for cv in HARD_CVS:
        assert set(cv.labels) == set(gen.DIMS) == set(cv.why), cv.slug
        assert all(v is None or 1 <= v <= 5 for v in cv.labels.values()), cv.slug
        assert all(len(text.split()) >= 4 for text in cv.why.values()), cv.slug


def test_the_labels_file_carries_the_justifications_and_distinct_ranks(hard):
    labels = json.loads((hard / "labels.json").read_text(encoding="utf-8"))
    assert sorted(item["intended_rank"] for item in labels.values()) == list(range(1, 17))
    for slug, item in labels.items():
        assert set(item["justification"]) == set(gen.DIMS), slug
        assert (hard / f"{slug}.pdf").is_file()
    assert (hard / "rubric_backend.json").is_file()
    # the first set keeps its format (no justification key)
    assert all(not cv.why for cv in gen.CVS)


def test_the_designed_extremes_hold():
    """Stuffed and paraphrase CVs are low by design, the strong ones high, whatever their words."""
    weights = {
        d["key"]: d["weight"]
        for d in json.loads(gen.RUBRIC.read_text(encoding="utf-8"))["dimensions"]
    }
    order = gen.intended_ranking(HARD_CVS, weights)
    group = {cv.slug: cv.group for cv in HARD_CVS}
    assert {group[s] for s in order[-5:]} == {"keyword_stuffed", "paraphrase_weak"}
    assert order[0] == "ananya_deshpande"
    assert {group[s] for s in order[:5]} >= {"synonym_strong", "modest_short"}
    stuffed = [cv for cv in HARD_CVS if cv.group in ("keyword_stuffed", "paraphrase_weak")]
    assert all((lvl or 0) <= 2 for cv in stuffed for lvl in cv.labels.values())


def test_the_contradicted_cvs_hold_a_bad_date_and_an_ownership_claim():
    for cv in (c for c in HARD_CVS if c.group == "contradicted"):
        assert any(gen.months(job) == 0 for job in cv.jobs), cv.slug  # ends before it starts
        assert any("github.com/octocat/" in p.name for p in cv.projects), cv.slug
        assert not any(p.substantial and "octocat" in p.name for p in cv.projects)


def test_keyword_overlap_does_not_follow_quality(hard):
    """The point of the set. Overlap with the posting, measured two ways, against the intended
    rank (quality = minus the rank): Spearman must stay below 0.3."""
    labels = json.loads((hard / "labels.json").read_text(encoding="utf-8"))
    slugs = sorted(labels)
    quality = [-labels[s]["intended_rank"] for s in slugs]
    job = common.job_posting()
    texts = [common.cv_text(hard / f"{s}.pdf") for s in slugs]

    b0 = LexicalBaseline(job, [], texts)  # TF-IDF cosine, as the B0 baseline scores it
    tfidf = [b0.similarity(t) for t in texts]
    posting_terms = set(tokenize(job))
    coverage = [len(posting_terms & set(tokenize(t))) / len(posting_terms) for t in texts]

    assert spearman(tfidf, quality) < 0.3
    assert spearman(coverage, quality) < 0.3


def test_the_first_set_is_keyword_friendly_for_contrast(tmp_path):
    """The old set stays as it is, and its overlap does follow quality (that is its known bias)."""
    gen.build(tmp_path, "first")
    labels = json.loads((tmp_path / "labels.json").read_text(encoding="utf-8"))
    slugs = sorted(labels)
    quality = [-labels[s]["intended_rank"] for s in slugs]
    texts = [common.cv_text(tmp_path / f"{s}.pdf") for s in slugs]
    b0 = LexicalBaseline(common.job_posting(), [], texts)
    assert spearman([b0.similarity(t) for t in texts], quality) > 0.8


def test_generator_cli_defaults_to_each_sets_folder(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(gen, "build", lambda out, name="first": seen.append((str(out), name)))
    monkeypatch.setattr("sys.argv", ["make_labelled_set", "--set", "hard"])
    gen.main()
    monkeypatch.setattr("sys.argv", ["make_labelled_set"])
    gen.main()
    monkeypatch.setattr("sys.argv", ["make_labelled_set", "--set", "hard", "--out", "x"])
    gen.main()
    assert [(Path(o).as_posix(), n) for o, n in seen] == [
        ("data/eval/labelled_hard", "hard"),
        ("data/eval/labelled", "first"),
        ("x", "hard"),
    ]


def test_run_baseline_and_compare_take_the_hard_set(hard, tmp_path, monkeypatch, capsys):
    from evaluation.baselines import compare

    monkeypatch.setitem(run_eval.DATA_DIRS, "hard", hard)
    out = tmp_path / "b0"
    assert run_baseline.main(["--baseline", "b0", "--set", "hard", "--out", str(out)]) == 0
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["cvs"] == 16 and metrics["failed"] == []
    table = tmp_path / "c.md"
    assert compare.main([str(out), "--set", "hard", "--recorded-cvere", "--out", str(table)]) == 0
    text = table.read_text(encoding="utf-8")
    assert text.count("labelled CVs") == 1 and "16 labelled CVs" in text
    assert "CVere hybrid (recorded)" not in text  # the recorded figures are for the first set
    assert "first set" in capsys.readouterr().out


def test_the_set_option_maps_to_the_folders():
    assert run_eval.DATA_DIRS["first"] == run_eval.DEFAULT_DATA
    assert run_eval.DATA_DIRS["hard"].name == "labelled_hard"
