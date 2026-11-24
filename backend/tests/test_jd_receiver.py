"""Unit tests for the Job Description Receiver & Parser (agents/rubric/receiver.py)."""

from __future__ import annotations

import pytest

from agents.rubric.receiver import JobDescriptionParser, receive_job_description


class TestJobDescriptionReceiver:
    def test_clean_title(self):
        parser = JobDescriptionParser()
        assert parser.clean_title("[Remote] Senior Backend Engineer (Full-Time)") == "Senior Backend Engineer"
        assert parser.clean_title("DevOps Engineer - Remote / Hybrid - Req-9812") == "DevOps Engineer"
        assert parser.clean_title("Assistant Professor in CS") == "Assistant Professor in CS"

    def test_experience_extraction_single(self):
        parser = JobDescriptionParser()
        min_y, max_y = parser.extract_experience_years("Requires 5+ years of software engineering experience.")
        assert min_y == 5
        assert max_y is None

    def test_experience_extraction_range(self):
        parser = JobDescriptionParser()
        min_y, max_y = parser.extract_experience_years("Looking for candidates with 3-5 years of industry experience.")
        assert min_y == 3
        assert max_y == 5

    def test_experience_extraction_minimum_prefix(self):
        parser = JobDescriptionParser()
        min_y, max_y = parser.extract_experience_years("Minimum 7 years leading infrastructure teams.")
        assert min_y == 7

    def test_degree_extraction(self):
        parser = JobDescriptionParser()
        assert parser.extract_degree_requirement("Candidates must hold a PhD in Computer Science.") == "PhD"
        assert parser.extract_degree_requirement("Master's degree or equivalent required.") == "Master's"
        assert parser.extract_degree_requirement("Requires a Bachelor's degree in Engineering.") == "Bachelor's"
        assert parser.extract_degree_requirement("No formal degree required.") is None

    def test_seniority_detection(self):
        parser = JobDescriptionParser()
        assert parser.detect_seniority("Senior Staff Engineer", "") == "senior"
        assert parser.detect_seniority("Tech Lead - Platform", "") == "lead"
        assert parser.detect_seniority("Junior Developer", "") == "entry"
        assert parser.detect_seniority("Assistant Professor", "") == "academic"
        assert parser.detect_seniority("Software Engineer", "") == "mid"

    def test_certification_extraction(self):
        parser = JobDescriptionParser()
        text = "Prefer candidates with AWS Certified Solutions Architect and CKA certification."
        certs = parser.extract_certifications(text)
        assert any("aws certified" in c.lower() for c in certs)
        assert any("cka" in c.lower() for c in certs)

    def test_section_segmentation_with_headers(self):
        raw_jd = """
        About Us:
        We are building the future of automated hiring.

        Responsibilities:
        - Design and build REST APIs with FastAPI
        - Optimize PostgreSQL database queries
        - Mentor junior engineers

        Minimum Qualifications:
        * 3+ years of Python experience
        * Bachelor's degree in Computer Science
        * Experience with Docker and CI/CD

        Preferred Qualifications:
        - Experience with Kubernetes
        - Familiarity with event streams
        """
        parsed = receive_job_description("Backend Developer", raw_jd)

        assert parsed.cleaned_title == "Backend Developer"
        assert parsed.min_years_experience == 3
        assert parsed.degree_required == "Bachelor's"
        assert len(parsed.responsibilities) == 3
        assert any("FastAPI" in r for r in parsed.responsibilities)
        assert len(parsed.minimum_requirements) == 3
        assert any("Python" in req for req in parsed.minimum_requirements)
        assert len(parsed.preferred_requirements) == 2
        assert "Kubernetes" in parsed.extracted_competencies
        assert "Python" in parsed.extracted_competencies

    def test_unstructured_jd_fallback(self):
        raw_jd = "We need an experienced Python developer who knows SQL, Docker, and REST APIs to help our small team build applications."
        parsed = receive_job_description("Software Engineer", raw_jd)

        assert parsed.cleaned_title == "Software Engineer"
        assert parsed.detected_domain == "software_engineering"
        assert "Python" in parsed.extracted_competencies
        assert "SQL" in parsed.extracted_competencies
        assert "Docker" in parsed.extracted_competencies
