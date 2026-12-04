"""What the other modules take from M3: checked CV spans for M4's citations and the recruiter's
highlight, account identities for M5, CV-derived groups for M9's report, and image CVs."""

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from PIL import Image
from sqlalchemy import select

from agents.assessment.claims import Claim, extract_claims, span_matches
from agents.parsing import ocr
from agents.verification.runner import make_context
from backend.app.assessment_service import _source_ref
from backend.app.db import SessionLocal
from backend.app.fairness.report import cv_attributes, job_report
from backend.app.image_cv import UnsafeImage, image_to_pdf
from backend.app.main import app
from backend.app.models import Application, Job

from .helpers import audit_actions, login_as, new_open_job

CLEAN = (
    "EXPERIENCE\nEngineer, Acme, 2020 - 2021\nBuilt things.\nEDUCATION\nBS CS, NUST, 2016 - 2020"
)


def _profile(span) -> dict:
    return {
        "clean_text": CLEAN,
        "experience": [
            {
                "title": "Engineer",
                "organization": "Acme",
                "source_text": "Engineer, Acme, 2020 - 2021 Built things.",
                "span": span,
            }
        ],
    }


# ---------- M4: spans are checked before they are cited ----------
def test_a_span_that_points_at_its_entry_is_kept():
    start = CLEAN.index("Engineer")
    end = CLEAN.index("things.") + len("things.")
    [claim] = extract_claims(_profile([start, end]))
    assert claim.meta["span"] == [start, end]
    assert _source_ref(claim) == f"cv:{start}-{end}"


@pytest.mark.parametrize(
    "span",
    [
        [CLEAN.index("BS CS"), CLEAN.index("BS CS") + 20],  # another entry's text
        [0, 10**6],  # past the end
        [5, 5],  # empty
        ["0", "9"],  # not numbers
    ],
)
def test_a_span_that_points_elsewhere_is_dropped(span):
    [claim] = extract_claims(_profile(span))
    assert "span" not in claim.meta
    assert _source_ref(claim) == claim.id == "exp-0"


def test_an_older_profile_without_clean_text_keeps_its_span_unchecked():
    profile = _profile([0, 10])
    del profile["clean_text"]
    assert extract_claims(profile)[0].meta["span"] == [0, 10]
    assert span_matches("Engineer at Acme", [0, 8], "engineer")


# ---------- M5: whose account a link is ----------
def _link(url: str, source: str = "cv") -> Claim:
    return Claim(
        id=url, kind="link", section="credentials", text="", source=source, meta={"url": url}
    )


def test_m5_takes_the_github_account_from_the_profile_identities():
    claims = [_link("https://github.com/one"), _link("https://github.com/two")]
    # Two different accounts: M3 left GitHub out, so M5 does not guess.
    assert make_context(claims, identities={}).github_username is None
    # An owner read from repository links only, which the link claims alone cannot give.
    context = make_context(
        [_link("https://github.com/hamza/smartattend")], identities={"github": "hamza"}
    )
    assert context.github_username == "hamza"
    assert context.identities == {"github": "hamza"}
    # A profile parsed before identities existed: read from the claims, as before.
    assert make_context(claims).github_username == "one"


# ---------- M9: groups read from the CV ----------
def test_cv_attributes_read_the_break_and_the_latest_institution():
    data = {
        "career_breaks": [{"stated": False, "months": 14}],
        "education": [
            {"institution_canonical": "Old School", "end_iso": "2014"},
            {
                "institution_canonical": "National University of Sciences and Technology",
                "end_iso": "2020",
            },
            {"institution": "Unknown College", "end_iso": "2022"},
        ],
    }
    assert cv_attributes(data) == {
        "career_break": "yes",
        "institution": "National University of Sciences and Technology",
    }
    assert (
        cv_attributes({"career_breaks": [{"stated": False, "months": 3}]})["career_break"] == "no"
    )
    assert (
        cv_attributes({"career_breaks": [{"stated": True, "months": None}]})["career_break"]
        == "yes"
    )
    # Parsed before breaks were stored: unknown, not "no".
    assert cv_attributes({"education": []}) == {"career_break": None, "institution": None}
    assert cv_attributes(None) == {"career_break": None, "institution": None}


# ---------- through the API ----------
def _cv_pdf(path: Path) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    for line in (
        "Jane Doe",
        "jane@example.com",
        "EXPERIENCE",
        "Software Engineer, Acme Corp, 2021 - 2023",
        "Built the billing service.",
        "Career break, 2019 - 2020",
        "Junior Developer, Beta Ltd, 2017 - 2019",
        "EDUCATION",
        "BSc Computer Science, NUST, 2013 - 2017",
    ):
        pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))
    return path.read_bytes()


