"""Error responses: 422 without the submitted values, a plain 500, no file system paths, and the
request body size limit."""

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.errors import BodySizeLimitMiddleware, redact_paths
from backend.app.main import app

from .helpers import new_open_job
from .test_parsing import apply, make_pdf


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


# ---------- 422 ----------
@pytest.mark.usefixtures("anonymous")
def test_validation_errors_do_not_echo_the_submitted_values(client):
    response = client.post(
        "/api/auth/login", json={"email": ["not", "a", "string"], "password": 12345678901234}
    )
    assert response.status_code == 422
    problems = response.json()["detail"]
    assert problems and all(set(p) == {"loc", "msg", "type"} for p in problems)
    assert "12345678901234" not in response.text and "input" not in response.text
    assert problems[0]["loc"][0] == "body"


def test_a_malformed_json_body_is_a_422_too(client):
    response = client.post(
        "/api/users", content=b"{not json", headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    assert all(set(p) == {"loc", "msg", "type"} for p in response.json()["detail"])


def test_a_bad_path_parameter_is_a_422(client):
    response = client.get("/api/applications/not-a-number")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "application_id"]


# ---------- 500 ----------
def test_an_unexpected_error_is_a_plain_500_with_the_security_headers(client, monkeypatch, caplog):
    def boom():
        raise RuntimeError("cannot read /srv/cvere/secret/config.toml")

    monkeypatch.setattr("backend.app.main.llm.is_available", boom)
    response = client.get("/api/health")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "srv" not in response.text and "Traceback" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "content-security-policy" in response.headers
    assert "RuntimeError" in caplog.text  # the server log keeps the traceback


# ---------- paths ----------
@pytest.mark.parametrize(
    "text",
    [
        "FileNotFoundError: [Errno 2] No such file: '/home/ci/cvere/data/uploads/a.pdf'",
        r"PermissionError: C:\Users\Jane Doe\cvere\data\uploads\a.pdf",
        r"cannot open \\fileserver\share\cv.pdf",
        "missing data/uploads/1b4e28ba-2fa1-11d2-883f-0016d3cca427.pdf",
        "error in /usr/lib/python3.13/site-packages/pdfminer/psparser.py line 3",
    ],
)
def test_redact_paths_removes_file_system_paths(text):
    redacted = redact_paths(text)
    assert "[path]" in redacted
    for part in ("home", "Users", "Doe", "fileserver", "uploads", "site-packages", ".py"):
        assert part not in redacted, redacted


@pytest.mark.parametrize(
    "text",
    [
        "See https://github.com/janedoe/cvere/tree/main for the code",
        "Use /api/applications/3/cv to open it",
        "The offer is withdrawn",
        "Score 3/4 on the rubric",
    ],
)
def test_redact_paths_leaves_urls_and_ordinary_text(text):
    assert redact_paths(text) == text


@pytest.fixture
def job(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    return new_open_job(client), open(make_pdf(tmp_path / "cv.pdf"), "rb").read()


def test_an_error_detail_never_carries_a_path(client, job, monkeypatch):
    job_id, pdf = job

    def unreadable(path, **_):
        raise ValueError(f"No extractable text in {path}")

    monkeypatch.setattr("backend.app.routers.applications.extract_text_and_links", unreadable)
    response = apply(client, job_id, pdf)
    assert response.status_code == 422
    assert "uploads" not in response.text and ".pdf" not in response.text
    assert "[path]" in response.json()["detail"]


def test_a_stored_parse_error_never_carries_a_path(client, job, monkeypatch):
    job_id, pdf = job

    def unreadable(path, **_):
        raise OSError(f"[Errno 5] Input/output error: '{path}'")

    monkeypatch.setattr("backend.app.routers.applications.extract_text_and_links", unreadable)
    response = apply(client, job_id, pdf)
    assert response.status_code == 202
    detail = client.get(f"/api/applications/{response.json()['id']}").json()
    assert detail["parse_status"] == "failed"
    assert detail["parse_error"].startswith("OSError") and "uploads" not in detail["parse_error"]


# ---------- body size ----------
@pytest.fixture
def small():
    web = FastAPI()

    @web.post("/echo")
    async def echo(request: Request):
        return {"size": len(await request.body())}

    web.add_middleware(BodySizeLimitMiddleware, max_bytes=100)
    return TestClient(web)


def test_a_body_over_the_limit_is_refused(small):
    assert small.post("/echo", content=b"x" * 100).json() == {"size": 100}
    response = small.post("/echo", content=b"x" * 101)
    assert response.status_code == 413 and "too large" in response.json()["detail"]


def test_a_chunked_body_over_the_limit_is_refused_once_it_passes_the_limit(small):
    def chunks():
        for _ in range(10):
            yield b"x" * 50

    response = small.post("/echo", content=chunks())
    assert response.status_code == 413


def test_a_bad_content_length_is_refused(small):
    response = small.post("/echo", content=b"x", headers={"content-length": "lots"})
    assert response.status_code in (400, 413)


def test_the_app_refuses_an_application_larger_than_the_limit(client, job):
    job_id, _ = job
    response = apply(client, job_id, b"%PDF-" + b"0" * settings.max_request_bytes)
    assert response.status_code == 413
    assert response.headers["x-content-type-options"] == "nosniff"
