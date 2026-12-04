import json

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from agents.parsing import structure
from agents.parsing.extract import extract_text, extract_text_and_links
from agents.parsing.links import find_links
from agents.parsing.parse import parse_cv
from agents.parsing.schema import Profile
from backend.app.main import app

from .helpers import interrupt_job, new_open_job

CV_LINES = [
    "Jane Doe",
    "jane.doe@example.com | +92 300 1234567",
    "Education: BSc Computer Science, NUST, 2023",
    "Projects: see github.com/janedoe/cvere",
]


def make_pdf(path, lines=CV_LINES, link=None):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    for line in lines:
        pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    if link:
        pdf.cell(0, 8, "My portfolio", link=link, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))
    return str(path)


def test_find_links_normalises_classifies_and_dedupes():
    text = (
        "Mail jane@example.com. Code: GitHub.com/jane/repo, "
        "https://github.com/jane/repo/ and linkedin.com/in/jane."
    )
    links = find_links(text, ["https://doi.org/10.1/abc", "https://www.coursera.org/verify/XYZ"])
    by_url = {link.url: link.kind for link in links}
    assert by_url["https://github.com/jane/repo"] == "code_repository"
    assert by_url["https://linkedin.com/in/jane"] == "linkedin"
    assert by_url["https://doi.org/10.1/abc"] == "publication"
    assert by_url["https://www.coursera.org/verify/XYZ"] == "certificate"
    assert len(links) == 4
    assert not any("example.com" in u for u in by_url)


def test_bare_domains_need_known_host_or_path():
    assert find_links("Built with socket.io, node.js and next.js") == []
    assert [link.url for link in find_links("Code at github.com/user")] == [
        "https://github.com/user"
    ]
    assert [link.url for link in find_links("See myname.dev/portfolio")] == [
        "https://myname.dev/portfolio"
    ]
    assert [link.url for link in find_links("Uses https://socket.io today")] == [
        "https://socket.io"
    ]


def test_find_links_ignores_email_local_parts():
    assert find_links("Contact jane.me@example.com or john.doe@mail.co.uk") == []


def test_extract_text_and_annotation_links(tmp_path):
    path = make_pdf(tmp_path / "cv.pdf", link="https://behance.net/jane")
    text, uris = extract_text_and_links(path)
    assert "Jane Doe" in text
    assert "https://behance.net/jane" in uris
    assert "Jane Doe" in extract_text(path)


def test_extract_text_rejects_empty_pdf(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.output(str(tmp_path / "blank.pdf"))
    with pytest.raises(ValueError, match="No extractable text"):
        extract_text(str(tmp_path / "blank.pdf"))


def test_structure_uses_model_but_overrides_links(monkeypatch):
    reply = {
        "name": "Jane Doe",
        "skills": ["Python"],
        "links": [{"url": "https://fake.example", "kind": "other"}],
    }
    monkeypatch.setattr(structure.llm, "generate_json", lambda *a, **k: json.dumps(reply))
    profile = structure.structure_profile(
        "Jane Doe\njane@example.com\n+92 300 1234567\ngithub.com/jane"
    )
    assert profile.name == "Jane Doe"
    assert profile.skills == ["Python"]
    assert profile.email == "jane@example.com"
    assert profile.phone == "+92 300 1234567"
    assert [link.url for link in profile.links] == ["https://github.com/jane"]


def test_structure_retries_then_succeeds(monkeypatch):
    replies = iter(['{"education": "not a list"}', json.dumps({"name": "Jane"})])
    prompts = []

    def fake(prompt, system=None, **k):
        prompts.append(prompt)
        return next(replies)

    monkeypatch.setattr(structure.llm, "generate_json", fake)
    assert structure.structure_profile("Jane").name == "Jane"
    assert "invalid" in prompts[1]


def test_structure_falls_back_after_repeated_failures(monkeypatch, caplog):
    calls = []
    monkeypatch.setattr(structure.llm, "generate_json", lambda *a, **k: calls.append(1) or "{bad")
    profile = structure.structure_profile("Jane Doe\njane@example.com")
    assert len(calls) == 3
    assert profile.email == "jane@example.com"
    assert profile.name == "Jane Doe"
    assert profile.skills == []
    assert "Falling back" in caplog.text


def test_parse_cv_falls_back_when_model_unreachable(tmp_path):
    profile, text = parse_cv(make_pdf(tmp_path / "cv.pdf"))
    assert isinstance(profile, Profile)
    assert profile.email == "jane.doe@example.com"
    assert "Jane Doe" in text


@pytest.fixture
def job_client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.app.routers.applications.settings.upload_dir", str(tmp_path / "uploads")
    )
    with TestClient(app) as client:
        yield client, new_open_job(client), tmp_path


