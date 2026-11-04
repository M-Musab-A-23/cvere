"""Recruiter notes: who may write, edit and delete them, and who can never see them."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import AuditLog, Note
from backend.tests.helpers import (
    add_stage,
    application_job,
    assigned_interviewer,
    invite_direct,
    login_as,
    make_user,
    new_open_job,
    seed_assessed,
)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def application(client):
    job_id = new_open_job(client)
    return seed_assessed(job_id, "Ada Best", [4, 4, 4, 4], stage="shortlisted")


def url(application_id, note_id=None):
    base = f"/api/applications/{application_id}/notes"
    return base if note_id is None else f"{base}/{note_id}"


def actions(application_id):
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter_by(entity_id=application_id, entity_type="application")
        return [
            (r.action, r.detail.get("note_id"), r.actor_user_id) for r in rows.order_by(AuditLog.id)
        ]


def test_add_and_list_notes_newest_first(client, application):
    me = login_as(client, make_user("recruiter", name="Sara Khan"))
    first = client.post(url(application), json={"body": "  Strong on SQL.  "})
    assert first.status_code == 201
    note = first.json()
    assert note["body"] == "Strong on SQL." and note["author_name"] == "Sara Khan"
    assert note["visibility"] == "team" and note["edited_at"] is None
    assert note["can_edit"] and note["can_delete"]
    client.post(url(application), json={"body": "Follow up on the project."})
    listed = client.get(url(application)).json()
    assert [n["body"] for n in listed] == ["Follow up on the project.", "Strong on SQL."]
    assert ("note_added", note["id"], me["id"]) in actions(application)


def test_length_and_emptiness_are_checked(client, application):
    assert client.post(url(application), json={"body": "x" * 2000}).status_code == 201
    assert client.post(url(application), json={"body": "x" * 2001}).status_code == 422
    for body in ("", "   "):
        assert client.post(url(application), json={"body": body}).status_code == 422


def test_only_the_author_edits_a_note_and_the_edit_time_is_set(client, application):
    author = login_as(client, make_user("recruiter"))
    note = client.post(url(application), json={"body": "First thought"}).json()
    edited = client.patch(url(application, note["id"]), json={"body": "Second thought"})
    assert edited.status_code == 200
    assert edited.json()["body"] == "Second thought" and edited.json()["edited_at"]

    for who in (make_user("recruiter"), make_user("admin")):
        login_as(client, who)
        refused = client.patch(url(application, note["id"]), json={"body": "Mine now"})
        assert refused.status_code == 403
        listed = client.get(url(application)).json()[0]
        assert listed["body"] == "Second thought" and listed["can_edit"] is False
    assert ("note_edited", note["id"], author["id"]) in actions(application)


def test_the_author_and_an_admin_delete_but_another_recruiter_cannot(client, application):
    login_as(client, make_user("recruiter"))
    note = client.post(url(application), json={"body": "Remove me"}).json()
    login_as(client, make_user("recruiter"))
    assert client.delete(url(application, note["id"])).status_code == 403
    assert client.get(url(application)).json()[0]["can_delete"] is False
    admin = login_as(client, make_user("admin"))
    assert client.get(url(application)).json()[0]["can_delete"] is True
    assert client.delete(url(application, note["id"])).status_code == 204
    assert client.get(url(application)).json() == []
    assert ("note_deleted", note["id"], admin["id"]) in actions(application)

    login_as(client, make_user("recruiter"))
    own = client.post(url(application), json={"body": "Mine"}).json()
    assert client.delete(url(application, own["id"])).status_code == 204


def test_a_note_belongs_to_its_application(client, application):
    login_as(client, make_user("recruiter"))
    note = client.post(url(application), json={"body": "Here"}).json()
    other = seed_assessed(new_open_job(client), "Bo Other", [3, 3, 3, 3])
    assert client.patch(url(other, note["id"]), json={"body": "x"}).status_code == 404
    assert client.delete(url(other, note["id"])).status_code == 404
    assert client.get(url(999999)).status_code == 404
    assert client.post(url(999999), json={"body": "x"}).status_code == 404


def test_interviewers_note_invited_candidates_only(client, application):
    job = application_job(application)
    screened = seed_assessed(job, "Cy Screened", [3, 3, 3, 3], stage="screened")
    interviewer = assigned_interviewer(job)
    invite_direct(application, add_stage(job, [interviewer["id"]]))
    login_as(client, interviewer)
    assert client.post(url(application), json={"body": "Asked about testing."}).status_code == 201
    assert client.get(url(screened)).status_code == 404
    assert client.post(url(screened), json={"body": "x"}).status_code == 404


def test_the_candidates_status_page_does_not_carry_notes(client, application):
    from backend.app.models import Application
    from backend.app.routers.public import hash_token

    login_as(client, make_user("recruiter"))
    client.post(url(application), json={"body": "SECRET-NOTE-TEXT"})
    token = f"note-test-token-{application}"
    with SessionLocal() as db:
        db.get(Application, application).status_token_hash = hash_token(token)
        db.commit()
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        response = visitor.get(f"/api/public/applications/status/{token}")
    assert response.status_code == 200 and "SECRET-NOTE-TEXT" not in response.text


def test_notes_are_never_read_by_anything_that_builds_a_prompt():
    root = Path(__file__).resolve().parents[2]
    sources = list((root / "agents").rglob("*.py")) + [
        root / "backend/app/assessment_service.py",
        root / "backend/app/llm.py",
    ]
    for path in sources:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\bNote\b|models import[^\n]*\bNote\b", text), path


def test_the_note_table_holds_what_the_api_returned(client, application):
    login_as(client, make_user("recruiter"))
    note = client.post(url(application), json={"body": "Stored"}).json()
    with SessionLocal() as db:
        row = db.get(Note, note["id"])
        assert row.body == "Stored" and row.visibility.value == "team"
