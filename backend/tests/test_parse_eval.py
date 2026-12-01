"""The parsing evaluation: metric functions, the labelled set and the runner output."""

import json

from evaluation.m3 import make_parse_set, run_parse_eval
from evaluation.m3 import metrics as m


def test_scalar_accuracy_ignores_case_and_extra_spaces():
    predicted = {
        "name": "  jane   doe ",
        "email": "JANE@EXAMPLE.COM",
        "phone": " +92  300 1234567 ",
    }
    truth = {
        "name": "Jane Doe",
        "email": "jane@example.com",
        "phone": "+92 300 1234567",
    }
    assert m.scalar_accuracy(predicted, truth, ("name", "email", "phone")) == {
        "name": True,
        "email": True,
        "phone": True,
    }


def test_scalar_accuracy_skips_fields_the_labels_do_not_state():
    assert m.scalar_accuracy({"name": "Jane Doe"}, {"name": "Jane Doe"}, ("name", "phone")) == {
        "name": True,
        "phone": None,
    }


def test_entry_scores_match_on_any_identifying_key():
    predicted = [{"institution": "NUST", "degree": None}]
    truth = [{"institution": None, "degree": "BSc Computer Science"}]
    assert m.entry_scores(predicted, truth, ("institution", "degree")) == (0.0, 0.0, 0.0)

    predicted = [{"institution": "NUST", "degree": "BSc Computer Science"}]
    assert m.entry_scores(predicted, truth, ("institution", "degree")) == (1.0, 1.0, 1.0)


def test_entry_scores_balance_precision_and_recall():
    predicted = [{"title": "Engineer"}, {"title": "Invented Role"}]
    truth = [{"title": "Engineer"}, {"title": "Analyst"}]
    recall, precision, f1 = m.entry_scores(predicted, truth, ("title",))
    assert recall == 0.5
    assert precision == 0.5
    assert f1 == 0.5


def test_empty_entries_score_none_instead_of_zero():
    assert m.entry_scores([], [], ("title",)) == (None, None, None)


def test_skill_scores_are_case_insensitive_sets():
    recall, precision, f1 = m.skill_scores(["Python", "sql", "Go"], ["python", "SQL"])
    assert (recall, precision, f1) == (1.0, 2 / 3, 0.8)


def test_link_scores_normalise_scheme_www_and_trailing_slash():
    predicted = [{"url": "http://www.github.com/jane/repo/", "kind": "code_repository"}]
    truth = [{"url": "https://github.com/jane/repo", "kind": "code_repository"}]
    scores = m.link_scores(predicted, truth)
    assert scores["recall"] == 1.0
    assert scores["precision"] == 1.0
    assert scores["kind_accuracy"] == 1.0
    assert scores["false_positives"] == []
    assert scores["missed"] == []


def test_link_scores_list_false_positives_and_missed_links():
    predicted = [
        {"url": "https://github.com/jane/repo", "kind": "code_repository"},
        {"url": "https://invented.example", "kind": "portfolio"},
    ]
    truth = [
        {"url": "https://github.com/jane/repo", "kind": "code_repository"},
        {"url": "https://janedoe.dev", "kind": "portfolio"},
    ]
    scores = m.link_scores(predicted, truth)
    assert scores["recall"] == 0.5
    assert scores["precision"] == 0.5
    assert scores["false_positives"] == ["invented.example"]
    assert scores["missed"] == ["janedoe.dev"]


def test_identifier_scores_only_count_expected_identifiers():
    predicted = [{"url": "https://credly.com/badges/ABC123"}]
    assert m.identifier_scores(predicted, ["https://credly.com/badges/ABC123"])["recall"] == 1.0
    assert m.identifier_scores(predicted, [])["total"] == 0
    assert m.identifier_scores(predicted, ["https://credly.com/badges/XYZ"])["found"] == 0


def test_evaluate_case_scores_every_section():
    predicted = {
        "name": "Jane Doe",
        "email": "jane@example.com",
        "skills": ["Python", "SQL"],
        "education": [{"institution": "NUST", "degree": "BSc"}],
        "links": [{"url": "https://github.com/jane/repo", "kind": "code_repository"}],
    }
    truth = {
        "name": "Jane Doe",
        "email": "jane@example.com",
        "skills": ["Python", "SQL"],
        "education": [{"institution": "NUST", "degree": "BSc"}],
        "links": [{"url": "https://github.com/jane/repo", "kind": "code_repository"}],
        "identifiers": [],
    }
    report = m.evaluate_case(predicted, truth)
    assert report["contact_accuracy"] == 1.0
    assert report["entries"]["education"] == (1.0, 1.0, 1.0)
    assert report["skills"] == (1.0, 1.0, 1.0)
    assert report["links"]["f1"] == 1.0


def test_aggregate_ignores_metrics_a_case_does_not_exercise():
    reports = [
        m.evaluate_case({"name": "Jane Doe", "email": "jane@example.com"}, {"name": "Jane Doe"}),
        m.evaluate_case(
            {
                "name": "John Doe",
                "email": "john@example.com",
                "education": [{"institution": "NUST"}],
            },
            {"name": "John Doe", "education": [{"institution": "NUST"}]},
        ),
    ]
    summary = m.aggregate(reports)
    assert summary["cases"] == 2
    assert summary["contacts"]["name"] == 1.0
    assert summary["contacts"]["email"] is None
    assert summary["entries"]["education"]["f1"] == 1.0


def test_meets_targets_reports_each_shortfall():
    summary = m.aggregate(
        [
            m.evaluate_case(
                {"name": "Jane Doe", "email": "jane@example.com"},
                {"name": "Jane Doe", "email": "jane@example.com"},
            )
        ]
    )
    result = m.meets_targets(summary)
    assert result["contact_accuracy"] is True
    assert result["link_recall"] is False
    assert result["identifier_recall"] is False


def test_make_parse_set_writes_a_pdf_and_labels_for_every_case(tmp_path):
    labels = make_parse_set.write_set(tmp_path)
    assert len(labels) == len(make_parse_set.CASES)
    for slug, label in labels.items():
        assert (tmp_path / f"{slug}.pdf").is_file()
        assert label["name"]
    written = json.loads((tmp_path / "labels.json").read_text(encoding="utf-8"))
    assert written == labels


def test_score_and_markdown_report_a_run(tmp_path):
    labels = make_parse_set.write_set(tmp_path / "set")
    records = [
        {
            "slug": "minimal",
            "profile": {"name": "Hassan Raza", "email": "hassan.raza@example.com"},
            "quality": {"used_fallback": False, "dropped_fields": []},
            "error": None,
            "model_calls": 1,
            "cache_hits": 0,
            "seconds": 0.5,
        }
    ]
    summary = run_parse_eval.score(records, labels)
    assert summary["cvs"] == 1
    assert summary["failed"] == []
    assert summary["model_calls"] == 1
    assert summary["fallbacks"] == 0
    run = {"name": "test", "model": "qwen2.5:3b", "cache": False}
    report = run_parse_eval.render_markdown(run, summary, labels, records)
    assert "Contact accuracy" in report
    assert "| minimal |" in report


def test_evaluate_cv_records_a_failure_instead_of_raising(tmp_path):
    record = run_parse_eval.evaluate_cv(tmp_path / "missing.pdf")
    assert record["slug"] == "missing"
    assert "profile" not in record
    assert "FileNotFoundError" in record["error"] or "not found" in record["error"].lower()
