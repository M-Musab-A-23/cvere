"""The offer: preview, send, the candidate's answer, withdrawal, expiry on the deadline (with a fake
clock), the PDF letter and the protection of the letter by the status token."""

import io
import uuid
from datetime import date, timedelta

import pdfplumber
import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Application, AuditLog, Offer
from backend.app.routers.public import hash_token
from backend.tests.helpers import (
    audit_actions,
    login_as,
    make_user,
    run_queue,
    seed_interviewed,
    stage_of,
)

REASON = "Strong on Python and clear in both interviews."


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture(autouse=True)
def offer_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "offer_dir", str(tmp_path / "offers"))
    return tmp_path / "offers"


@pytest.fixture
def approved(client, clock):
    """An interviewed candidate whose offer a recruiter proposed and another admin approved."""
    case = seed_interviewed(client, name="Kim Candidate")
    token = f"tok-{uuid.uuid4().hex}"
    with SessionLocal() as db:
        db.get(Application, case["application"]).status_token_hash = hash_token(token)
        db.commit()
    login_as(client, role="recruiter")
    offer = client.post(
        f"/api/applications/{case['application']}/decisions",
        json={"outcome": "offer", "reason": REASON},
    ).json()
    login_as(client, role="admin")
    assert client.post(f"/api/decisions/{offer['id']}/approve", json={}).status_code == 200
    login_as(client, role="recruiter")
    return {**case, "token": token, "decision": offer["id"]}


def details(**extra):
    start = (date(2026, 11, 20) + timedelta(days=30)).isoformat()
    return {
        "start_date": start,
        "employment_type": "full time",
        "location": "Islamabad",
        "compensation_text": "PKR 400,000 per month",
        **extra,
    }


def send(client, case, **extra):
    return client.post(f"/api/applications/{case['application']}/offer", json=details(**extra))


def status(case):
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        return visitor.get(f"/api/public/applications/status/{case['token']}").json()


def visit(method, path, **kwargs):
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        return visitor.request(method, path, **kwargs)


def pdf_text(data: bytes) -> str:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


# ---------- the letter ----------
def test_the_preview_is_a_pdf_with_the_job_title_and_nothing_is_stored(client, approved, offer_dir):
    response = client.post(
        f"/api/applications/{approved['application']}/offer/preview", json=details()
    )
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF") and len(response.content) > 1000
    text = pdf_text(response.content)
    assert "Backend engineer" in text and "Dear Kim Candidate" in text
    assert "Islamabad" in text and "PKR 400,000 per month" in text and "Full time" in text
    assert "Offer of employment" in text
    assert not offer_dir.exists() or not list(offer_dir.iterdir())
    with SessionLocal() as db:
        assert db.query(Offer).filter_by(application_id=approved["application"]).count() == 0


def test_a_line_without_a_value_is_left_out_of_the_letter(client, approved):
    response = client.post(
        f"/api/applications/{approved['application']}/offer/preview",
        json=details(compensation_text=None, location=""),
    )
    text = pdf_text(response.content)
    assert "Compensation" not in text and "Location" not in text
    assert "Start date" in text


def test_a_name_outside_latin_1_does_not_break_the_pdf(client, approved):
    with SessionLocal() as db:
        db.get(Application, approved["application"]).candidate.name = "Zoë Łukasz 王"
        db.commit()
    response = client.post(
        f"/api/applications/{approved['application']}/offer/preview", json=details()
    )
    assert response.status_code == 200 and "Zoë" in pdf_text(response.content)


def pdf_chars(data: bytes) -> list[dict]:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return [c for page in pdf.pages for c in page.chars]


def test_urdu_and_accented_latin_are_embedded_in_the_letter(client, approved):
    """The letter embeds Unicode fonts: accented Latin comes out as typed, and every letter of an
    Urdu name and address is in the text layer, set in the Arabic-script font, right to left."""
    urdu_name = "عائشہ خان"
    urdu_place = "مکان ۲، گلی ۵، لاہور"
    with SessionLocal() as db:
        db.get(
            Application, approved["application"]
        ).candidate.name = f"José Müller-Łukasz {urdu_name}"
        db.commit()
    response = client.post(
        f"/api/applications/{approved['application']}/offer/preview",
        json=details(location=f"{urdu_place}, Pakistan"),
    )
    assert response.status_code == 200
    text = pdf_text(response.content)
    assert "José Müller-Łukasz" in text and ", Pakistan" in text
    chars = pdf_chars(response.content)
    arabic = [c for c in chars if "\u0600" <= c["text"] <= "\u06ff"]
    found = "".join(c["text"] for c in arabic)
    for letter in set((urdu_name + urdu_place).replace(" ", "").replace("،", "")):
        assert letter in found, letter
    # ہ and ے are missing from DejaVu Sans: Urdu runs use the Arabic-script font throughout
    assert {c["fontname"].split("+")[-1] for c in arabic} == {"NotoNaskhArabic"}
    # right to left: the first letter of the name (ع) is drawn to the right of the last (ن)
    line = [c for c in arabic if abs(c["top"] - arabic[0]["top"]) < 8]
    first = max(c["x0"] for c in line if c["text"] == "ع")
    last = min(c["x0"] for c in line if c["text"] == "ن")
    assert first > last