def apply(
    client, job_id, pdf_bytes, consent="true", filename="cv.pdf", email="Jane@Example.com", **extra
):
    return client.post(
        f"/api/jobs/{job_id}/applications",
        data={"full_name": "Jane Doe", "email": email, "consent": consent, **extra},
        files={"cv": (filename, pdf_bytes, "application/pdf")},
    )


@pytest.mark.usefixtures("real_background_tasks")
def test_upload_stores_profile_and_reuses_candidate(job_client):
    client, job_id, tmp_path = job_client
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    first = apply(client, job_id, pdf)
    assert first.status_code == 202, first.text
    assert (
        client.get(f"/api/applications/{first.json()['id']}").json()["profile"]["email"]
        == "jane.doe@example.com"
    )
    second = apply(client, new_open_job(client), pdf)
    assert second.json()["candidate_id"] == first.json()["candidate_id"]
    saved = list((tmp_path / "uploads").iterdir())
    assert len(saved) == 2 and all(p.name != "cv.pdf" for p in saved)

    from backend.app.db import SessionLocal
    from backend.app.models import Profile as ProfileRow

    with SessionLocal() as db:
        row = db.query(ProfileRow).filter_by(application_id=first.json()["id"]).one()
        assert "Jane Doe" in row.data["raw_text"]
        assert any(link["url"] == "https://github.com/janedoe/cvere" for link in row.links)


def test_upload_validation(job_client):
    client, job_id, tmp_path = job_client
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    assert apply(client, 99999, pdf).status_code == 404
    assert apply(client, job_id, pdf, consent="false").status_code == 422
    assert apply(client, job_id, b"not a pdf", filename="cv.txt").status_code == 400
    assert apply(client, job_id, b"%PDF-" + b"0" * (5 * 1024 * 1024)).status_code == 400


def audit_actions(application_id):
    from backend.app.db import SessionLocal
    from backend.app.models import AuditLog

    with SessionLocal() as db:
        rows = (
            db.query(AuditLog)
            .filter_by(entity_type="application", entity_id=application_id)
            .filter(~AuditLog.action.like("verification_%"))  # covered by test_verification_api
            .order_by(AuditLog.id)
            .all()
        )
        return [(r.action, r.detail) for r in rows]


@pytest.mark.usefixtures("real_background_tasks")
def test_model_unreachable_keeps_application_as_partial(job_client):
    client, job_id, tmp_path = job_client  # the test config points the model client at a dead port
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    response = apply(client, job_id, pdf)
    assert response.status_code == 202
    body = client.get(f"/api/applications/{response.json()['id']}").json()
    assert body["parse_status"] == "partial"
    assert body["parse_error"]
    assert body["profile"]["email"] == "jane.doe@example.com"
    assert "raw_text" not in body["profile"]
    actions = audit_actions(body["id"])
    assert [a for a, _ in actions] == ["application_created", "cv_parse_failed"]
    assert actions[1][1]["error"] == body["parse_error"]


@pytest.mark.usefixtures("real_background_tasks")
def test_successful_parse_logs_cv_parsed_and_get_returns_profile(job_client, monkeypatch):
    client, job_id, tmp_path = job_client
    monkeypatch.setattr(
        structure.llm,
        "generate_json",
        lambda *a, **k: json.dumps({"name": "Jane Doe", "skills": ["Python"]}),
    )
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    upload = apply(client, job_id, pdf)
    assert upload.status_code == 202
    created = upload.json()
    assert created["parse_status"] == "pending" and created["profile"] is None
    assert [a for a, _ in audit_actions(created["id"])] == ["application_created", "cv_parsed"]

    fetched = client.get(f"/api/applications/{created['id']}")
    assert fetched.status_code == 200
    body = fetched.json()
    assert body["parse_status"] == "parsed" and body["parse_error"] is None
    assert body["profile"]["skills"] == ["Python"]
    assert any(link["kind"] == "code_repository" for link in body["profile"]["links"])
    assert body["consent_given"] is True
    assert client.get("/api/applications/99999").status_code == 404


def test_unreadable_pdf_keeps_application_as_failed(job_client):
    client, job_id, _ = job_client
    response = apply(client, job_id, b"%PDF-1.4 this is not really a pdf")
    assert response.status_code == 202
    assert response.json()["parse_status"] == "failed"
    assert [a for a, _ in audit_actions(response.json()["id"])] == [
        "application_created",
        "cv_parse_failed",
    ]


