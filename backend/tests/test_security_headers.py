"""The security headers on every kind of response: the API, the PDFs the recruiter's pages frame,
the built front end and the documentation pages."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import security_headers
from backend.app.config import settings
from backend.app.db import SessionLocal
from backend.app.frontend import frontend_app
from backend.app.main import app
from backend.app.models import Application
from backend.tests.helpers import new_open_job, seed_assessed

from . import test_offers
from .test_offers import details

# The offer tests' fixtures: a logged-in client, an approved offer decision, a temporary letter
# folder.
client = test_offers.client
approved = test_offers.approved
offer_dir = test_offers.offer_dir

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def assert_common(response, hsts=True):
    headers = response.headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert headers["cross-origin-opener-policy"] == "same-origin"
    assert ("strict-transport-security" in headers) is hsts
    if hsts:
        assert headers["strict-transport-security"].startswith("max-age=31536000")


def directives(response) -> dict[str, str]:
    policy = response.headers["content-security-policy"]
    pairs = (part.strip().split(" ", 1) for part in policy.split(";") if part.strip())
    return {name: (rest[0] if rest else "") for name, *rest in pairs}


def test_api_responses_may_not_be_framed_or_load_anything(client):
    response = client.get("/api/health")
    assert_common(response)
    csp = directives(response)
    assert csp["default-src"] == "'none'" and csp["frame-ancestors"] == "'none'"
    assert response.headers["x-frame-options"] == "DENY"


def test_error_and_preflight_responses_carry_the_headers_too(client):
    assert_common(client.get("/api/applications/999999"))
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        assert_common(visitor.get("/api/auth/me"))  # 401


@pytest.mark.parametrize("host", ["localhost", "localhost:8000", "127.0.0.1:8000", "[::1]:8000"])
def test_no_hsts_on_localhost(client, host):
    assert_common(client.get("/api/health", headers={"host": host}), hsts=False)


def test_hsts_on_any_other_host(client):
    assert_common(client.get("/api/health", headers={"host": "cvere.example.org"}))


# ---------- the PDFs ----------
@pytest.fixture
def cv(client, tmp_path, monkeypatch):
    folder = tmp_path / "uploads"
    monkeypatch.setattr(settings, "upload_dir", str(folder))
    folder.mkdir()
    (folder / "cv.pdf").write_bytes(PDF)
    application_id = seed_assessed(new_open_job(client), "Ada Best", [4, 4, 4, 4])
    with SessionLocal() as db:
        db.get(Application, application_id).cv_path = str(folder / "cv.pdf")
        db.commit()
    return application_id


def assert_frameable_by_this_origin_only(response):
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    assert_common(response)
    csp = directives(response)
    assert csp["frame-ancestors"] == "'self'" and csp["default-src"] == "'none'"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["cache-control"] == "private, no-store"


def test_the_cv_opens_inline_in_the_candidate_page_frame(client, cv):
    response = client.get(f"/api/applications/{cv}/cv")
    assert_frameable_by_this_origin_only(response)
    assert response.headers["content-disposition"] == f'inline; filename="CV-{cv:06d}.pdf"'


def test_the_offer_preview_and_letter_open_inline_for_the_recruiter(client, approved):
    preview = client.post(
        f"/api/applications/{approved['application']}/offer/preview", json=details()
    )
    assert_frameable_by_this_origin_only(preview)
    assert preview.headers["content-disposition"] == 'inline; filename="offer-preview.pdf"'

    offer = client.post(
        f"/api/applications/{approved['application']}/offer", json=details()
    ).json()["offer"]
    letter = client.get(f"/api/offers/{offer['id']}/letter")
    assert_frameable_by_this_origin_only(letter)
    assert letter.headers["content-disposition"] == f'inline; filename="offer-{offer["id"]}.pdf"'


def test_the_candidate_downloads_the_letter_as_an_attachment(client, approved):
    client.post(f"/api/applications/{approved['application']}/offer", json=details())
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        letter = visitor.get(f"/api/public/applications/status/{approved['token']}/offer/letter")
    assert_frameable_by_this_origin_only(letter)
    assert letter.headers["content-disposition"] == 'attachment; filename="offer-letter.pdf"'


# ---------- the built front end and the documentation ----------
@pytest.fixture
def spa(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><script type="module" src="/assets/index.js"></script>'
    )
    (dist / "assets" / "index.js").write_text("console.log(1)")
    web = FastAPI()

    @web.get("/api/ping")
    def ping():
        return {"ok": True}

    web.mount("/", frontend_app(str(dist)))
    web.add_middleware(security_headers.SecurityHeadersMiddleware)
    return TestClient(web)


def test_the_front_end_gets_a_policy_without_inline_scripts(spa):
    response = spa.get("/")
    assert response.status_code == 200 and "text/html" in response.headers["content-type"]
    assert_common(response)
    csp = directives(response)
    assert csp["script-src"] == "'self'"
    assert "unsafe-inline" not in response.headers["content-security-policy"]
    assert csp["frame-ancestors"] == "'none'" and csp["frame-src"] == "'self' blob:"
    assert csp["base-uri"] == "'self'" and csp["form-action"] == "'self'"
    assert response.headers["x-frame-options"] == "DENY"
    assert spa.get("/assets/index.js").status_code == 200


def test_client_side_routes_get_the_page_and_unknown_api_paths_stay_404(spa):
    response = spa.get("/recruiter/jobs/3")
    assert response.status_code == 200 and "<script" in response.text
    assert spa.get("/api/ping").json() == {"ok": True}
    assert spa.get("/api/nothing-here").status_code == 404


def test_no_front_end_without_a_build(tmp_path):
    assert frontend_app(str(tmp_path)) is None


def test_the_documentation_pages_keep_working(client):
    response = client.get("/docs")
    assert response.status_code == 200
    assert "cdn.jsdelivr.net" in directives(response)["script-src"]
    assert directives(response)["frame-ancestors"] == "'none'"


def test_a_header_the_route_set_is_kept():
    headers = {"content-type": "application/json", "x-frame-options": "SAMEORIGIN"}
    from starlette.datastructures import MutableHeaders

    mutable = MutableHeaders(headers=headers)
    security_headers.security_headers({"path": "/x", "headers": []}, mutable)
    assert mutable["x-frame-options"] == "SAMEORIGIN"
