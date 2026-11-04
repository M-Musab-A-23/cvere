"""The CV endpoint and the application timeline."""

import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Application, AuditLog
from backend.tests.helpers import login_as, make_user, new_open_job, seed_assessed

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    with TestClient(app) as client:
        yield client


@pytest.fixture
def application(client, tmp_path):
    job_id = new_open_job(client)
    application_id = seed_assessed(job_id, "Ada Best", [4, 4, 4, 4], stage="shortlisted")
    folder = tmp_path / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cv.pdf").write_bytes(PDF)
    with SessionLocal() as db:
        db.get(Application, application_id).cv_path = str(folder / "cv.pdf")
        db.commit()
    return application_id


def cv_views(application_id):
    with SessionLocal() as db:
        return db.query(AuditLog).filter_by(action="cv_viewed", entity_id=application_id).all()


def test_the_cv_is_served_inline_as_a_pdf_and_the_view_is_audited(client, application):
    response = client.get(f"/api/applications/{application}/cv")
    assert response.status_code == 200 and response.content == PDF
    assert response.headers["content-type"] == "application/pdf"
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("inline") and f"CV-{application:06d}.pdf" in disposition
    assert "Ada" not in disposition  # the file name is never the candidate's name
    assert response.headers["x-content-type-options"] == "nosniff"
    (view,) = cv_views(application)
    assert view.actor_email == "test.admin@example.com"


def test_recruiters_may_open_the_cv_and_interviewers_may_not(client, application):
    login_as(client, role="recruiter")
    assert client.get(f"/api/applications/{application}/cv").status_code == 200
    login_as(client, role="interviewer")
    assert client.get(f"/api/applications/{application}/cv").status_code == 403
    assert len(cv_views(application)) == 1  # the refused request left no view behind


def test_a_visitor_cannot_open_the_cv(client, application):
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        response = visitor.get(f"/api/applications/{application}/cv", headers={"Cookie": ""})
    assert response.status_code == 401


def test_a_missing_file_or_application_is_404(client, application):
    assert client.get("/api/applications/999999/cv").status_code == 404
    with SessionLocal() as db:
        db.get(Application, application).cv_path = "does-not-exist.pdf"
        db.commit()
    assert client.get(f"/api/applications/{application}/cv").status_code == 404


def test_a_file_outside_the_upload_folder_is_never_served(client, application, tmp_path):
    outside = tmp_path / "secret.pdf"
    outside.write_bytes(PDF)
    with SessionLocal() as db:
        db.get(Application, application).cv_path = str(outside)
        db.commit()
    assert client.get(f"/api/applications/{application}/cv").status_code == 404


# ---------- timeline ----------
def test_the_timeline_lists_this_applications_entries_in_order_as_sentences(client, application):
    job_id = None
    with SessionLocal() as db:
        job_id = db.get(Application, application).job_id
        for action, detail, actor in [
            ("application_created", {}, "candidate"),
            ("assessment_started", {"rubric_version": 1, "reassessment": False}, "Sara Khan"),
            ("verification_request", {"url": "https://example.com"}, "system"),
            ("candidate_shortlisted", {"reason": "Great project work"}, "Sara Khan"),
        ]:
            db.add(
                AuditLog(
                    actor=actor,
                    action=action,
                    entity_type="application",
                    entity_id=application,
                    detail=detail,
                )
            )
        db.add(
            AuditLog(
                actor="x", action="job_created", entity_type="job", entity_id=job_id, detail={}
            )
        )
        db.commit()
    texts = [e["text"] for e in client.get(f"/api/applications/{application}/timeline").json()]
    assert texts == [
        "Application received from the candidate",
        "Rubric v1 used for assessment by Sara Khan",
        "Shortlisted by Sara Khan: Great project work",
    ]


def test_the_timeline_shows_what_the_workspace_did(client, application):
    client.post(f"/api/applications/{application}/identity")
    client.get(f"/api/applications/{application}/cv")
    client.post(f"/api/applications/{application}/notes", json={"body": "Hello"})
    client.post(f"/api/applications/{application}/undo", json={})
    entries = client.get(f"/api/applications/{application}/timeline").json()
    assert [e["text"] for e in entries] == [
        "Identity shown by Test Admin",
        "Original CV opened by Test Admin",
        "Note added by Test Admin",
        "Shortlist undone by Test Admin",
    ]
    assert all(e["at"] for e in entries)


def test_interviewers_cannot_read_the_timeline(client, application):
    login_as(client, make_user("interviewer"))
    assert client.get(f"/api/applications/{application}/timeline").status_code == 403
