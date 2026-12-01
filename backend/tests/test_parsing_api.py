"""Backend integration: parse statuses, quality record and form links."""

import json

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from agents.parsing import structure
from backend.app.main import app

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
