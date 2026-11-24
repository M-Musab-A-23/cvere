"""Unit tests for the Job Description Parser and Faithfulness Checker (agents/rubric/parser.py)."""

from __future__ import annotations

import pytest

from agents.rubric.parser import (
    ExtractedItem,
    ParsedJobDescription,
    RuleBasedFallbackParser,
    _align_span,
    check_faithfulness,
    parse_job_description,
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


class TestJobDescriptionParser:
    def test_rule_based_fallback_extracts_exact_character_spans(self):
        fallback = RuleBasedFallbackParser()
        parsed = fallback.parse(RAW_DEVOPS_JD, title="Senior DevOps Engineer")

        assert parsed.extraction_metadata.method == "rule_based_fallback"
        assert parsed.extraction_metadata.is_fallback is True
        assert len(parsed.responsibilities) == 3
        assert len(parsed.minimum_qualifications) == 3

        # Test exact mathematical slice alignment for every responsibility
        for resp in parsed.responsibilities:
            s, e = resp.source_span
            assert RAW_DEVOPS_JD[s:e] == resp.raw_quote, (
                f"Span [{s}, {e}] does not match raw quote '{resp.raw_quote}'"
            )

        # Test exact slice alignment for minimum qualifications
        for min_q in parsed.minimum_qualifications:
            s, e = min_q.source_span
            assert RAW_DEVOPS_JD[s:e] == min_q.raw_quote, (
                f"Span [{s}, {e}] does not match raw quote '{min_q.raw_quote}'"
            )

    def test_experience_and_degree_spans(self):
        fallback = RuleBasedFallbackParser()
        parsed = fallback.parse(RAW_DEVOPS_JD)

        assert parsed.experience_requirement.min_years == 5
        assert parsed.experience_requirement.source_span is not None
        s_exp, e_exp = parsed.experience_requirement.source_span
        assert "5+ years" in RAW_DEVOPS_JD[s_exp:e_exp]

        assert parsed.degree_requirement.level == "Bachelor's"
        assert parsed.degree_requirement.source_span is not None
        s_deg, e_deg = parsed.degree_requirement.source_span
        assert "Bachelor's" in RAW_DEVOPS_JD[s_deg:e_deg]

    def test_align_span_auto_recovery(self):
        source = "We need 5+ years of Python and FastAPI experience."
        quote = "FastAPI"

        # Model gave wrong offsets [0, 5]
        corrected = _align_span(source, quote, [0, 5])
        assert corrected is not None
        s, e = corrected
        assert source[s:e] == "FastAPI"

    def test_faithfulness_checker_passes_on_grounded_spans(self):
        fallback = RuleBasedFallbackParser()
        parsed = fallback.parse(RAW_DEVOPS_JD)

        report = check_faithfulness(parsed, RAW_DEVOPS_JD)
        assert report.is_faithful is True
        assert report.faithfulness_score == 1.0
        assert len(report.unaligned_spans) == 0
        assert report.total_items_checked >= 6

    def test_faithfulness_checker_detects_hallucinations(self):
        fallback = RuleBasedFallbackParser()
        parsed = fallback.parse(RAW_DEVOPS_JD)

        # Inject a fabricated/hallucinated item with a mismatched span
        parsed.responsibilities.append(ExtractedItem(
            id="resp_hallucinated",
            text="Invented duty that does not exist in text",
            raw_quote="Invented duty that does not exist in text",
            source_span=(0, 20),
            category="technical_skill",
        ))

        report = check_faithfulness(parsed, RAW_DEVOPS_JD)
        assert report.grounded_items < report.total_items_checked
        assert any(item["item"] == "responsibility:resp_hallucinated" for item in report.unaligned_spans)

    def test_end_to_end_ingestion_parsing_faithfulness(self):
        # 1. Ingest raw text and strip boilerplate
        ingested = receive_job_description(RAW_DEVOPS_JD, title="Senior DevOps Engineer")

        # 2. Parse clean text into structured items
        parsed = parse_job_description(ingested.clean_text, title=ingested.cleaned_title)

        # 3. Check faithfulness against clean_text
        report = check_faithfulness(parsed, ingested.clean_text)

        assert report.is_faithful is True
        assert report.faithfulness_score >= 0.90
        assert parsed.job_metadata.title == "Senior DevOps Engineer"
        assert parsed.experience_requirement.min_years == 5
