"""Unit tests for modular JD ingestion, boilerplate stripping, patterns, and receiver."""

from __future__ import annotations

import io

import docx
from fpdf import FPDF

from agents.rubric.boilerplate import strip_boilerplate
from agents.rubric.jd_patterns import (
    clean_title,
    detect_seniority,
    extract_certifications,
    extract_degree_requirement,
    extract_experience_years,
)
from agents.rubric.receiver import receive_job_description


class TestJobDescriptionReceiver:
    def test_clean_title(self):
        assert (
            clean_title("[Remote] Senior Backend Engineer (Full-Time)") == "Senior Backend Engineer"
        )
        assert clean_title("DevOps Engineer - Remote / Hybrid - Req-9812") == "DevOps Engineer"
        assert clean_title("Assistant Professor in CS") == "Assistant Professor in CS"

    def test_experience_extraction_patterns(self):
        min_y, max_y, _, _ = extract_experience_years(
            "Requires 5+ years of software engineering experience."
        )
        assert (min_y, max_y) == (5, None)

        min_y, max_y, _, _ = extract_experience_years(
            "Looking for 3-5 years of industry experience."
        )
        assert (min_y, max_y) == (3, 5)

        min_y, max_y, _, _ = extract_experience_years(
            "Minimum 7 years leading infrastructure teams."
        )
        assert min_y == 7

    def test_degree_extraction(self):
        assert (
            extract_degree_requirement("Candidates must hold a PhD in Computer Science.")[0]
            == "PhD"
        )
        assert (
            extract_degree_requirement("Master's degree or equivalent required.")[0] == "Master's"
        )
        assert (
            extract_degree_requirement("Requires a Bachelor's degree in Engineering.")[0]
            == "Bachelor's"
        )
        assert extract_degree_requirement("No formal degree required.")[0] is None

    def test_seniority_detection(self):
        assert detect_seniority("Senior Staff Engineer", "") == "senior"
        assert detect_seniority("Tech Lead - Platform", "") == "lead"
        assert detect_seniority("Junior Developer", "") == "entry"
        assert detect_seniority("Assistant Professor", "") == "academic"
        assert detect_seniority("Software Engineer", "") == "mid"

    def test_certification_extraction(self):
        text = "Prefer candidates with AWS Certified Solutions Architect and CKA certification."
        certs = extract_certifications(text)
        assert any("aws certified" in c.lower() for c in certs)
        assert any("cka" in c.lower() for c in certs)

    def test_boilerplate_stripping(self):
        raw = """
        About Us:
        We build cloud automation tools.

        Responsibilities:
        - Build REST APIs with Python
        - Train computer vision models in PyTorch

        Benefits & Perks:
        - 401(k) matching and unlimited PTO
        - Dental insurance and vision coverage

        Equal Opportunity Employer:
        All qualified applicants will receive consideration without regard to race or gender.
        """
        cleaned, overview = strip_boilerplate(raw)
        assert "We build cloud automation tools" in overview
        assert "Build REST APIs with Python" in cleaned
        assert "Train computer vision models in PyTorch" in cleaned
        assert "401(k)" not in cleaned
        assert "vision coverage" not in cleaned
        assert "Equal Opportunity Employer" not in cleaned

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
        received = receive_job_description(raw_jd, title="Backend Developer")

        assert received.cleaned_title == "Backend Developer"
        assert received.min_years_experience == 3
        assert received.degree_required == "Bachelor's"
        assert len(received.responsibilities) == 3
        assert any("FastAPI" in r for r in received.responsibilities)
        assert len(received.minimum_requirements) == 3
        assert len(received.preferred_requirements) == 2
        assert "Kubernetes" in received.extracted_competencies
        assert "Python" in received.extracted_competencies

    def test_docx_and_pdf_ingestion(self):
        doc = docx.Document()
        doc.add_paragraph("Machine Learning Engineer")
        doc.add_paragraph("Requires a Master's degree and 3+ years PyTorch experience.")
        docx_buf = io.BytesIO()
        doc.save(docx_buf)

        rec_docx = receive_job_description(docx_buf.getvalue(), filename="jd.docx")
        assert rec_docx.degree_required == "Master's"
        assert rec_docx.min_years_experience == 3
        assert "PyTorch" in rec_docx.extracted_competencies

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        pdf.cell(text="Assistant Professor in Computer Science", new_x="LMARGIN", new_y="NEXT")
        pdf.cell(text="Earned PhD required.", new_x="LMARGIN", new_y="NEXT")

        rec_pdf = receive_job_description(pdf.output(), filename="jd.pdf")
        assert rec_pdf.degree_required == "PhD"
        assert rec_pdf.seniority_level == "academic"
