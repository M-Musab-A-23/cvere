"""Standalone tests for Stage 2 grounded JD parser, schemas, retries, and fallback."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from agents.rubric import parser as parser_mod
from agents.rubric.grounding import align_span, extract_json_object, parse_raw_span
from agents.rubric.jd_schema import ParsedJobDescription
from agents.rubric.parser import (
    JobDescriptionParsingEngine,
    parse_job_description,
    validate_parsed_jd,
)
from agents.rubric.rule_fallback import RuleBasedFallbackParser
from agents.tests.conftest import SAMPLE_CV_JD_WITH_BOILERPLATE


def _span_item(text: str, source: str, idx: int, prefix: str, **extra) -> dict:
    start = source.index(text)
    return {
        "id": f"{prefix}_{idx:02d}",
        "text": text,
        "raw_quote": text,
        "source_span": [start, start + len(text)],
        **extra,
    }


def _valid_llm_payload(source: str) -> dict:
    title = "Senior Computer Vision Engineer"
    exp = "4+ years of production experience building deep learning and computer vision pipelines."
    deg = "Bachelor's degree in Computer Science, Robotics, or a related field."
    r1 = "Design and train real-time object detection and vision models in PyTorch."
    r2 = "Deploy quantized inference pipelines to NVIDIA edge devices."
    m1 = "Proficiency in Python, PyTorch, and OpenCV."
    p1 = "Experience with TensorRT or ONNX Runtime optimization."
    return {
        "job_metadata": {
            "title": title,
            "seniority": "senior",
            "domain": "Computer Vision",
            "source_span": [source.index(title), source.index(title) + len(title)],
        },
        "experience_requirement": {
            "min_years": 4,
            "max_years": None,
            "raw_quote": exp,
            "source_span": [source.index(exp), source.index(exp) + len(exp)],
        },
        "degree_requirement": {
            "level": "bachelors",
            "field": "Computer Science",
            "is_mandatory": True,
            "raw_quote": deg,
            "source_span": [source.index(deg), source.index(deg) + len(deg)],
        },
        "certifications": [],
        "responsibilities": [
            _span_item(r1, source, 1, "resp"),
            _span_item(r2, source, 2, "resp"),
        ],
        "minimum_qualifications": [
            _span_item(m1, source, 1, "min", category="technical_skill"),
        ],
        "preferred_qualifications": [
            _span_item(p1, source, 1, "pref", category="technical_skill"),
        ],
    }


def test_raw_jd_is_passed_to_llm_with_boilerplate_exclusion_prompt(monkeypatch):
    captured = {}

    def fake_generate_json(prompt: str, system: str | None = None, **_kwargs) -> str:
        captured["prompt"] = prompt
        captured["system"] = system or ""
        return json.dumps(_valid_llm_payload(SAMPLE_CV_JD_WITH_BOILERPLATE))

    monkeypatch.setattr(parser_mod.llm, "generate_json", fake_generate_json)
    parsed = parse_job_description(SAMPLE_CV_JD_WITH_BOILERPLATE)

    # Raw JD (including boilerplate) goes to the LLM alongside explicit exclusion instructions
    assert "Equal Opportunity Employer" in captured["prompt"]
    assert "dental, and vision insurance coverage" in captured["prompt"]
    assert "IGNORE AND DO NOT EXTRACT" in captured["system"]
    assert parsed.extraction_metadata.is_fallback is False
    assert parsed.degree_requirement.level == "Bachelor's"
    assert parsed.degree_requirement.field_of_study == "Computer Science"
    assert parsed.extraction_metadata.confidence_score >= 0.85


def test_grounding_helpers_clean_json_and_handle_spans():
    fenced = 'Here is output:\n```json\n{"a": 1, "b": [2, 3,],}\n```'
    assert json.loads(extract_json_object(fenced)) == {"a": 1, "b": [2, 3]}

    assert parse_raw_span(None) is None
    assert parse_raw_span([]) is None
    assert parse_raw_span([None, None]) is None
    assert parse_raw_span([0, 0]) is None
    with pytest.raises(ValueError):
        parse_raw_span([10, None])

    src = "Hello PyTorch world"
    # Drifted offset should realign cleanly to substring position
    assert align_span(src, "PyTorch", [0, 5]) == (6, 13)


def test_semantic_completeness_guard_rejects_empty_extraction():
    sparse = {
        "job_metadata": {"title": "Engineer", "seniority": "mid", "domain": "Software"},
        "responsibilities": [],
        "minimum_qualifications": [],
        "preferred_qualifications": [],
    }
    with pytest.raises(ValidationError):
        validate_parsed_jd(json.dumps(sparse), SAMPLE_CV_JD_WITH_BOILERPLATE)


def test_retry_on_invalid_json_and_accept_on_second_attempt(monkeypatch):
    replies = iter(
        ["{not valid json", json.dumps(_valid_llm_payload(SAMPLE_CV_JD_WITH_BOILERPLATE))]
    )
    prompts: list[str] = []

    def fake_generate_json(prompt: str, **_kwargs) -> str:
        prompts.append(prompt)
        return next(replies)

    monkeypatch.setattr(parser_mod.llm, "generate_json", fake_generate_json)
    parsed = JobDescriptionParsingEngine(max_attempts=3).parse(SAMPLE_CV_JD_WITH_BOILERPLATE)

    assert len(prompts) == 2
    assert "previous answer (attempt 1) was invalid" in prompts[1]
    assert parsed.extraction_metadata.attempts == 2
    assert parsed.extraction_metadata.is_fallback is False


def test_low_faithfulness_below_floor_falls_back(monkeypatch):
    hallucinated = _valid_llm_payload(SAMPLE_CV_JD_WITH_BOILERPLATE)
    for item in hallucinated["responsibilities"]:
        item["raw_quote"] = "Fabricated duty not present anywhere in source"
        item["source_span"] = [10, 55]
    for item in hallucinated["minimum_qualifications"]:
        item["raw_quote"] = "Fabricated requirement missing from JD"
        item["source_span"] = [10, 48]
    hallucinated["experience_requirement"]["raw_quote"] = "20 years Martian rover ops"
    hallucinated["degree_requirement"]["raw_quote"] = "Doctorate of Alchemy"
    hallucinated["preferred_qualifications"] = []

    calls = []
    monkeypatch.setattr(
        parser_mod.llm,
        "generate_json",
        lambda *_a, **_k: calls.append(1) or json.dumps(hallucinated),
    )
    parsed = JobDescriptionParsingEngine(max_attempts=3).parse(SAMPLE_CV_JD_WITH_BOILERPLATE)

    assert len(calls) == 3
    assert parsed.extraction_metadata.is_fallback is True
    assert parsed.extraction_metadata.method == "rule_based_fallback"


def test_best_effort_accepted_when_above_floor(monkeypatch):
    partial = _valid_llm_payload(SAMPLE_CV_JD_WITH_BOILERPLATE)
    # 1 hallucinated out of 5 grounded items -> faithfulness well above 0.50 floor, below 0.85
    partial["preferred_qualifications"] = [
        {
            "id": "pref_01",
            "category": "technical_skill",
            "text": "GraphQL federation",
            "raw_quote": "Nonexistent GraphQL sentence",
            "source_span": [0, 27],
        }
    ]
    partial["certifications"] = [
        {
            "name": "Imaginary Cert",
            "is_mandatory": False,
            "raw_quote": "No such cert",
            "source_span": [0, 12],
        }
    ]

    calls = []
    monkeypatch.setattr(
        parser_mod.llm,
        "generate_json",
        lambda *_a, **_k: calls.append(1) or json.dumps(partial),
    )
    parsed = JobDescriptionParsingEngine(max_attempts=2).parse(SAMPLE_CV_JD_WITH_BOILERPLATE)

    assert len(calls) == 2
    assert parsed.extraction_metadata.is_fallback is False
    assert 0.50 <= parsed.extraction_metadata.confidence_score < 0.85


def test_rule_fallback_resolves_spans_to_original_raw_text():
    raw_jd = (
        "About Us:\nLeading AI lab.\n\n"
        "Benefits:\n- Comprehensive dental insurance and 401(k).\n\n"
        "Requirements:\n"
        "- Master's degree in Computer Science required.\n"
        "- Nice to have: Experience deploying Kubernetes clusters.\n\n"
        "Preferred Qualifications:\n"
        "- PhD in Machine Learning is a plus.\n"
    )
    parsed: ParsedJobDescription = RuleBasedFallbackParser().parse(raw_jd, title="ML Engineer")

    assert parsed.source_text == raw_jd
    assert parsed.degree_requirement.level == "Master's"
    pref_texts = [p.text for p in parsed.preferred_qualifications]
    assert any("Kubernetes" in t for t in pref_texts)
    min_texts = [m.text for m in parsed.minimum_qualifications]
    assert all("Kubernetes" not in t for t in min_texts)
    assert all("dental insurance" not in t for t in min_texts)

    # Every non-null span must slice raw_text verbatim (not stripped clean_text!)
    for item in [
        *parsed.minimum_qualifications,
        *parsed.preferred_qualifications,
        *parsed.responsibilities,
    ]:
        if item.source_span is not None:
            start, end = item.source_span
            assert raw_jd[start:end] == item.raw_quote
