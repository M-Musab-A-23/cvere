"""Standalone unit tests for agents.rubric.schema (Stage 3A)."""

from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from agents.rubric import Dimension as PkgDimension
from agents.rubric import RubricDraft as PkgRubricDraft
from agents.rubric import ScoringAnchor as PkgScoringAnchor
from agents.rubric.schema import (
    GENERIC_ANCHORS,
    LEVELS,
    MAX_DIMENSIONS,
    MIN_DIMENSIONS,
    Dimension,
    RubricDraft,
    ScoringAnchor,
    repair_anchors,
    slugify,
)
from agents.tests.conftest import make_anchors, make_dimension, make_rubric_payload


def test_exports_and_constants():
    assert PkgDimension is Dimension
    assert PkgRubricDraft is RubricDraft
    assert PkgScoringAnchor is ScoringAnchor
    assert MIN_DIMENSIONS == 3
    assert MAX_DIMENSIONS == 8
    assert LEVELS == (1, 2, 3, 4, 5)
    assert set(GENERIC_ANCHORS) == {1, 2, 3, 4, 5}
    assert all(isinstance(v, str) and len(v) > 0 for v in GENERIC_ANCHORS.values())


@pytest.mark.parametrize("count", [0, 1, 2, 9])
def test_dimension_count_rejects_outside_3_to_8(count):
    keys = [f"dim_{i}" for i in range(count)]
    with pytest.raises(ValidationError, match="3 to 8"):
        RubricDraft.model_validate({"dimensions": [make_dimension(k) for k in keys]})


@pytest.mark.parametrize("count", [3, 8])
def test_dimension_count_accepts_boundaries(count):
    keys = [f"dim_{i}" for i in range(count)]
    draft = RubricDraft.model_validate(make_rubric_payload(*keys))
    assert len(draft.dimensions) == count


def test_duplicates_dropping_below_minimum_raise_validation_error():
    payload = {"dimensions": [make_dimension("a"), make_dimension("a"), make_dimension("b")]}
    with pytest.raises(ValidationError, match="3 to 8"):
        RubricDraft.model_validate(payload)


def test_key_normalisation_and_empty_slug_rejection():
    assert slugify("API Development!") == "api_development"
    assert slugify("  C++ / Rust  ") == "c_rust"

    payload = make_rubric_payload("a", "b", "c")
    payload["dimensions"][0]["key"] = "API Development!"
    draft = RubricDraft.model_validate(payload)
    assert draft.dimensions[0].key == "api_development"

    for bad_key in ("", "!!!", "___"):
        bad_payload = make_rubric_payload("a", "b", "c")
        bad_payload["dimensions"][0]["key"] = bad_key
        with pytest.raises(ValidationError):
            RubricDraft.model_validate(bad_payload)


def test_duplicate_keys_and_case_insensitive_names_removed_with_warnings():
    payload = make_rubric_payload("a", "b", "c", "d")
    payload["dimensions"].append(make_dimension("A!", name="Distinct Name", weight=3.0))
    payload["dimensions"].append(make_dimension("e", name="  b  "))
    draft = RubricDraft.model_validate(payload)
    assert [d.key for d in draft.dimensions] == ["a", "b", "c", "d"]
    assert draft.warnings == [
        "Duplicate dimension 'a' removed",
        "Duplicate dimension 'e' removed",
    ]


def test_weights_normalise_to_one_with_last_absorbing_rounding():
    draft = RubricDraft.model_validate(make_rubric_payload("a", "b", "c"))
    weights = [d.weight for d in draft.dimensions]
    assert weights == [0.333, 0.333, 0.334]
    assert sum(weights) == pytest.approx(1.0, abs=1e-9)

    uneven = RubricDraft.model_validate(make_rubric_payload("a", "b", "c", weights=[5, 3, 2]))
    assert [d.weight for d in uneven.dimensions] == [0.5, 0.3, 0.2]


@pytest.mark.parametrize("bad_weight", [0, -0.5, float("nan"), float("inf")])
def test_non_positive_or_non_finite_weights_rejected(bad_weight):
    payload = make_rubric_payload()
    payload["dimensions"][0]["weight"] = bad_weight
    with pytest.raises(ValidationError):
        RubricDraft.model_validate(payload)