@pytest.mark.usefixtures("real_background_tasks")
def test_unexpected_parser_error_keeps_application_as_failed(job_client, monkeypatch):
    client, job_id, tmp_path = job_client

    def boom(*args):
        raise RuntimeError("parser exploded")

    monkeypatch.setattr("backend.app.handlers.structure_profile_detailed", boom)
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    response = apply(client, job_id, pdf)
    assert response.status_code == 202
    body = client.get(f"/api/applications/{response.json()['id']}").json()
    assert body["parse_status"] == "failed"
    assert "parser exploded" in body["parse_error"]
    assert [a for a, _ in audit_actions(body["id"])] == ["application_created", "cv_parse_failed"]


def test_scanned_pdf_is_rejected_with_422(job_client, monkeypatch):
    monkeypatch.setenv("CV_OCR", "off")
    client, job_id, tmp_path = job_client
    blank = FPDF()
    blank.add_page()
    blank.output(str(tmp_path / "blank.pdf"))
    response = apply(client, job_id, open(tmp_path / "blank.pdf", "rb").read())
    assert response.status_code == 422
    assert "scanned image" in response.json()["detail"]
    assert not list((tmp_path / "uploads").iterdir())


def run_structure(monkeypatch, reply, text="Jane Doe", uris=None):
    monkeypatch.setattr(structure.llm, "generate_json", lambda *a, **k: json.dumps(reply))
    return structure.structure_profile(text, uris)


def test_empty_and_duplicate_entries_are_dropped(monkeypatch):
    edu = {"institution": "NUST", "degree": "BSc", "start": "2019"}
    reply = {
        "education": [edu, {"institution": None, "degree": " ", "start": "2019"}, dict(edu)],
        "experience": [{"title": None, "organization": None, "description": "x"}, {"title": "Dev"}],
        "projects": [{"name": ""}, {"name": "A"}],
        "publications": [{"venue": "V"}],
        "certifications": [{"issuer": "Coursera"}],
    }
    profile = run_structure(monkeypatch, reply)
    assert [e.institution for e in profile.education] == ["NUST"]
    assert [e.title for e in profile.experience] == ["Dev"]
    assert [p.name for p in profile.projects] == ["A"]
    assert profile.publications == [] and profile.certifications == []


def test_model_links_are_normalised_to_deterministic_or_nulled(monkeypatch):
    reply = {
        "projects": [
            {"name": "Alpha", "link": "github.com/jane/alpha"},
            {"name": "Beta", "link": "https://github.com/made/up"},
        ],
        "publications": [{"title": "P1", "link": "https://invented.example/paper"}],
    }
    text = "Jane\nhttps://github.com/jane/alpha/ and https://arxiv.org/abs/1"
    profile = run_structure(monkeypatch, reply, text)
    assert profile.projects[0].link == "https://github.com/jane/alpha"
    assert profile.projects[1].link is None
    # invented publication link is nulled, then the single publication gets the single arxiv link
    assert profile.publications[0].link == "https://arxiv.org/abs/1"


def test_single_certification_gets_the_certificate_link(monkeypatch):
    uris = ["https://www.coursera.org/account/accomplishments/verify/X1"]
    one = run_structure(monkeypatch, {"certifications": [{"name": "DL"}]}, uris=uris)
    assert one.certifications[0].link == uris[0]
    two = run_structure(
        monkeypatch, {"certifications": [{"name": "DL"}, {"name": "ML"}]}, uris=uris
    )
    assert [c.link for c in two.certifications] == [None, None]


def test_single_publication_gets_the_publication_link(monkeypatch):
    uris = ["https://doi.org/10.1/x"]
    profile = run_structure(monkeypatch, {"publications": [{"title": "T"}]}, uris=uris)
    assert profile.publications[0].link == uris[0]
    none = run_structure(monkeypatch, {"publications": [{"title": "T"}]})
    assert none.publications[0].link is None


def test_project_link_attached_only_when_name_is_in_path(monkeypatch):
    uris = ["https://github.com/jane/task-flow", "https://github.com/jane/other"]
    reply = {"projects": [{"name": "TaskFlow"}, {"name": "Unrelated"}]}
    profile = run_structure(monkeypatch, reply, uris=uris)
    assert profile.projects[0].link == "https://github.com/jane/task-flow"
    assert profile.projects[1].link is None


def test_bare_domain_rejected_when_first_segment_is_a_tech_name():
    assert find_links("Stack: React.js/Node.js and Next.js/Node.js") == []
    assert [link.url for link in find_links("See myname.dev/portfolio")] == [
        "https://myname.dev/portfolio"
    ]
    assert [link.url for link in find_links("Uses https://react.js/docs")] == [
        "https://react.js/docs"
    ]


def _project_link(name, url):
    from agents.parsing.links import classify
    from agents.parsing.schema import Link, Project

    profile = Profile(projects=[Project(name=name)], links=[Link(url=url, kind=classify(url))])
    structure.reconcile_links(profile)
    return profile.projects[0].link


