"""The consented-set tool (evaluation/m3/consented.py): consent, review and agreement checks."""

import json
from pathlib import Path

from evaluation.m3 import consented


def _cv(folder: Path, slug: str) -> None:
    from .parsing_pdfs import single_page

    single_page(folder / f"{slug}.pdf", ["Jane Doe", "jane@example.com"])


def test_check_lists_every_problem_before_a_set_can_be_scored(tmp_path):
    consented.init(tmp_path)
    for slug in ("cv01", "cv02", "cv03"):
        _cv(tmp_path, slug)
    (tmp_path / "consent.csv").write_text(
        "slug,consent_date,withdrawn\ncv01,2026-12-01,no\ncv02,2026-12-02,yes\n",
        encoding="utf-8",
    )
    (tmp_path / "labels.json").write_text(
        json.dumps({"cv01": {"name": "Jane Doe", "reviewed_by": None}}), encoding="utf-8"
    )
    problems = consented.check(tmp_path)
    assert "cv03: no consent row; remove the file or record the consent" in problems
    assert "cv02: consent withdrawn; delete its file and its label" in problems
    assert "cv01: label not reviewed (reviewed_by is empty)" in problems
    assert any("the proposal plans 20 to 50" in problem for problem in problems)
    assert list(consented.active(tmp_path)) == ["cv01"]


def test_a_draft_label_has_the_scorer_shape_and_is_unreviewed():
    label = consented.draft_label(
        {
            "name": "Jane Doe",
            "experience": [{"title": "Engineer", "organization": "Acme", "span": [0, 5]}],
            "links": [
                {"url": "https://github.com/jane", "kind": "code_repository", "source": "cv"},
                {"url": "https://jane.dev", "kind": "portfolio", "source": "form"},
            ],
        }
    )
    assert label["experience"] == [{"title": "Engineer", "organization": "Acme"}]
    assert label["links"] == [{"url": "https://github.com/jane", "kind": "code_repository"}]
    assert label["reviewed_by"] is None


def test_agreement_between_two_reviewers():
    first = {"cv01": {"name": "Jane Doe", "email": "j@x.com", "experience": [{"title": "Eng"}]}}
    second = {"cv01": {"name": "Jane Doe", "email": "j@x.com", "experience": [{"title": "Eng"}]}}
    assert consented._agreement(first, second) == 1.0