@pytest.mark.parametrize(
    "weights",
    [
        [5000, 5000, 1],
        [10000, 1, 1],
        [1, 1, 10000],
        [1, 1, 3000],
        [1, 3000, 1],
        [1e-10, 1e-10, 1.0],
        [0.4, 0.4, 0.198, 0.0002, 0.0002, 0.0014],
    ],
)
def test_extremely_uneven_weights_rejected(weights):
    keys = [f"d_{i}" for i in range(len(weights))]
    payload = make_rubric_payload(*keys, weights=weights)
    with pytest.raises(ValidationError, match="weights are too uneven"):
        RubricDraft.model_validate(payload)


def test_anchors_sorted_and_invalid_structures_rejected():
    payload = make_rubric_payload()
    payload["dimensions"][0]["anchors"] = list(reversed(make_anchors("rev")))
    draft = RubricDraft.model_validate(payload)
    assert [a.level for a in draft.dimensions[0].anchors] == [1, 2, 3, 4, 5]

    invalid_anchor_lists = [
        [{"level": i, "description": "x"} for i in (1, 2, 3, 4, 6)],
        [{"level": 1, "description": "x"}] * 5,
        [{"level": 1, "description": "x"}, {"level": 2, "description": "y"}],
        [
            {"level": True, "description": "x"},
            {"level": 2, "description": "x"},
            {"level": 3, "description": "x"},
            {"level": 4, "description": "x"},
            {"level": 5, "description": "x"},
        ],
        [
            {"level": True, "description": "x"},
            {"level": 2, "description": "x"},
            {"level": 3, "description": "x"},
        ],
    ]
    for bad in invalid_anchor_lists:
        bad_payload = make_rubric_payload()
        bad_payload["dimensions"][0]["anchors"] = bad
        with pytest.raises(ValidationError):
            RubricDraft.model_validate(bad_payload)


def test_whitespace_only_descriptions_and_names_rejected():
    for field in ("name", "description"):
        payload = make_rubric_payload()
        payload["dimensions"][0][field] = "   "
        with pytest.raises(ValidationError):
            RubricDraft.model_validate(payload)

    payload = make_rubric_payload()
    payload["dimensions"][0]["anchors"][0]["description"] = "   "
    with pytest.raises(ValidationError):
        RubricDraft.model_validate(payload)


def test_repair_anchors_3_and_4_levels_without_mutating_input():
    payload = make_rubric_payload()
    payload["dimensions"][0]["key"] = "API Dev!"
    payload["dimensions"][0]["anchors"] = [
        {"level": 5, "description": "top"},
        {"level": 1, "description": "bottom"},
        {"level": 3, "description": "middle"},
    ]
    snapshot = copy.deepcopy(payload)
    draft = RubricDraft.model_validate(payload)
    assert payload == snapshot  # caller input not mutated
    got = draft.dimensions[0].anchors
    assert [a.level for a in got] == [1, 2, 3, 4, 5]
    assert got[0].description == "bottom"
    assert got[1].description == GENERIC_ANCHORS[2]
    assert got[2].description == "middle"
    assert got[3].description == GENERIC_ANCHORS[4]
    assert got[4].description == "top"
    assert draft.warnings == ["Dimension 'api_dev': missing anchor levels filled"]

    payload_4 = make_rubric_payload()
    payload_4["dimensions"][0]["anchors"] = [
        {"level": lvl, "description": f"custom {lvl}"} for lvl in (1, 2, 4, 5)
    ]
    draft_4 = RubricDraft.model_validate(payload_4)
    assert draft_4.dimensions[0].anchors[2].description == GENERIC_ANCHORS[3]
    assert len(draft_4.warnings) == 1

    assert repair_anchors({"anchors": [{"level": 1, "description": "a"}] * 3}) is False
    assert repair_anchors({"anchors": "not a list"}) is False


def test_evidence_sources_strictly_required_and_validated():
    assert Dimension.model_fields["evidence_sources"].is_required() is True

    dim_dict = make_dimension("python_engineering")
    dim_dict.pop("evidence_sources")
    with pytest.raises(ValidationError):
        Dimension.model_validate(dim_dict)

    payload = make_rubric_payload()
    payload["dimensions"][0].pop("evidence_sources")
    with pytest.raises(ValidationError):
        RubricDraft.model_validate(payload)

    for bad_sources in ([], ["telepathy"]):
        bad_payload = make_rubric_payload()
        bad_payload["dimensions"][0]["evidence_sources"] = bad_sources
        with pytest.raises(ValidationError):
            RubricDraft.model_validate(bad_payload)

    all_sources = ["cv", "links", "code_repos", "publications", "certifications", "interview"]
    payload_all = make_rubric_payload()
    payload_all["dimensions"][0]["evidence_sources"] = [
        "code_repos",
        "cv",
        "code_repos",
        *all_sources[2:],
    ]
    draft = RubricDraft.model_validate(payload_all)
    assert draft.dimensions[0].evidence_sources == [
        "code_repos",
        "cv",
        "publications",
        "certifications",
        "interview",
    ]