def test_project_name_matches_whole_path_segment_only():
    assert _project_link("API", "https://github.com/user/rapid-api") is None
    assert _project_link("rapid", "https://github.com/user/rapid-api") is None
    assert (
        _project_link("cvere", "https://github.com/user/cvere") == "https://github.com/user/cvere"
    )
    assert (
        _project_link("Rapid API", "https://github.com/user/rapid-api")
        == "https://github.com/user/rapid-api"
    )


def _stale_application(client, job_id, tmp_path):
    from sqlalchemy import select

    from backend.app.db import SessionLocal
    from backend.app.models import Profile as ProfileRow

    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    app_id = apply(client, job_id, pdf).json()["id"]
    with SessionLocal() as db:
        row = db.scalars(select(ProfileRow).where(ProfileRow.application_id == app_id)).one()
        row.data = {**row.data, "parse_status": "pending", "parse_error": None}
        db.commit()
    return app_id


@pytest.mark.usefixtures("real_background_tasks")
def test_startup_recovery_fails_stale_parses_and_rubrics(job_client):
    from backend.app import queue_service
    from backend.app.db import SessionLocal
    from backend.app.handlers import recover
    from backend.app.models import AuditLog, Rubric, RubricStatus
    from backend.app.queue_service import INTERRUPTED

    client, job_id, tmp_path = job_client
    app_id = _stale_application(client, job_id, tmp_path)
    with SessionLocal() as db:
        rubric = Rubric(job_id=job_id, version=99, status=RubricStatus.generating)
        db.add(rubric)
        db.commit()
        rubric_id = rubric.id
    interrupt_job("parse", app_id)
    with SessionLocal() as db:
        queue_service.enqueue(db, "rubric", rubric_id)
        db.commit()
    interrupt_job("rubric", rubric_id)

    recover()

    body = client.get(f"/api/applications/{app_id}").json()
    assert body["parse_status"] == "failed" and body["parse_error"] == INTERRUPTED
    assert audit_actions(app_id)[-1] == (
        "cv_parse_failed",
        {"error": INTERRUPTED, "parse_status": "failed"},
    )
    with SessionLocal() as db:
        rubric = db.get(Rubric, rubric_id)
        assert rubric.status == RubricStatus.failed and rubric.error == INTERRUPTED
        entry = (
            db.query(AuditLog)
            .filter_by(entity_type="rubric", entity_id=rubric_id, action="rubric_generation_failed")
            .one()
        )
        assert entry.actor == "system"

    recover()  # nothing left to recover: no duplicate audit entries
    assert [a for a, _ in audit_actions(app_id)].count("cv_parse_failed") == 2


@pytest.mark.usefixtures("real_background_tasks")
def test_reparse_reruns_failed_and_partial_but_not_parsed(job_client, monkeypatch):
    client, job_id, tmp_path = job_client
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    app_id = apply(client, job_id, pdf).json()["id"]  # model unreachable: partial
    assert client.get(f"/api/applications/{app_id}").json()["parse_status"] == "partial"

    monkeypatch.setattr(
        structure.llm, "generate_json", lambda *a, **k: json.dumps({"name": "Jane Doe"})
    )
    response = client.post(f"/api/applications/{app_id}/reparse")
    assert response.status_code == 202
    assert response.json()["parse_status"] == "pending"
    body = client.get(f"/api/applications/{app_id}").json()
    assert body["parse_status"] == "parsed" and body["parse_error"] is None
    assert [a for a, _ in audit_actions(app_id)] == [
        "application_created",
        "cv_parse_failed",
        "cv_reparse_requested",
        "cv_parsed",
    ]

    assert client.post(f"/api/applications/{app_id}/reparse").status_code == 409
    assert client.post("/api/applications/99999/reparse").status_code == 404


@pytest.mark.usefixtures("real_background_tasks")
def test_reparse_failed_application_with_unreadable_pdf(job_client):
    client, job_id, _ = job_client
    app_id = apply(client, job_id, b"%PDF-1.4 this is not really a pdf").json()["id"]
    response = client.post(f"/api/applications/{app_id}/reparse")
    assert response.status_code == 202
    assert client.get(f"/api/applications/{app_id}").json()["parse_status"] == "failed"


def test_a_model_grade_is_written_as_the_number_alone():
    from agents.parsing.structure import _normalize_grade

    assert _normalize_grade("CGPA 3.41/4.00") == "3.41/4.00"
    assert _normalize_grade("GPA: 3.8") == "3.8"
    assert _normalize_grade("A+ Grade") == "A+"
    assert _normalize_grade("Percentage 85") == "Percentage 85"