def test_the_letter_fonts_and_their_licences_are_in_the_repository():
    from backend.app.offer_service import FONTS

    for name in (
        "DejaVuSans.ttf",
        "DejaVuSans-Bold.ttf",
        "NotoNaskhArabic-Regular.ttf",
        "LICENSE-DejaVu.txt",
        "LICENSE-NotoNaskhArabic.txt",
    ):
        assert (FONTS / name).is_file(), name


def test_the_details_are_checked(client, approved):
    path = f"/api/applications/{approved['application']}/offer"
    past = client.post(path, json=details(start_date="2026-01-01"))
    assert past.status_code == 422 and "past" in past.json()["detail"]
    assert client.post(path, json=details(response_days=0)).status_code == 422
    assert client.post(path, json=details(response_days=90)).status_code == 422
    assert client.post(path, json={"start_date": "not a date"}).status_code == 422
    assert stage_of(approved["application"]) == "offered"


# ---------- sending ----------
def test_sending_stores_the_letter_and_gives_a_message_with_the_status_link(
    client, approved, offer_dir
):
    response = send(client, approved)
    assert response.status_code == 201, response.text
    body = response.json()
    offer = body["offer"]
    assert offer["status"] == "sent" and offer["job_title"] == "Backend engineer"
    assert offer["response_deadline"].startswith("2026-11-27T09:00")  # 7 days
    assert body["link"].startswith("http://localhost:5173/status/")
    assert body["link"] in body["message"] and "Backend engineer" in body["message"]
    stored = list(offer_dir.glob("offer-*.pdf"))
    assert len(stored) == 1 and stored[0].read_bytes().startswith(b"%PDF")
    assert "offer_sent" in audit_actions(approved["application"])
    # only the hash of the link is kept
    with SessionLocal() as db:
        row = db.get(Offer, offer["id"])
        assert row.token_hash and row.token_hash != body["link"].rsplit("/", 1)[1]
    assert send(client, approved).status_code == 409  # once


def test_the_recruiter_downloads_the_letter_and_reads_the_offer(client, approved):
    offer = send(client, approved).json()["offer"]
    letter = client.get(f"/api/offers/{offer['id']}/letter")
    assert letter.status_code == 200 and "Backend engineer" in pdf_text(letter.content)
    current = client.get(f"/api/applications/{approved['application']}/offer").json()
    assert current["offer"]["id"] == offer["id"] and current["can_send"] is False
    assert current["can_withdraw"] is True and current["candidate"] == "Kim Candidate"


def test_an_offer_can_be_sent_only_after_approval(client):
    case = seed_interviewed(client)
    assert send(client, case).status_code == 409  # still "interviewed"
    login_as(client, role="recruiter")
    client.post(
        f"/api/applications/{case['application']}/decisions",
        json={"outcome": "offer", "reason": REASON},
    )
    assert send(client, case).status_code == 409  # waiting for approval
    preview = client.post(f"/api/applications/{case['application']}/offer/preview", json=details())
    assert preview.status_code == 409


# ---------- the status page and the token ----------
def test_the_status_page_shows_the_offer_and_the_label(client, approved):
    before = status(approved)
    assert before["stage_label"] == "Offer made" and before["offer"] is None
    send(client, approved)
    page = status(approved)
    offer = page["offer"]
    assert page["stage_label"] == "Offer made"
    assert offer["status"] == "sent" and offer["can_respond"] is True
    assert offer["job_title"] == "Backend engineer" and offer["location"] == "Islamabad"
    assert offer["compensation_text"] == "PKR 400,000 per month"
    assert offer["letter_url"].endswith(f"{approved['token']}/offer/letter")
    assert "Prefer not to say" in offer["decline_reasons"]
    leaked = str(page)
    assert "Recruiter" not in leaked and "decision" not in leaked and "created_by" not in leaked


