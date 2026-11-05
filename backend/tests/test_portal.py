"""Job lifecycle, public careers endpoints and the application status token."""

import hashlib
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Application, AuditLog, Job, JobStatus, Profile

from .helpers import new_open_job, open_job
from .test_parsing import apply, make_pdf


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.app.routers.applications.settings.upload_dir", str(tmp_path / "uploads")
    )
    with TestClient(app) as client:
        client.pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
        yield client


def draft_job(client, **fields):
    payload = {"title": "Engineer", "description": "Build things. " * 30, **fields}
    return client.post("/api/jobs", json=payload).json()["id"]


def set_job(job_id, **fields):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        for key, value in fields.items():
            setattr(job, key, value)
        db.commit()


def audit(action, entity_id):
    with SessionLocal() as db:
        return db.query(AuditLog).filter_by(action=action, entity_id=entity_id).count()


# ---------- lifecycle ----------
def test_new_job_is_a_draft_with_details(client):
    body = client.post(
        "/api/jobs",
        json={
            "title": "Intern",
            "description": "Learn.",
            "department": "Platform",
            "location": "Islamabad",
            "employment_type": "internship",
            "closes_at": "2099-01-31",
        },
    ).json()
    assert body["status"] == "draft" and body["published_at"] is None
    assert body["employment_type"] == "internship" and body["closes_at"] == "2099-01-31"
    bad = client.post(
        "/api/jobs", json={"title": "x", "description": "y", "employment_type": "casual"}
    )
    assert bad.status_code == 422


def test_publish_needs_an_approved_rubric(client):
    job_id = draft_job(client)
    blocked = client.post(f"/api/jobs/{job_id}/publish")
    assert blocked.status_code == 409 and "rubric" in blocked.json()["detail"]

    rubric_id = client.post(f"/api/jobs/{job_id}/rubric/generate").json()["id"]
    assert client.post(f"/api/jobs/{job_id}/publish").status_code == 409  # draft rubric only
    client.post(f"/api/rubrics/{rubric_id}/approve", json={"approved_by": "Sam"})

    published = client.post(f"/api/jobs/{job_id}/publish")
    assert published.status_code == 200
    assert published.json()["status"] == "open" and published.json()["published_at"]
    assert audit("job_published", job_id) == 1
    assert client.post(f"/api/jobs/{job_id}/publish").status_code == 409  # already open


def test_close_and_edit_rules(client):
    job_id = draft_job(client)
    assert client.post(f"/api/jobs/{job_id}/close").status_code == 409  # still a draft
    edit = {"title": "Senior Engineer", "description": "New text."}
    assert client.put(f"/api/jobs/{job_id}", json=edit).json()["title"] == "Senior Engineer"

    open_job(client, job_id)
    assert client.put(f"/api/jobs/{job_id}", json=edit).status_code == 409
    closed = client.post(f"/api/jobs/{job_id}/close")
    assert closed.json()["status"] == "closed" and audit("job_closed", job_id) == 1
    assert client.put(f"/api/jobs/{job_id}", json=edit).status_code == 409
    assert client.post(f"/api/jobs/{job_id}/publish").status_code == 409
    assert client.put("/api/jobs/99999", json=edit).status_code == 404


@pytest.mark.usefixtures("real_background_tasks")
def test_job_list_reports_application_counts(client):
    job_id = new_open_job(client)
    apply(client, job_id, client.pdf)
    rows = client.get(f"/api/jobs/{job_id}/applications").json()
    assert [r["candidate_name"] for r in rows] == ["Jane Doe"]
    assert rows[0]["parse_status"] in ("parsed", "partial") and "profile" not in rows[0]
    assert client.get("/api/jobs/99999/applications").status_code == 404
    row = next(j for j in client.get("/api/jobs").json() if j["id"] == job_id)
    assert row["application_count"] == 1


def test_apply_is_refused_unless_job_is_open_and_in_date(client):
    job_id = draft_job(client)
    assert apply(client, job_id, client.pdf).status_code == 409  # draft

    open_job(client, job_id)
    set_job(job_id, closes_at=date.today() - timedelta(days=1))
    assert apply(client, job_id, client.pdf).status_code == 409  # expired
    set_job(job_id, closes_at=date.today())  # closing day is still open
    assert apply(client, job_id, client.pdf).status_code == 202

    client.post(f"/api/jobs/{job_id}/close")
    assert apply(client, job_id, client.pdf, email="b@example.com").status_code == 409


# ---------- public endpoints ----------
def test_public_list_shows_open_jobs_newest_first(client):
    draft_id = draft_job(client, title="Hidden draft")
    closed_id = new_open_job(client, title="Hidden closed")
    client.post(f"/api/jobs/{closed_id}/close")
    expired_id = new_open_job(client, title="Hidden expired")
    set_job(expired_id, closes_at=date.today() - timedelta(days=1))
    older = new_open_job(client, title="Older", description="x" * 500)
    newer = new_open_job(client, title="Newer", department="Eng", location="Remote")
    with SessionLocal() as db:
        job = db.get(Job, older)
        job.published_at = job.published_at - timedelta(days=1)
        db.commit()

    listing = client.get("/api/public/jobs").json()
    ids = [j["id"] for j in listing]
    assert ids.index(newer) < ids.index(older)
    assert not {draft_id, closed_id, expired_id} & set(ids)
    card = next(j for j in listing if j["id"] == older)
    assert len(card["summary"]) == 200
    assert {"id", "title", "department", "location", "employment_type", "closes_at"} <= set(card)
    assert "description" not in card