def test_seven_field_serialization_idempotence_and_warning_dedup():
    payload = make_rubric_payload("a", "b", "c")
    payload["dimensions"][0]["anchors"] = [
        {"level": 1, "description": "low"},
        {"level": 3, "description": "mid"},
        {"level": 5, "description": "high"},
    ]
    payload["warnings"] = [
        "Dimension 'a': missing anchor levels filled",
        "posting: description contains protected attribute 'young'",
        "Dimension 'a': missing anchor levels filled",
    ]
    draft = RubricDraft.model_validate(payload)
    assert draft.warnings == [
        "Dimension 'a': missing anchor levels filled",
        "posting: description contains protected attribute 'young'",
    ]

    dumped = [d.model_dump() for d in draft.dimensions]
    expected_keys = {
        "key",
        "name",
        "description",
        "weight",
        "must_have",
        "evidence_sources",
        "anchors",
    }
    for item in dumped:
        assert set(item.keys()) == expected_keys
        for anchor in item["anchors"]:
            assert set(anchor.keys()) == {"level", "description"}

    revalidated = RubricDraft.model_validate({"dimensions": dumped, "warnings": draft.warnings})
    assert [d.model_dump() for d in revalidated.dimensions] == dumped
    assert revalidated.warnings == draft.warnings


def test_direct_dimension_instances_not_mutated_on_success_or_error():
    d1 = Dimension.model_validate(make_dimension("a", weight=2.0))
    d2 = Dimension.model_validate(make_dimension("b", weight=1.0))
    d3 = Dimension.model_validate(make_dimension("c", weight=1.0))

    draft = RubricDraft(dimensions=[d1, d2, d3])
    assert [d.weight for d in draft.dimensions] == [0.5, 0.25, 0.25]
    assert [d.weight for d in (d1, d2, d3)] == [2.0, 1.0, 1.0]

    s1 = Dimension.model_validate(make_dimension("a", weight=5000.0))
    s2 = Dimension.model_validate(make_dimension("b", weight=5000.0))
    s3 = Dimension.model_validate(make_dimension("c", weight=1.0))
    with pytest.raises(ValidationError, match="weights are too uneven"):
        RubricDraft(dimensions=[s1, s2, s3])
    assert [d.weight for d in (s1, s2, s3)] == [5000.0, 5000.0, 1.0]


def test_dropped_duplicate_with_incomplete_anchors_emits_no_repair_warning():
    dup_by_key = make_dimension("A!", name="Distinct")
    dup_by_key["anchors"] = [
        {"level": 1, "description": "low"},
        {"level": 3, "description": "mid"},
        {"level": 5, "description": "high"},
    ]
    dup_by_name = make_dimension("e", name="  b  ")
    dup_by_name["anchors"] = [
        {"level": 1, "description": "low"},
        {"level": 3, "description": "mid"},
        {"level": 5, "description": "high"},
    ]
    payload = make_rubric_payload("a", "b", "c")
    payload["dimensions"].extend([dup_by_key, dup_by_name])
    draft = RubricDraft.model_validate(payload)
    assert [d.key for d in draft.dimensions] == ["a", "b", "c"]
    assert draft.warnings == [
        "Duplicate dimension 'a' removed",
        "Duplicate dimension 'e' removed",
    ]

    # Kept dimension with 3 anchors still emits repair warning even if followed by a duplicate.
    kept_and_dup = make_rubric_payload("a", "b", "c")
    kept_and_dup["dimensions"][0]["anchors"] = [
        {"level": 1, "description": "low"},
        {"level": 3, "description": "mid"},
        {"level": 5, "description": "high"},
    ]
    kept_and_dup["dimensions"].append(copy.deepcopy(kept_and_dup["dimensions"][0]))
    draft2 = RubricDraft.model_validate(kept_and_dup)
    assert draft2.warnings == [
        "Dimension 'a': missing anchor levels filled",
        "Duplicate dimension 'a' removed",
    ]
