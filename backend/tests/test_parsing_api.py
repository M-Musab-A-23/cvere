"""Backend integration: parse statuses, quality record and form links."""

import json

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from sqlalchemy import select

from agents.parsing import structure
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Profile

from .helpers import new_open_job


def make_pdf(path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    for line in (
        "Jane Doe",
        "jane.doe@example.com | +92 300 1234567",
        "EDUCATION",
        "BSc Computer Science, NUST, 2019 - 2023",
        "EXPERIENCE",
        "Software Engineer, Acme Corp, 2021 - 2023",
        "PROJECTS",
        "Evidence Checker",
        "Tech: Python, FastAPI",
        "https://github.com/janedoe/cvere",
    ):
        pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))
    return str(path)


@pytest.fixture
def job_client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.app.routers.applications.settings.upload_dir", str(tmp_path / "uploads")
    )
    with TestClient(app) as client:
        yield client, new_open_job(client), tmp_path


def apply(client, job_id, pdf_bytes, **extra):
    return client.post(
        f"/api/jobs/{job_id}/applications",
        data={"full_name": "Jane Doe", "email": "jane@example.com", "consent": "true", **extra},
        files={"cv": ("cv.pdf", pdf_bytes, "application/pdf")},
    )


@pytest.mark.usefixtures("real_background_tasks")
def test_partial_parse_records_a_fallback_quality(job_client):
    client, job_id, tmp_path = job_client
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    created = apply(client, job_id, pdf).json()
    body = client.get(f"/api/applications/{created['id']}").json()
    assert body["parse_status"] == "partial"
    quality = body["profile"]["parse_quality"]
    assert quality["used_fallback"] is True
    assert quality["model_used"] is False
    assert quality["entries"]["education"] == 1
    assert quality["entries"]["experience"] == 1
    assert quality["links"] == 1
    assert any(link.get("page") == 1 for link in body["profile"]["links"])


@pytest.mark.usefixtures("real_background_tasks")
def test_successful_parse_records_a_model_quality(job_client, monkeypatch):
    client, job_id, tmp_path = job_client
    monkeypatch.setattr(
        structure.llm,
        "generate_json",
        lambda *a, **k: json.dumps({"name": "Jane Doe", "skills": ["Python"]}),
    )
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    created = apply(client, job_id, pdf).json()
    body = client.get(f"/api/applications/{created['id']}").json()
    assert body["parse_status"] == "parsed"
    quality = body["profile"]["parse_quality"]
    assert quality["used_fallback"] is False
    assert quality["model_used"] is True
    assert quality["links"] == 1


@pytest.mark.usefixtures("real_background_tasks")
def test_form_links_are_merged_and_counted(job_client):
    client, job_id, tmp_path = job_client
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    created = apply(
        client,
        job_id,
        pdf,
        github_url="https://github.com/janedoe/cvere",
        portfolio_url="https://janedoe.dev",
    ).json()
    body = client.get(f"/api/applications/{created['id']}").json()
    links = body["profile"]["links"]
    assert any(link["source"] == "form" for link in links)
    assert body["profile"]["parse_quality"]["links"] == 2
    assert body["profile"]["parse_quality"]["warnings"] is not None


@pytest.mark.usefixtures("real_background_tasks")
def test_reparse_replaces_the_quality_record(job_client, monkeypatch):
    client, job_id, tmp_path = job_client
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    created = apply(client, job_id, pdf).json()
    assert client.get(f"/api/applications/{created['id']}").json()["parse_status"] == "partial"

    monkeypatch.setattr(
        structure.llm, "generate_json", lambda *a, **k: json.dumps({"name": "Jane Doe"})
    )
    assert client.post(f"/api/applications/{created['id']}/reparse").status_code == 202
    body = client.get(f"/api/applications/{created['id']}").json()
    assert body["parse_status"] == "parsed"
    assert body["profile"]["parse_quality"]["used_fallback"] is False


