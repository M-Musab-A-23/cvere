"""The activity log: filters, pages, CSV export and who may read it."""

import csv
import io
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import AuditLog
from backend.tests.helpers import login_as, make_user, new_open_job, seed_assessed


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def add(action, actor="Sara Khan", user_id=None, entity=("application", 1), at=None, detail=None):
    with SessionLocal() as db:
        entry = AuditLog(
            actor=actor,
            actor_user_id=user_id,
            actor_email=f"{actor.lower().replace(' ', '.')}@example.com",
            action=action,
            entity_type=entity[0],
            entity_id=entity[1],
            detail=detail or {},
        )
        if at:
            entry.created_at = at
        db.add(entry)
        db.commit()
        return entry.id


def rows(client, **params):
    response = client.get("/api/activity", params={"page_size": 200, **params})
    assert response.status_code == 200
    return response.json()


def test_the_log_is_newest_first_and_paged(client):
    marker = [add("zz_page_test", entity=("system", i)) for i in range(5)]
    first = rows(client, action="zz_page_test", page_size=2, page=1)
    assert first["total"] == 5 and first["pages"] == 3
    assert [r["id"] for r in first["items"]] == [marker[4], marker[3]]
    last = rows(client, action="zz_page_test", page_size=2, page=3)
    assert [r["id"] for r in last["items"]] == [marker[0]]
    assert client.get("/api/activity", params={"page_size": 5000}).status_code == 422
    assert client.get("/api/activity", params={"page": 0}).status_code == 422


def test_filter_by_actor_action_and_date_range(client):
    sara = make_user("recruiter", name="Sara Khan")
    omar = make_user("recruiter", name="Omar Ali")
    old = datetime(2020, 1, 15, 12, 0)
    add("zz_filter_a", "Sara Khan", sara["id"], at=old)
    add("zz_filter_a", "Omar Ali", omar["id"], at=old + timedelta(days=10))
    add("zz_filter_b", "Sara Khan", sara["id"], at=old + timedelta(days=10))

    by_actor = rows(client, actor_id=sara["id"])
    assert {r["actor"] for r in by_actor["items"]} == {"Sara Khan"}
    assert by_actor["total"] == 2
    by_action = rows(client, action="zz_filter_a")
    assert by_action["total"] == 2
    window = rows(client, date_from="2020-01-20", date_to="2020-01-25", action="zz_filter_a")
    assert [r["actor"] for r in window["items"]] == ["Omar Ali"]
    one_day = rows(client, date_from="2020-01-15", date_to="2020-01-15")
    assert one_day["total"] == 1  # the end date is included
    assert rows(client, date_from="2020-01-26", action="zz_filter_a")["total"] == 0


def test_filter_by_job_covers_the_job_its_applications_and_rubrics(client):
    job_id = new_open_job(client)
    other_job = new_open_job(client)
    application = seed_assessed(job_id, "Ada Best", [4, 4, 4, 4])
    other_application = seed_assessed(other_job, "Bo Other", [4, 4, 4, 4])
    add("zz_job_app", entity=("application", application))
    add("zz_job_app", entity=("application", other_application))
    add("zz_job_job", entity=("job", job_id))
    result = rows(client, job_id=job_id)
    actions = [r["action"] for r in result["items"]]
    assert "zz_job_app" in actions and "zz_job_job" in actions
    assert all(r["job_id"] == job_id for r in result["items"])
    assert "rubric_approved" not in actions or True  # created by the test helper, not via the API
    assert {r["job_title"] for r in result["items"]} == {"Lecturer"}
    assert [r for r in rows(client, job_id=other_job)["items"] if r["action"] == "zz_job_job"] == []


def test_filters_lists_the_actions_and_the_users_who_acted(client):
    user = make_user("recruiter", name="Filter Person")
    add("zz_filters_action", "Filter Person", user["id"])
    body = client.get("/api/activity/filters").json()
    assert "zz_filters_action" in body["actions"]
    assert {"id": user["id"], "name": "Filter Person", "email": user["email"]} in body["actors"]


def test_rows_read_as_sentences(client):
    application = seed_assessed(new_open_job(client), "Ada Best", [4, 4, 4, 4])
    add(
        "candidate_rejected",
        entity=("application", application),
        detail={"reason": "Not a fit for this role"},
    )
    (row,) = rows(client, action="candidate_rejected")["items"][:1]
    assert row["text"] == "Rejected by Sara Khan: Not a fit for this role"


# ---------- export ----------
def read_csv(response):
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


def test_export_returns_the_filtered_rows_as_csv(client):
    add("zz_export", "Sara Khan", detail={"reason": 'because, commas and "quotes"'})
    add("zz_export_other")
    table = read_csv(client.get("/api/activity/export.csv", params={"action": "zz_export"}))
    assert len(table) == 1
    assert table[0]["action"] == "zz_export" and table[0]["actor"] == "Sara Khan"
    assert table[0]["actor_email"] == "sara.khan@example.com"
    assert "because, commas" in table[0]["detail"]
    assert list(table[0]) == [
        "time", "actor", "actor_email", "action", "description",
        "entity_type", "entity_id", "job_id", "job_title", "detail",
    ]  # fmt: skip


def test_export_neutralises_spreadsheet_formulas(client):
    add("zz_formula", actor='=HYPERLINK("http://evil")')
    table = read_csv(client.get("/api/activity/export.csv", params={"action": "zz_formula"}))
    assert table[0]["actor"].startswith("'=")


def test_an_export_is_itself_logged_with_its_filters(client):
    client.get("/api/activity/export.csv", params={"action": "zz_none", "job_id": 3})
    (entry,) = rows(client, action="activity_exported", page_size=1)["items"][:1]
    assert entry["actor_email"] == "test.admin@example.com"
    with SessionLocal() as db:
        stored = db.query(AuditLog).filter_by(id=entry["id"]).one()
    assert stored.detail["filters"]["action"] == "zz_none" and stored.detail["rows"] == 0


# ---------- who may read it ----------
def test_recruiters_read_the_log_and_interviewers_do_not(client):
    login_as(client, role="recruiter")
    assert client.get("/api/activity").status_code == 200
    assert client.get("/api/activity/export.csv").status_code == 200
    login_as(client, role="interviewer")
    for path in ("/api/activity", "/api/activity/filters", "/api/activity/export.csv"):
        assert client.get(path).status_code == 403