@pytest.fixture
def job_client(tmp_path, monkeypatch, real_background_tasks):
    monkeypatch.setattr(
        "backend.app.routers.applications.settings.upload_dir", str(tmp_path / "uploads")
    )
    with TestClient(app) as client:
        yield client, new_open_job(client), tmp_path


def _apply(client, job_id, name, content, content_type, email="jane@example.com"):
    return client.post(
        f"/api/jobs/{job_id}/applications",
        data={"full_name": "Jane Doe", "email": email, "consent": "true"},
        files={"cv": (name, content, content_type)},
    )


def test_cv_passages_are_served_to_staff_and_audited(job_client):
    client, job_id, tmp_path = job_client
    created = _apply(client, job_id, "cv.pdf", _cv_pdf(tmp_path / "cv.pdf"), "application/pdf")
    assert created.status_code == 202, created.text
    application_id = created.json()["id"]

    passages = client.get(f"/api/applications/{application_id}/cv/passages").json()["passages"]
    assert passages["exp-0"]["text"].startswith("Software Engineer, Acme Corp, 2021 - 2023")
    assert passages["exp-0"]["page"] == 1
    assert "EXPERIENCE" in passages["exp-0"]["before"]
    # The break is not a claim, so it has no passage of its own.
    assert set(passages) >= {"exp-0", "exp-1", "edu-0"}
    assert "Career break" not in passages["exp-1"]["text"]
    assert audit_actions(application_id).count("cv_viewed") == 1

    login_as(client, role="interviewer")
    assert client.get(f"/api/applications/{application_id}/cv/passages").status_code == 403


def test_the_fairness_report_compares_cv_derived_groups(job_client):
    client, job_id, tmp_path = job_client
    created = _apply(client, job_id, "cv.pdf", _cv_pdf(tmp_path / "cv.pdf"), "application/pdf")
    application_id = created.json()["id"]
    with SessionLocal() as db:
        data = db.get(Application, application_id).profile.data
        assert [b["stated"] for b in data["career_breaks"]] == [True]
        report = job_report(db, db.get(Job, job_id))
    entries = {entry["attribute"]: entry for entry in report["transitions"][0]["attributes"]}
    assert entries["career_break"]["source"] == "cv"
    assert entries["institution"]["label"] == "Institution (from the CV)"
    assert entries["gender"]["source"] == "self_id"
    # One applicant is far below the minimum group size: nothing is compared or flagged.
    assert not report["flags"]


# ---------- image CVs ----------
def _photo(fmt: str = "JPEG", exif: bool = False) -> bytes:
    image = Image.new("RGB", (620, 877), "white")
    out = io.BytesIO()
    if exif:
        data = Image.Exif()
        data[0x010F] = "PhoneMaker"  # Make
        data[0x9286] = "GPS 33.6844 73.0479"  # UserComment
        image.save(out, format=fmt, exif=data)
    else:
        image.save(out, format=fmt)
    return out.getvalue()


def test_an_image_is_re_encoded_as_a_one_page_pdf_without_its_metadata():
    pdf = image_to_pdf(_photo(exif=True))
    assert pdf.startswith(b"%PDF-")
    assert b"PhoneMaker" not in pdf and b"33.6844" not in pdf
    with pytest.raises(UnsafeImage):
        image_to_pdf(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)  # a damaged PNG
    with pytest.raises(UnsafeImage):
        image_to_pdf(_photo("PNG")[:8] + _photo("JPEG"))  # a JPEG claiming to be a PNG


@pytest.fixture
def fake_ocr(monkeypatch):
    monkeypatch.delenv("CV_OCR", raising=False)
    ocr.set_engine(
        lambda image: [
            ("Sara Ali", (40, 40, 200, 74), 0.97),
            ("sara.ali@example.com", (40, 90, 420, 124), 0.97),
        ]
    )
    yield
    ocr.set_engine(None)


def test_a_photographed_cv_is_accepted_when_ocr_is_installed(job_client, fake_ocr):
    client, job_id, _ = job_client
    created = _apply(client, job_id, "cv.jpg", _photo(exif=True), "image/jpeg")
    assert created.status_code == 202, created.text
    with SessionLocal() as db:
        application = db.scalars(
            select(Application).where(Application.id == created.json()["id"])
        ).one()
        stored = Path(application.cv_path)
        assert stored.suffix == ".pdf" and stored.read_bytes().startswith(b"%PDF-")
        assert b"PhoneMaker" not in stored.read_bytes()
        assert application.profile.data["email"] == "sara.ali@example.com"


def test_without_ocr_an_image_cv_is_refused_with_a_clear_request(job_client, monkeypatch):
    monkeypatch.setenv("CV_OCR", "off")
    client, job_id, _ = job_client
    response = _apply(client, job_id, "cv.png", _photo("PNG"), "image/png")
    assert response.status_code == 422
    assert "text-based PDF or a Word file" in response.json()["detail"]