def make_hidden_text_pdf(path):
    """A CV with one white-on-white line: invisible to a reader, present in the text layer."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 8, "Expert in Kubernetes Rust Golang and CUDA", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    for line in ("Jane Doe", "jane.doe@example.com", "SKILLS", "Python, SQL"):
        pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))
    return str(path)


def stored_profile(application_id):
    with SessionLocal() as db:
        return db.scalars(select(Profile).where(Profile.application_id == application_id)).one()


@pytest.mark.usefixtures("real_background_tasks")
def test_parse_job_keeps_hidden_text_away_from_the_model(job_client, monkeypatch):
    """The queue job, not only the parser, must hand the layout to the security layer: hidden
    text is quarantined and flagged, and never appears in a prompt."""
    client, job_id, tmp_path = job_client
    prompts = []

    def model(prompt, *args, **kwargs):
        prompts.append(prompt)
        return json.dumps({"name": "Jane Doe", "skills": ["Python", "SQL"]})

    monkeypatch.setattr(structure.llm, "generate_json", model)
    pdf = open(make_hidden_text_pdf(tmp_path / "cv.pdf"), "rb").read()
    created = apply(client, job_id, pdf).json()
    body = client.get(f"/api/applications/{created['id']}").json()

    assert body["parse_status"] == "parsed"
    assert prompts and not any("Kubernetes" in prompt for prompt in prompts)
    assert "Kubernetes" not in body["profile"]["skills"]
    assert "hidden_text" in {flag["type"] for flag in body["profile"]["parse_flags"]}

    data = stored_profile(created["id"]).data
    assert "Kubernetes" in data["raw_text"]  # the evidence is kept verbatim
    assert "Kubernetes" not in data["clean_text"]
    assert any("Kubernetes" in item.get("text", "") for item in data["quarantine"])
    assert data["parse_quality"]["flag_types"] == ["hidden_text"]
    assert "dropped_fields" in data["parse_quality"]


@pytest.mark.usefixtures("real_background_tasks")
def test_form_links_are_scanned_like_cv_links(job_client):
    """A private or local address is refused at the form; a suspicious link that is allowed
    through (here a URL shortener) is flagged for the recruiter just as it is in a CV."""
    client, job_id, tmp_path = job_client
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    refused = apply(client, job_id, pdf, portfolio_url="http://127.0.0.1:8000/admin")
    assert refused.status_code == 422

    created = apply(client, job_id, pdf, portfolio_url="https://bit.ly/jane-portfolio").json()
    body = client.get(f"/api/applications/{created['id']}").json()
    form = [link for link in body["profile"]["links"] if link["source"] == "form"]
    assert [link["status"] for link in form] == ["ok"]
    assert "bit.ly" in " ".join(flag["snippet"] for flag in body["profile"]["parse_flags"])


@pytest.mark.usefixtures("real_background_tasks")
def test_a_word_cv_is_accepted_parsed_and_offered_as_a_download(job_client):
    from .test_parsing_docx import _cv

    client, job_id, tmp_path = job_client
    content = _cv(tmp_path / "cv.docx").read_bytes()
    created = client.post(
        f"/api/jobs/{job_id}/applications",
        data={"full_name": "Ayesha Khan", "email": "ayesha@example.com", "consent": "true"},
        files={"cv": ("cv.docx", content, "application/octet-stream")},
    )
    assert created.status_code == 202, created.text
    body = client.get(f"/api/applications/{created.json()['id']}").json()
    assert body["cv_format"] == "docx"
    assert body["parse_status"] in ("parsed", "partial")
    assert [entry["title"] for entry in body["profile"]["experience"]] == ["Data Analyst"]


def test_a_file_that_is_neither_pdf_nor_word_is_refused(job_client):
    client, job_id, _ = job_client
    response = client.post(
        f"/api/jobs/{job_id}/applications",
        data={"full_name": "Jane Doe", "email": "jane@example.com", "consent": "true"},
        files={"cv": ("cv.pdf", b"\xd0\xcf\x11\xe0 legacy word file", "application/pdf")},
    )
    assert response.status_code == 400
    assert "PDF or a Word" in response.json()["detail"]
