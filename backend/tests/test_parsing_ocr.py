"""A scanned CV (page images, no text layer) is read by OCR when an engine is installed, and
marked as OCR-read; without an engine it is refused at upload with a clear request."""

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from PIL import Image

from agents.parsing import ocr
from agents.parsing.extract import extract_document
from agents.parsing.structure import structure_profile_detailed
from backend.app.main import app

from .helpers import new_open_job

LINES = [
    ("Sara Ali", 40, 40),
    ("sara.ali@example.com | Karachi, Pakistan", 40, 90),
    ("EXPERIENCE", 40, 160),
    ("Data Analyst, Jazz, 2019 - Present", 40, 200),
]


def _fake_engine(image):
    # A page image at 200 dpi; the boxes are where a real engine would find these lines.
    return [(text, (x, y, x + 18 * len(text), y + 34), 0.97) for text, x, y in LINES] + [
        ("smudge", (900, 900, 960, 930), 0.2)  # low confidence: dropped
    ]


def _scanned_pdf(path):
    picture = path.parent / "scan.png"
    Image.new("RGB", (1240, 1754), "white").save(picture)
    pdf = FPDF()
    pdf.add_page()
    pdf.image(str(picture), x=0, y=0, w=210, h=297)
    pdf.output(str(path))
    return path


@pytest.fixture
def fake_ocr(monkeypatch):
    monkeypatch.delenv("CV_OCR", raising=False)
    ocr.set_engine(_fake_engine)
    yield
    ocr.set_engine(None)


def test_a_scanned_cv_is_read_by_ocr_and_marked(tmp_path, fake_ocr, monkeypatch):
    document = extract_document(str(_scanned_pdf(tmp_path / "cv.pdf")))
    assert document.ocr
    assert document.text.splitlines()[0] == "Sara Ali"
    assert "smudge" not in document.text

    from backend.app import llm

    monkeypatch.setattr(llm, "generate_json", lambda *a, **k: (_ for _ in ()).throw(OSError("off")))
    result = structure_profile_detailed(document.text, [], document)
    assert result.quality()["ocr"] is True
    assert result.profile.email == "sara.ali@example.com"
    assert [(e.title, e.organization) for e in result.profile.experience] == [
        ("Data Analyst", "Jazz")
    ]
    assert any("OCR" in warning for warning in result.profile.warnings)
    # The page image is the text, so nothing is flagged as covered by an image.
    assert not result.quarantine


def test_without_ocr_a_scanned_cv_still_fails_cleanly(tmp_path, monkeypatch):
    monkeypatch.setenv("CV_OCR", "off")
    with pytest.raises(ValueError, match="No extractable text"):
        extract_document(str(_scanned_pdf(tmp_path / "cv.pdf")))


def test_upload_keeps_a_scanned_cv_when_ocr_is_installed(tmp_path, fake_ocr, monkeypatch):
    monkeypatch.setattr(
        "backend.app.routers.applications.settings.upload_dir", str(tmp_path / "uploads")
    )
    with TestClient(app) as client:
        job_id = new_open_job(client)
        response = client.post(
            f"/api/jobs/{job_id}/applications",
            data={"full_name": "Sara Ali", "email": "sara@example.com", "consent": "true"},
            files={
                "cv": ("cv.pdf", _scanned_pdf(tmp_path / "cv.pdf").read_bytes(), "application/pdf")
            },
        )
    assert response.status_code == 202, response.text
