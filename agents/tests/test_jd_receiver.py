"""Standalone tests for Stage 1 JD ingestion, boilerplate stripping, and receiver."""

from __future__ import annotations

import io

import docx

from agents.rubric.boilerplate import strip_boilerplate
from agents.rubric.ingest import ingest_document
from agents.rubric.receiver import receive_job_description
from agents.tests.conftest import SAMPLE_CV_JD_WITH_BOILERPLATE


def _build_docx_bytes(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    document = docx.Document()
    for para in paragraphs:
        document.add_paragraph(para)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row in enumerate(table_rows):
            for c_idx, cell_text in enumerate(row):
                table.cell(r_idx, c_idx).text = cell_text
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def test_strip_boilerplate_preserves_vision_models_and_responsibilities():
    cleaned, overview = strip_boilerplate(SAMPLE_CV_JD_WITH_BOILERPLATE)

    assert "next generation of autonomous inspection robotics" in overview
    assert "Design and train real-time object detection and vision models in PyTorch." in cleaned
    assert "computer vision pipelines" in cleaned
    assert "dental, and vision insurance coverage" not in cleaned
    assert "401(k)" not in cleaned
    assert "$150,000 - $185,000" not in cleaned
    assert "equal opportunity employer" not in cleaned.lower()


def test_about_us_stops_before_what_youll_do():
    text = (
        "About Us:\nWe build developer infrastructure.\n\n"
        "What You'll Do:\n- Build low-latency distributed storage engines.\n"
    )
    cleaned, overview = strip_boilerplate(text)
    assert "developer infrastructure" in overview
    assert "Build low-latency distributed storage engines." in cleaned


def test_ingest_docx_paragraphs_and_tables():
    docx_bytes = _build_docx_bytes(
        paragraphs=["Backend Engineer", "Build reliable FastAPI services."],
        table_rows=[["Skill", "Requirement"], ["Python", "3+ years"]],
    )
    extracted = ingest_document(docx_bytes)
    assert "Backend Engineer" in extracted
    assert "Build reliable FastAPI services." in extracted
    assert "Python | 3+ years" in extracted


def test_plain_string_matching_a_file_path_remains_text(tmp_path):
    source = tmp_path / "description.txt"
    source.write_text("File contents")

    assert ingest_document(str(source)) == str(source)
    assert ingest_document(source) == "File contents"


def test_ingest_pdf_stream_via_extractor(monkeypatch):
    class _Page:
        def __init__(self, txt: str):
            self._txt = txt

        def extract_text(self) -> str:
            return self._txt

    class _FakePDF:
        pages = [_Page("Page 1: ML Scientist"), _Page("Page 2: PyTorch & Transformers")]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("agents.rubric.ingest.pdfplumber.open", lambda _src: _FakePDF())
    extracted = ingest_document(b"%PDF-1.4\nfake-stream")
    assert extracted == "Page 1: ML Scientist\n\nPage 2: PyTorch & Transformers"


def test_receiver_exposes_both_raw_and_clean_text_and_splits_sections():
    received = receive_job_description(SAMPLE_CV_JD_WITH_BOILERPLATE)

    assert received.raw_text == SAMPLE_CV_JD_WITH_BOILERPLATE
    assert received.original_text_length == len(SAMPLE_CV_JD_WITH_BOILERPLATE)
    assert received.cleaned_text_length < received.original_text_length
    assert "equal opportunity employer" in received.raw_text.lower()
    assert "equal opportunity employer" not in received.clean_text.lower()

    assert received.seniority_level == "senior"
    assert received.min_years_experience == 4
    assert received.degree_required == "Bachelor's"
    assert len(received.responsibilities) >= 2
    assert any("PyTorch" in item for item in received.minimum_requirements)
    assert any("TensorRT" in item or "PhD" in item for item in received.preferred_requirements)


def test_strip_boilerplate_catches_company_about_benefits_and_diversity_eeo():
    text = (
        "Staff Software Engineer\n\n"
        "What we look for:\n"
        "- 7+ years of Java or Scala backend engineering.\n\n"
        "About Databricks\n\n"
        "Databricks is a Data + AI company serving enterprise teams worldwide.\n\n"
        "Benefits\n\n"
        "Comprehensive benefits package in your region.\n\n"
        "Our Commitment to Diversity and Inclusion\n\n"
        "Individuals looking for employment are considered without regard to age, "
        "disability, ethnicity, or marital status.\n\n"
        "Compliance\n"
        "Export control notice applies.\n"
    )
    cleaned, overview = strip_boilerplate(text)
    assert "Java or Scala backend engineering" in cleaned
    assert "without regard to age" not in cleaned
    assert "marital status" not in cleaned
    assert "Data + AI company" in overview
    assert "Comprehensive benefits package" not in cleaned