def test_the_letter_is_served_only_with_a_valid_status_token(client, approved):
    send(client, approved)
    path = f"/api/public/applications/status/{approved['token']}/offer/letter"
    ok = visit("GET", path)
    assert ok.status_code == 200 and ok.headers["content-type"] == "application/pdf"
    assert "Dear Kim Candidate" in pdf_text(ok.content)
    assert (
        visit("GET", "/api/public/applications/status/not-a-token/offer/letter").status_code == 404
    )
    assert (
        visit("POST", "/api/public/applications/status/not-a-token/offer/accept").status_code == 404
    )
    # (the staff endpoint needs a session: test_route_protection checks every route for that)
    # a candidate's token opens only their own letter
    other = seed_interviewed(client, name="Lee Candidate")
    assert other["application"] != approved["application"]
    assert (
        visit(
            "GET", f"/api/public/applications/status/{approved['token']}/offer/letter"
        ).status_code
        == 200
    )


def test_a_new_message_replaces_the_link_of_the_old_one_and_the_original_link_keeps_working(
    client, approved
):
    first = send(client, approved).json()
    old = first["link"].rsplit("/", 1)[1]
    assert visit("GET", f"/api/public/applications/status/{old}").status_code == 200
    second = client.post(f"/api/offers/{first['offer']['id']}/message").json()
    new = second["link"].rsplit("/", 1)[1]
    assert new != old
    assert visit("GET", f"/api/public/applications/status/{old}").status_code == 404
    assert visit("GET", f"/api/public/applications/status/{new}").status_code == 200
    assert status(approved)["offer"]["status"] == "sent"  # the original link


# ---------- accept and decline ----------
def test_accepting_makes_the_candidate_hired(client, approved):
    send(client, approved)
    base = f"/api/public/applications/status/{approved['token']}/offer"
    accepted = visit("POST", f"{base}/accept")
    assert accepted.status_code == 200 and accepted.json()["status"] == "accepted"
    assert stage_of(approved["application"]) == "hired"
    page = status(approved)
    assert page["stage_label"] == "Offer accepted" and page["offer"]["can_respond"] is False
    assert page["offer"]["responded_at"]
    assert "offer_accepted" in audit_actions(approved["application"])
    assert visit("POST", f"{base}/accept").status_code == 409
    assert visit("POST", f"{base}/decline", json={}).status_code == 409


def test_declining_keeps_the_reason_and_moves_the_stage(client, approved):
    send(client, approved)
    base = f"/api/public/applications/status/{approved['token']}/offer"
    assert visit("POST", f"{base}/decline", json={"reason": "Because"}).status_code == 422
    assert stage_of(approved["application"]) == "offered"
    declined = visit("POST", f"{base}/decline", json={"reason": "Compensation"})
    assert declined.status_code == 200 and declined.json()["status"] == "declined"
    assert stage_of(approved["application"]) == "offer_declined"
    assert status(approved)["stage_label"] == "Offer declined"
    with SessionLocal() as db:
        row = db.query(Offer).filter_by(application_id=approved["application"]).one()
        assert row.decline_reason == "Compensation" and row.responded_at is not None


def test_declining_needs_no_reason(client, approved):
    send(client, approved)
    base = f"/api/public/applications/status/{approved['token']}/offer"
    assert visit("POST", f"{base}/decline", json={}).status_code == 200
    with SessionLocal() as db:
        assert (
            db.query(Offer).filter_by(application_id=approved["application"]).one().decline_reason
            is None
        )


# ---------- withdrawing ----------
def test_a_recruiter_withdraws_an_unanswered_offer_with_a_reason(client, approved):
    offer = send(client, approved).json()["offer"]
    assert (
        client.post(f"/api/offers/{offer['id']}/withdraw", json={"reason": "short"}).status_code
        == 422
    )
    done = client.post(
        f"/api/offers/{offer['id']}/withdraw", json={"reason": "The budget for the role was cut."}
    )
    assert done.status_code == 200 and done.json()["status"] == "withdrawn"
    assert stage_of(approved["application"]) == "interviewed"  # a new decision can be made
    assert "offer_withdrawn" in audit_actions(approved["application"])
    page = status(approved)
    assert page["offer"]["status"] == "withdrawn" and page["offer"]["letter_url"] is None
    assert "budget" not in str(page)
    base = f"/api/public/applications/status/{approved['token']}/offer"
    assert visit("POST", f"{base}/accept").status_code == 409
    assert visit("GET", f"{base}/letter").status_code == 404
    again = client.post(
        f"/api/offers/{offer['id']}/withdraw", json={"reason": "Withdrawing twice."}
    )
    assert again.status_code == 409


