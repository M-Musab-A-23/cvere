"""Unit tests for JD Pydantic validation, retry loop, parser, and faithfulness checker."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from agents.rubric import parser as parser_mod
from agents.rubric.grounding import align_span, extract_json_object
from agents.rubric.jd_schema import ExtractedItem, ParsedJobDescription
from agents.rubric.parser import (
    JobDescriptionParsingEngine,
    RuleBasedFallbackParser,
    check_faithfulness,
    parse_job_description,
    validate_parsed_jd,
)
from agents.rubric.receiver import receive_job_description

RAW_DEVOPS_JD = """
About the Role:
Join our infrastructure engineering group to scale global cloud operations.

Responsibilities:
- Build and operate production Kubernetes clusters
- Maintain Terraform infrastructure as code on AWS
- Automate CI/CD release pipelines

Minimum Qualifications:
- 5+ years of DevOps or SRE experience
- Bachelor's degree in Computer Science or related field
- Hands-on experience with Docker, Kubernetes, and AWS

Preferred Qualifications:
- Experience with Prometheus and Grafana monitoring
- Knowledge of service mesh architectures
"""


def _valid_llm_payload(source_text: str) -> dict:
    q_resp = "Build and operate production Kubernetes clusters"
    q_min = "5+ years of DevOps or SRE experience"
    q_deg = "Bachelor's degree in Computer Science or related field"
    q_pref = "Experience with Prometheus and Grafana monitoring"
    return {
        "job_metadata": {
            "title": "Senior DevOps Engineer",
            "seniority": "Sr.",
            "domain": "cloud_infrastructure",
        },
        "experience_requirement": {
            "min_years": "5+",
            "max_years": "null",
            "raw_quote": q_min,
            "source_span": [source_text.index(q_min), source_text.index(q_min) + len(q_min)],
        },
        "degree_requirement": {
            "level": "BS",
            "field": "Computer Science",
            "is_mandatory": "yes",
            "raw_quote": q_deg,
            "source_span": [source_text.index(q_deg), source_text.index(q_deg) + len(q_deg)],
        },
        "certifications": [],
        "responsibilities": [
            {
                "id": "r1",
                "text": "Operate Kubernetes clusters in production.",
                "raw_quote": q_resp,
                "source_span": [source_text.index(q_resp), source_text.index(q_resp) + len(q_resp)],
            }
        ],
        "minimum_qualifications": [
            {
                "id": "m1",
                "category": "skill",
                "text": "5+ years DevOps/SRE experience.",
                "raw_quote": q_min,
                "source_span": [source_text.index(q_min), source_text.index(q_min) + len(q_min)],
            }
        ],
        "preferred_qualifications": [
            {
                "id": "p1",
                "category": "skill",
                "text": "Monitoring with Prometheus and Grafana.",
                "raw_quote": q_pref,
                "source_span": [source_text.index(q_pref), source_text.index(q_pref) + len(q_pref)],
            }
        ],
    }


class TestPydanticValidationAndCoercion:
    def test_extract_json_object_strips_fences_prose_and_trailing_commas(self):
        raw = 'Here is the extracted JSON:\n```json\n{"a": 1, "b": [2, 3,],}\n```\nHope this helps!'
        cleaned = extract_json_object(raw)
        assert json.loads(cleaned) == {"a": 1, "b": [2, 3]}

    def test_validates_and_normalizes_variants_and_aliases(self):
        payload = _valid_llm_payload(RAW_DEVOPS_JD)
        parsed, report = validate_parsed_jd(json.dumps(payload), RAW_DEVOPS_JD)

        assert parsed.job_metadata.seniority == "senior"
        assert parsed.experience_requirement.min_years == 5
        assert parsed.experience_requirement.max_years is None
        assert parsed.degree_requirement.level == "Bachelor's"
        assert parsed.degree_requirement.field_of_study == "Computer Science"
        assert parsed.degree_requirement.is_mandatory is True
        assert parsed.minimum_qualifications[0].category == "technical_skill"
        assert parsed.responsibilities[0].id == "resp_01"
        assert report.is_faithful is True
        assert report.faithfulness_score == 1.0

    def test_rejects_inverted_experience_range(self):
        payload = _valid_llm_payload(RAW_DEVOPS_JD)
        payload["experience_requirement"]["min_years"] = 7
        payload["experience_requirement"]["max_years"] = 3
        with pytest.raises(ValidationError, match="max_years"):
            validate_parsed_jd(json.dumps(payload), RAW_DEVOPS_JD)

    def test_rejects_inverted_or_out_of_bounds_span(self):
        with pytest.raises(ValidationError, match="0 <= start < end"):
            ExtractedItem(text="Build APIs", raw_quote="Build APIs", source_span=(50, 20))

        payload = _valid_llm_payload(RAW_DEVOPS_JD)
        # [null, null] and [] spans on optional degree_requirement should coerce cleanly to None
        payload["degree_requirement"]["level"] = None
        payload["degree_requirement"]["raw_quote"] = ""
        for empty_span in ([None, None], [], [0, 0]):
            payload["degree_requirement"]["source_span"] = empty_span
            parsed_null_span, _ = validate_parsed_jd(json.dumps(payload), RAW_DEVOPS_JD)
            assert parsed_null_span.degree_requirement.source_span is None

        # Partial null span must raise ValidationError (never raw TypeError)
        payload["degree_requirement"]["source_span"] = [None, 5]
        with pytest.raises(ValidationError, match="partial null"):
            validate_parsed_jd(json.dumps(payload), RAW_DEVOPS_JD)

        # Fabricate quote not in text with out-of-bounds span
        payload = _valid_llm_payload(RAW_DEVOPS_JD)
        payload["responsibilities"][0]["raw_quote"] = "Completely invented quote"
        payload["responsibilities"][0]["source_span"] = [0, 99999]
        with pytest.raises(ValidationError, match="exceeds source_text length"):
            validate_parsed_jd(json.dumps(payload), RAW_DEVOPS_JD)

    def test_rejects_empty_extraction_on_substantive_jd(self):
        payload = {
            "job_metadata": {"title": "DevOps Engineer", "seniority": "senior", "domain": "cloud"},
            "experience_requirement": {"min_years": None, "max_years": None, "raw_quote": ""},
            "degree_requirement": {"level": None, "raw_quote": ""},
            "certifications": [],
            "responsibilities": [],
            "minimum_qualifications": [],
            "preferred_qualifications": [],
        }
        with pytest.raises(ValidationError, match="No responsibilities or qualifications"):
            validate_parsed_jd(json.dumps(payload), RAW_DEVOPS_JD, enforce_completeness=True)

    def test_deduplicates_items_and_renumbers_ids(self):
        payload = _valid_llm_payload(RAW_DEVOPS_JD)
        payload["responsibilities"].append(dict(payload["responsibilities"][0], id="dup"))
        parsed, _ = validate_parsed_jd(json.dumps(payload), RAW_DEVOPS_JD)
        assert len(parsed.responsibilities) == 1
        assert parsed.responsibilities[0].id == "resp_01"


class TestRetryLoopAndFallback:
    def test_retries_on_schema_error_and_succeeds(self, monkeypatch):
        prompts = []
        valid_json = json.dumps(_valid_llm_payload(RAW_DEVOPS_JD))
        bad_json = json.dumps(
            {
                "job_metadata": {"title": "DevOps", "seniority": "mid", "domain": "cloud"},
                "experience_requirement": {"min_years": 8, "max_years": 2, "raw_quote": ""},
                "responsibilities": [],
            }
        )
        replies = iter([bad_json, f"```json\n{valid_json}\n```"])

        def fake_generate(prompt, system=None, temperature=0.1, timeout=180.0):
            prompts.append(prompt)
            return next(replies)

        monkeypatch.setattr(parser_mod.llm, "generate_json", fake_generate)
        engine = JobDescriptionParsingEngine(max_attempts=3)
        parsed = engine.parse(RAW_DEVOPS_JD)

        assert len(prompts) == 2
        assert "attempt 1" in prompts[1].lower()
        assert "max_years" in prompts[1]
        assert parsed.extraction_metadata.method == "llm"
        assert parsed.extraction_metadata.is_fallback is False
        assert parsed.extraction_metadata.attempts == 2
        assert len(parsed.extraction_metadata.validation_errors) == 1

    def test_retries_on_faithfulness_failure_then_succeeds(self, monkeypatch):
        prompts = []
        hallucinated = _valid_llm_payload(RAW_DEVOPS_JD)
        # Add 2 ungrounded items so grounded = 3/5 = 0.60 < 0.85
        hallucinated["minimum_qualifications"].append(
            {
                "id": "m_fake1",
                "category": "technical_skill",
                "text": "Quantum computing experience",
                "raw_quote": "Must know Qiskit quantum circuits",
                "source_span": [0, 30],
            }
        )
        hallucinated["minimum_qualifications"].append(
            {
                "id": "m_fake2",
                "category": "certification",
                "text": "Top Secret Clearance",
                "raw_quote": "Active TS/SCI clearance required",
                "source_span": [0, 30],
            }
        )
        clean_valid = _valid_llm_payload(RAW_DEVOPS_JD)
        replies = iter([json.dumps(hallucinated), json.dumps(clean_valid)])

        monkeypatch.setattr(
            parser_mod.llm,
            "generate_json",
            lambda prompt, **kw: prompts.append(prompt) or next(replies),
        )
        parsed = parse_job_description(RAW_DEVOPS_JD, max_attempts=3)

        assert len(prompts) == 2
        assert "faithfulness check failed" in prompts[1].lower()
        assert parsed.extraction_metadata.method == "llm"
        assert parsed.extraction_metadata.attempts == 2
        assert parsed.extraction_metadata.confidence_score == 1.0

    def test_accepts_best_effort_when_faithfulness_retries_exhausted_above_floor(self, monkeypatch):
        # Grounded = 3/4 = 0.75 (below 0.85 threshold, above 0.50 floor)
        partial = _valid_llm_payload(RAW_DEVOPS_JD)
        partial["minimum_qualifications"].append(
            {
                "id": "m_fake",
                "category": "technical_skill",
                "text": "Paraphrased skill",
                "raw_quote": "Not verbatim in text anywhere",
                "source_span": [1, 25],
            }
        )

        calls = []
        monkeypatch.setattr(
            parser_mod.llm,
            "generate_json",
            lambda prompt, **kw: calls.append(1) or json.dumps(partial),
        )
        parsed = parse_job_description(RAW_DEVOPS_JD, max_attempts=2)

        assert len(calls) == 2
        assert parsed.extraction_metadata.method == "llm"
        assert parsed.extraction_metadata.is_fallback is False
        assert parsed.extraction_metadata.attempts == 2
        assert 0.50 <= parsed.extraction_metadata.confidence_score < 0.85

    def test_falls_back_after_exhausted_invalid_json_retries(self, monkeypatch):
        calls = []
        monkeypatch.setattr(
            parser_mod.llm,
            "generate_json",
            lambda *a, **kw: calls.append(1) or "{not valid json",
        )
        parsed = parse_job_description(
            RAW_DEVOPS_JD, title="Senior DevOps Engineer", max_attempts=3
        )

        assert len(calls) == 3
        assert parsed.extraction_metadata.method == "rule_based_fallback"
        assert parsed.extraction_metadata.is_fallback is True
        assert parsed.extraction_metadata.attempts == 3
        assert len(parsed.extraction_metadata.validation_errors) == 3
        assert len(parsed.responsibilities) == 3

    def test_falls_back_immediately_when_server_unreachable(self, monkeypatch):
        calls = []

        def boom(*a, **kw):
            calls.append(1)
            raise ConnectionRefusedError("Ollama down")

        monkeypatch.setattr(parser_mod.llm, "generate_json", boom)
        parsed = parse_job_description(
            RAW_DEVOPS_JD, title="Senior DevOps Engineer", max_attempts=3
        )

        assert len(calls) == 1
        assert parsed.extraction_metadata.method == "rule_based_fallback"
        assert parsed.extraction_metadata.is_fallback is True
        assert parsed.extraction_metadata.attempts == 1


class TestRuleBasedAndFaithfulness:
    def test_rule_based_fallback_extracts_exact_character_spans(self):
        fallback = RuleBasedFallbackParser()
        parsed = fallback.parse(RAW_DEVOPS_JD, title="Senior DevOps Engineer")

        assert parsed.extraction_metadata.method == "rule_based_fallback"
        assert parsed.extraction_metadata.is_fallback is True
        assert len(parsed.responsibilities) == 3
        assert len(parsed.minimum_qualifications) == 3

        for item in [*parsed.responsibilities, *parsed.minimum_qualifications]:
            s, e = item.source_span
            assert RAW_DEVOPS_JD[s:e] == item.raw_quote

    def test_align_span_auto_recovery(self):
        source = "We need 5+ years of Python and FastAPI experience."
        corrected = align_span(source, "FastAPI", [0, 5])
        assert corrected is not None
        s, e = corrected
        assert source[s:e] == "FastAPI"

    def test_faithfulness_checker_detects_hallucinations(self):
        fallback = RuleBasedFallbackParser()
        parsed = fallback.parse(RAW_DEVOPS_JD)
        assert check_faithfulness(parsed, RAW_DEVOPS_JD).is_faithful is True

        parsed.responsibilities.append(
            ExtractedItem(
                id="resp_hallucinated",
                text="Invented duty that does not exist in text",
                raw_quote="Invented duty that does not exist in text",
                source_span=(0, 20),
                category="technical_skill",
            )
        )
        report = check_faithfulness(parsed, RAW_DEVOPS_JD)
        assert report.grounded_items < report.total_items_checked
        assert any(i["item"] == "responsibility:resp_hallucinated" for i in report.unaligned_spans)

    def test_end_to_end_ingestion_parsing_faithfulness(self, monkeypatch):
        monkeypatch.setattr(
            parser_mod.llm,
            "generate_json",
            lambda *a, **kw: (_ for _ in ()).throw(ConnectionRefusedError("offline")),
        )
        ingested = receive_job_description(RAW_DEVOPS_JD, title="Senior DevOps Engineer")
        parsed = parse_job_description(ingested.raw_text, title=ingested.cleaned_title)
        report = check_faithfulness(parsed, ingested.raw_text)

        assert isinstance(parsed, ParsedJobDescription)
        assert report.is_faithful is True
        assert report.faithfulness_score >= 0.90
        assert parsed.job_metadata.title == "Senior DevOps Engineer"
        assert parsed.experience_requirement.min_years == 5

    def test_prompt_includes_boilerplate_exclusion_rules(self):
        prompt = parser_mod.PARSER_SYSTEM_PROMPT.lower()
        assert "equal employment opportunity" in prompt
        assert "salary" in prompt
        assert "benefits" in prompt or "perks" in prompt
        assert "about us" in prompt

    def test_rule_fallback_strips_boilerplate_internally_and_aligns_to_raw_text(self):
        raw_messy = (
            "Backend Engineer\n\n"
            "About Us:\nWe build fast analytics tools.\n\n"
            "What You'll Do:\n"
            "- Design and maintain REST APIs in Python\n"
            "- Train computer vision models in PyTorch\n\n"
            "Qualifications:\n"
            "- 3+ years of Python experience\n"
            "- Post-doctoral experience is preferred\n\n"
            "Benefits & Perks:\n"
            "- 401(k) matching and unlimited PTO\n"
            "- Comprehensive dental and vision insurance\n\n"
            "Salary Range: $130,000 - $160,000 a year\n\n"
            "Equal Opportunity Employer:\nWe do not discriminate on any basis."
        )
        parsed = RuleBasedFallbackParser().parse(raw_messy, title="Backend Engineer")
        quotes = [
            x.raw_quote
            for x in [
                *parsed.responsibilities,
                *parsed.minimum_qualifications,
                *parsed.preferred_qualifications,
            ]
        ]
        assert any("vision models" in q for q in quotes)
        assert not any(
            "401(k)" in q or "vision insurance" in q or "discriminate" in q for q in quotes
        )
        for item in [
            *parsed.responsibilities,
            *parsed.minimum_qualifications,
            *parsed.preferred_qualifications,
        ]:
            s, e = item.source_span
            assert raw_messy[s:e] == item.raw_quote
        assert check_faithfulness(parsed, raw_messy).is_faithful is True

    def test_about_us_does_not_eat_what_youll_do_and_inline_pref_routes_correctly(self):
        jd = (
            "Backend Engineer\n\n"
            "About Us:\nWe build fast analytics tools.\n\n"
            "What You'll Do:\n- Design and maintain REST APIs in Python\n\n"
            "Qualifications:\n- 3+ years of Python experience\n"
            "- Post-doctoral experience is preferred\n"
        )
        received = receive_job_description(jd, title="Backend Engineer")
        assert "Design and maintain REST APIs in Python" in received.clean_text

        parsed = RuleBasedFallbackParser().parse(received.clean_text, title="Backend Engineer")
        assert len(parsed.responsibilities) == 1
        assert len(parsed.minimum_qualifications) == 1
        assert len(parsed.preferred_qualifications) == 1
        assert "preferred" in parsed.preferred_qualifications[0].raw_quote.lower()