def test_public_job_detail_shows_criteria_without_weights_or_anchors(client):
    job_id = new_open_job(client, title="Detail")
    response = client.get(f"/api/public/jobs/{job_id}")
    body = response.json()
    assert body["description"] == "Teach."
    assert body["retention_days"] == 180  # the apply form's consent text says it
    criteria = body["assessment_criteria"]
    assert criteria and all(set(c) == {"name", "description", "must_have"} for c in criteria)
    assert "weight" not in response.text and "anchors" not in response.text

    draft_id = draft_job(client)
    assert client.get(f"/api/public/jobs/{draft_id}").status_code == 404
    assert client.get("/api/public/jobs/99999").status_code == 404


# ---------- application form ----------
def test_application_returns_reference_and_one_time_token(client):
    job_id = new_open_job(client)
    response = apply(client, job_id, client.pdf, phone=" 0300 ")
    assert response.status_code == 202
    body = response.json()
    assert body["reference"].startswith("CV-") and len(body["status_token"]) >= 32

    with SessionLocal() as db:
        row = db.get(Application, body["id"])
        assert row.status_token_hash == hashlib.sha256(body["status_token"].encode()).hexdigest()
        assert row.status_token_hash != body["status_token"]
        assert row.consent_version == "v4" and row.consent_at is not None
        assert row.phone == "0300"
    assert "status_token" not in client.get(f"/api/applications/{body['id']}").json()


@pytest.mark.parametrize(
    "extra",
    [
        {"consent": "false"},
        {"email": "not-an-email"},
        {"linkedin_url": "not a url"},
        {"github_url": "nodots"},
        {"full_name": "  "},
    ],
)
def test_invalid_form_is_422(client, extra):
    job_id = new_open_job(client)
    data = {"full_name": "Jane", "email": "j@example.com", "consent": "true", **extra}
    response = client.post(
        f"/api/jobs/{job_id}/applications",
        data=data,
        files={"cv": ("cv.pdf", client.pdf, "application/pdf")},
    )
    assert response.status_code == 422, response.text


def test_missing_consent_field_is_422(client):
    job_id = new_open_job(client)
    response = client.post(
        f"/api/jobs/{job_id}/applications",
        data={"full_name": "Jane", "email": "j@example.com"},
        files={"cv": ("cv.pdf", client.pdf, "application/pdf")},
    )
    assert response.status_code == 422


def test_duplicate_email_is_409_case_insensitive(client):
    job_id = new_open_job(client)
    assert apply(client, job_id, client.pdf, email="Jane@Example.com").status_code == 202
    again = apply(client, job_id, client.pdf, email="  jane@EXAMPLE.com ")
    assert again.status_code == 409 and "already exists" in again.json()["detail"]
    assert apply(client, new_open_job(client), client.pdf).status_code == 202  # another job


def test_form_links_are_merged_and_deduplicated(client):
    job_id = new_open_job(client)
    response = apply(
        client,
        job_id,
        client.pdf,
        github_url="GitHub.com/janedoe/cvere/",  # also in the CV text
        linkedin_url="https://www.linkedin.com/in/jane",
        portfolio_url="https://jane.dev/work",
    )
    assert response.status_code == 202
    with SessionLocal() as db:
        links = db.query(Profile).filter_by(application_id=response.json()["id"]).one().links
    urls = [link["url"] for link in links]
    assert len(urls) == len(set(urls)) == 3
    assert {link["url"]: link["source"] for link in links} == {
        "https://github.com/janedoe/cvere": "form",
        "https://www.linkedin.com/in/jane": "form",
        "https://jane.dev/work": "form",
    }
    assert {link["kind"] for link in links} == {"code_repository", "linkedin", "portfolio"}


@pytest.mark.usefixtures("real_background_tasks")
def test_cv_links_keep_source_cv(client):
    job_id = new_open_job(client)
    response = apply(client, job_id, client.pdf, portfolio_url="https://jane.dev")
    with SessionLocal() as db:
        links = db.query(Profile).filter_by(application_id=response.json()["id"]).one().links
    assert {link["url"]: link["source"] for link in links} == {
        "https://jane.dev": "form",
        "https://github.com/janedoe/cvere": "cv",
    }


# ---------- status ----------
def test_status_token_returns_only_candidate_safe_fields(client):
    job_id = new_open_job(client, title="Status job")
    token = apply(client, job_id, client.pdf).json()["status_token"]
    response = client.get(f"/api/public/applications/status/{token}")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "job_title",
        "submitted_at",
        "stage_label",
        "interviews",
        "offer",
        "feedback",
        "review",
        "retention",
    }
    assert body["retention"]["retention_days"] == 180
    assert body["retention"]["delete_effect"] == "withdraw"
    assert "180 days after this job closes" in body["retention"]["text"]
    assert body["interviews"] == []
    assert body["job_title"] == "Status job" and body["stage_label"] == "Received"
    assert client.get("/api/public/applications/status/nope").status_code == 404


@pytest.mark.parametrize(
    "stage,label",
    [
        ("applied", "Received"),
        ("screened", "Under review"),
        ("shortlisted", "Under review"),
        ("interview_scheduled", "Interview"),
        ("interviewed", "Interview"),
        ("decided", "Decision made"),
        ("rejected", "Decision made"),
        ("decision_pending", "Under review"),
        ("on_hold", "Under review"),
        ("offered", "Offer made"),
        ("hired", "Offer accepted"),
        ("offer_declined", "Offer declined"),
        ("withdrawn", "Withdrawn"),
    ],
)
def test_stage_labels(client, stage, label):
    job_id = new_open_job(client)
    response = apply(client, job_id, client.pdf)
    with SessionLocal() as db:
        db.get(Application, response.json()["id"]).stage = stage
        db.commit()
    token = response.json()["status_token"]
    assert client.get(f"/api/public/applications/status/{token}").json()["stage_label"] == label


def test_job_status_enum_has_draft():
    assert JobStatus("draft") is JobStatus.draft