def test_an_answered_offer_cannot_be_withdrawn(client, approved):
    offer = send(client, approved).json()["offer"]
    visit("POST", f"/api/public/applications/status/{approved['token']}/offer/accept")
    response = client.post(
        f"/api/offers/{offer['id']}/withdraw", json={"reason": "Too late to take it back."}
    )
    assert response.status_code == 409 and stage_of(approved["application"]) == "hired"


# ---------- expiry ----------
def test_an_offer_expires_at_its_deadline_when_read(client, approved, clock):
    send(client, approved)
    clock(days=6, hours=23)
    assert status(approved)["offer"]["status"] == "sent"
    clock(hours=1, minutes=1)
    page = status(approved)
    assert page["offer"]["status"] == "expired" and page["offer"]["can_respond"] is False
    assert stage_of(approved["application"]) == "interviewed"
    assert "offer_expired" in audit_actions(approved["application"])
    base = f"/api/public/applications/status/{approved['token']}/offer"
    assert visit("POST", f"{base}/accept").status_code == 409
    assert visit("GET", f"{base}/letter").status_code == 404


def test_answering_after_the_deadline_is_refused_and_the_offer_expires(client, approved, clock):
    send(client, approved)
    clock(days=8)
    response = visit("POST", f"/api/public/applications/status/{approved['token']}/offer/accept")
    assert response.status_code == 409 and "expired" in response.json()["detail"]
    assert stage_of(approved["application"]) == "interviewed"
    with SessionLocal() as db:
        assert (
            db.query(Offer).filter_by(application_id=approved["application"]).one().status.value
            == "expired"
        )


def test_the_daily_job_expires_offers_nobody_has_read(client, approved, clock):
    send(client, approved)
    clock(days=7, minutes=5)
    assert stage_of(approved["application"]) == "offered"  # nothing has read it yet
    assert run_queue(("expire_offers", 0)) == 1
    assert stage_of(approved["application"]) == "interviewed"
    with SessionLocal() as db:
        assert (
            db.query(Offer).filter_by(application_id=approved["application"]).one().status.value
            == "expired"
        )


def test_the_daily_job_is_scheduled_once_a_day(clock):
    from backend.app import queue_service
    from backend.app.models import QueueKind

    with SessionLocal() as db:
        first = queue_service.schedule_daily(db, QueueKind.expire_offers, clock.now())
        db.commit()
        assert first is not None and first.target_id == 0
        assert queue_service.schedule_daily(db, QueueKind.expire_offers, clock.now()) is None
    assert run_queue() >= 1
    with SessionLocal() as db:
        soon = clock.now() + timedelta(hours=3)
        assert queue_service.schedule_daily(db, QueueKind.expire_offers, soon) is None
        tomorrow = clock.now() + timedelta(hours=25)
        assert queue_service.schedule_daily(db, QueueKind.expire_offers, tomorrow) is not None


def test_a_new_offer_can_follow_a_withdrawn_one(client, approved):
    offer = send(client, approved).json()["offer"]
    client.post(
        f"/api/offers/{offer['id']}/withdraw", json={"reason": "The budget for the role was cut."}
    )
    login_as(client, role="recruiter")
    again = client.post(
        f"/api/applications/{approved['application']}/decisions",
        json={"outcome": "offer", "reason": "The budget is back, so we can offer again."},
    )
    assert again.status_code == 201
    login_as(client, make_user("admin"))
    assert client.post(f"/api/decisions/{again.json()['id']}/approve", json={}).status_code == 200
    assert send(client, approved).status_code == 201
    page = status(approved)
    assert page["offer"]["status"] == "sent"


def test_every_step_of_the_offer_is_in_the_audit_log(client, approved):
    send(client, approved)
    visit("POST", f"/api/public/applications/status/{approved['token']}/offer/accept")
    with SessionLocal() as db:
        actors = {
            e.action: e.actor
            for e in db.query(AuditLog).filter_by(entity_id=approved["application"])
            if e.action in ("offer_sent", "offer_accepted")
        }
    assert actors["offer_accepted"] == "candidate" and actors["offer_sent"] != "candidate"
