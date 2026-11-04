"""Scheduling: slots and time zones, the booking race, change windows, the calendar file and the
stage the application moves to."""

import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import auth, scheduling_service
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Application, AuditLog, InterviewBooking, UserSession
from backend.app.routers.public import hash_token
from backend.tests.helpers import (
    add_stage,
    assigned_interviewer,
    invite_direct,
    login_as,
    make_user,
    new_interview_job,
    seed_assessed,
)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def clock(monkeypatch):
    state = {"now": datetime(2026, 11, 10, 6, 0)}  # naive UTC, 11:00 in Karachi
    monkeypatch.setattr(auth, "now", lambda: state["now"])
    with SessionLocal() as db:  # the test's login was made on the real clock
        for session in db.query(UserSession).all():
            session.last_seen_at = state["now"]
            session.expires_at = state["now"] + timedelta(days=30)
        db.commit()

    def move(**delta):
        state["now"] += timedelta(**delta)

    return move


def candidate(job, stage, name, token):
    application = seed_assessed(job, name, [4, 4, 4, 4], stage="shortlisted")
    invitation = invite_direct(application, stage)
    with SessionLocal() as db:
        db.get(Application, application).status_token_hash = hash_token(token)
        db.commit()
    return application, invitation


@pytest.fixture
def world(client, clock):
    job = new_interview_job(client)
    ira = assigned_interviewer(job, name="Ira Panel")
    omar = assigned_interviewer(job, name="Omar Panel")
    stage = add_stage(job, [ira["id"], omar["id"]], minutes=60)
    tok_a, tok_b = f"token-a-{uuid.uuid4().hex}", f"token-b-{uuid.uuid4().hex}"
    app_a, inv_a = candidate(job, stage, "Ann Alpha", tok_a)
    app_b, inv_b = candidate(job, stage, "Ben Beta", tok_b)
    return {
        "job": job,
        "stage": stage,
        "ira": ira,
        "omar": omar,
        "a": (app_a, inv_a, tok_a),
        "b": (app_b, inv_b, tok_b),
    }


def publish(client, world, start, end, who="ira", **extra):
    login_as(client, world[who])
    return client.post(
        "/api/interview-slots",
        json={"stage_id": world["stage"], "start": start, "end": end, **extra},
    )


def slot_ids(client, world, *starts):
    ids = []
    for start in starts:
        hour = int(start[11:13])
        end = f"{start[:11]}{hour + 1:02d}{start[13:]}"
        response = publish(client, world, start, end)
        assert response.status_code == 201, response.text
        ids.append(response.json()[0]["id"])
    return ids


def public(path, method="GET", **kwargs):
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        return visitor.request(method, f"/api/public/applications/status/{path}", **kwargs)


def stage_of(application_id):
    with SessionLocal() as db:
        return db.get(Application, application_id).stage.value


# ---------- slots and time zones ----------
def test_a_slot_is_entered_in_karachi_time_and_stored_in_utc(client, world):
    response = publish(client, world, "2026-11-12T15:00", "2026-11-12T16:00")
    assert response.status_code == 201, response.text
    slot = response.json()[0]
    assert slot["starts_at"] == "2026-11-12T10:00:00Z" and slot["ends_at"] == "2026-11-12T11:00:00Z"
    assert slot["starts_local"] == "Thu 12 Nov 2026, 15:00 (Asia/Karachi, UTC+05:00)"


def test_another_zone_or_an_explicit_offset_is_respected(client, world):
    london = publish(
        client, world, "2026-11-12T09:00", "2026-11-12T10:00", time_zone="Europe/London"
    ).json()[0]
    assert london["starts_at"] == "2026-11-12T09:00:00Z"
    offset = publish(client, world, "2026-11-13T15:00:00+05:00", "2026-11-13T16:00:00+05:00")
    assert offset.json()[0]["starts_at"] == "2026-11-13T10:00:00Z"
    listing = client.get("/api/interview-slots?time_zone=Europe/London").json()
    assert listing["time_zone"] == "Europe/London"
    assert listing["slots"][0]["starts_local"].endswith("(Europe/London, UTC+00:00)")


def test_slot_rules(client, world):
    def status(start, end, **extra):
        return publish(client, world, start, end, **extra).status_code

    assert status("2026-11-12T15:00", "2026-11-12T15:30") == 422  # shorter than the 60 min stage
    assert status("2026-11-12T15:00", "2026-11-12T14:00") == 422  # ends before it starts
    assert status("2026-11-09T15:00", "2026-11-09T16:00") == 422  # in the past
    assert status("2026-11-12T15:00", "2026-11-12T16:00", time_zone="Mars/Olympus") == 422
    assert status("2026-11-12T15:00", "2026-11-12T16:00") == 201
    assert status("2026-11-12T15:30", "2026-11-12T16:30") == 409  # overlaps the one before


def test_a_window_is_split_into_slots_of_the_stage_length(client, world):
    response = publish(client, world, "2026-11-12T09:00", "2026-11-12T12:30", split=True)
    assert [s["starts_at"][11:16] for s in response.json()] == ["04:00", "05:00", "06:00"]


def test_only_interviewers_on_the_stage_publish_and_only_their_own(client, world):
    outsider = assigned_interviewer(world["job"])  # on the job, not on the stage
    login_as(client, outsider)
    body = {"stage_id": world["stage"], "start": "2026-11-12T15:00", "end": "2026-11-12T16:00"}
    assert client.post("/api/interview-slots", json=body).status_code == 422
    login_as(client, world["ira"])
    on_behalf = client.post(
        "/api/interview-slots", json={**body, "interviewer_id": world["omar"]["id"]}
    )
    assert on_behalf.status_code == 403
    login_as(client, make_user("recruiter"))
    staff = client.post(
        "/api/interview-slots", json={**body, "interviewer_id": world["omar"]["id"]}
    )
    assert staff.status_code == 201 and staff.json()[0]["interviewer"] == "Omar Panel"
    login_as(client, make_user("interviewer"))  # not on the job at all
    assert client.post("/api/interview-slots", json=body).status_code == 404


def test_an_interviewer_lists_and_removes_only_their_own_slots(client, world):
    (ira_slot,) = slot_ids(client, world, "2026-11-12T15:00")
    login_as(client, world["omar"])
    assert client.get("/api/interview-slots").json()["slots"] == []
    assert client.delete(f"/api/interview-slots/{ira_slot}").status_code == 404
    login_as(client, world["ira"])
    assert len(client.get("/api/interview-slots").json()["slots"]) == 1
    assert client.delete(f"/api/interview-slots/{ira_slot}").status_code == 204


# ---------- the candidate's view and booking ----------
def test_the_candidate_sees_open_slots_from_12_hours_to_14_days_ahead(client, world):
    # now is 10 Nov 06:00 UTC
    soon, ok, late = slot_ids(
        client, world, "2026-11-10T20:00", "2026-11-11T10:00", "2026-11-25T15:00"
    )  # 15:00 UTC (9 h ahead), 05:00 UTC next day (23 h), and 15 days ahead
    _, inv, token = world["a"]
    listing = public(f"{token}/slots?invitation_id={inv}").json()
    assert [s["id"] for s in listing["slots"]] == [ok]
    status = public(token).json()
    assert status["stage_label"] == "Interview"  # invited, not booked yet
    assert status["interviews"] == [
        {
            "invitation_id": inv,
            "stage": "Technical",
            "duration_minutes": 60,
            "booking": None,
            "reschedules_left": 1,
        }
    ]
    assert "Ira" not in str(listing) and "Ira" not in str(status)


def test_the_same_time_published_by_two_interviewers_is_offered_once(client, world):
    publish(client, world, "2026-11-12T15:00", "2026-11-12T16:00", who="ira")
    publish(client, world, "2026-11-12T15:00", "2026-11-12T16:00", who="omar")
    _, inv_a, tok_a = world["a"]
    _, inv_b, tok_b = world["b"]
    first = public(f"{tok_a}/slots?invitation_id={inv_a}").json()["slots"]
    assert len(first) == 1
    public(f"{tok_a}/bookings", "POST", json={"invitation_id": inv_a, "slot_id": first[0]["id"]})
    second = public(f"{tok_b}/slots?invitation_id={inv_b}").json()["slots"]
    assert len(second) == 1 and second[0]["id"] != first[0]["id"]


def test_booking_moves_the_stage_and_hides_the_slot_from_others(client, world):
    (slot,) = slot_ids(client, world, "2026-11-12T15:00")
    app_a, inv_a, tok_a = world["a"]
    _, inv_b, tok_b = world["b"]
    booked = public(f"{tok_a}/bookings", "POST", json={"invitation_id": inv_a, "slot_id": slot})
    assert booked.status_code == 201, booked.text
    assert booked.json()["starts_at"] == "2026-11-12T10:00:00Z" and booked.json()["can_change"]
    assert stage_of(app_a) == "interview_scheduled"
    assert public(tok_a).json()["stage_label"] == "Interview"
    assert public(f"{tok_b}/slots?invitation_id={inv_b}").json()["slots"] == []
    taken = public(f"{tok_b}/bookings", "POST", json={"invitation_id": inv_b, "slot_id": slot})
    assert taken.status_code == 409 and taken.json()["detail"] == "That slot was just taken"
    twice = public(f"{tok_a}/bookings", "POST", json={"invitation_id": inv_a, "slot_id": slot})
    assert twice.status_code == 409


def test_a_candidate_cannot_use_another_candidates_invitation_or_booking(client, world):
    (slot,) = slot_ids(client, world, "2026-11-12T15:00")
    _, inv_a, tok_a = world["a"]
    _, _, tok_b = world["b"]
    wrong = public(f"{tok_b}/bookings", "POST", json={"invitation_id": inv_a, "slot_id": slot})
    assert wrong.status_code == 404
    booking = public(f"{tok_a}/bookings", "POST", json={"invitation_id": inv_a, "slot_id": slot})
    bid = booking.json()["id"]
    assert public(f"{tok_b}/bookings/{bid}/cancel", "POST").status_code == 404
    assert public(f"{tok_b}/bookings/{bid}/ics").status_code == 404
    assert public("no-such-token").status_code == 404


def test_two_candidates_racing_for_one_slot_get_one_booking_and_one_409(client, world, monkeypatch):
    (slot,) = slot_ids(client, world, "2026-11-12T15:00")
    barrier = threading.Barrier(2, timeout=10)
    monkeypatch.setattr(scheduling_service, "_pause_before_insert", barrier.wait)
    results = {}

    def attempt(key):
        _, inv, token = world[key]
        response = public(f"{token}/bookings", "POST", json={"invitation_id": inv, "slot_id": slot})
        results[key] = (response.status_code, response.json())

    threads = [threading.Thread(target=attempt, args=(k,)) for k in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    statuses = sorted(code for code, _ in results.values())
    assert statuses == [201, 409], results
    loser = next(body for code, body in results.values() if code == 409)
    assert loser["detail"] == "That slot was just taken"
    with SessionLocal() as db:
        live = db.query(InterviewBooking).filter_by(active_slot_id=slot).all()
        assert len(live) == 1
    winner = "a" if results["a"][0] == 201 else "b"
    loser_app = world["b" if winner == "a" else "a"][0]
    assert stage_of(world[winner][0]) == "interview_scheduled"
    assert stage_of(loser_app) == "shortlisted"


# ---------- change windows ----------
def booked(client, world, key="a", start="2026-11-12T15:00"):
    (slot,) = slot_ids(client, world, start)
    _, inv, token = world[key]
    response = public(f"{token}/bookings", "POST", json={"invitation_id": inv, "slot_id": slot})
    assert response.status_code == 201, response.text
    return response.json()["id"], token


def test_the_candidate_reschedules_once(client, world):
    bid, token = booked(client, world)
    second, third = slot_ids(client, world, "2026-11-13T15:00", "2026-11-14T15:00")
    moved = public(f"{token}/bookings/{bid}/reschedule", "POST", json={"slot_id": second})
    assert moved.status_code == 200, moved.text
    assert moved.json()["starts_at"] == "2026-11-13T10:00:00Z"
    assert public(token).json()["interviews"][0]["reschedules_left"] == 0
    again = public(
        f"{token}/bookings/{moved.json()['id']}/reschedule", "POST", json={"slot_id": third}
    )
    assert again.status_code == 409 and "already rescheduled" in again.json()["detail"]
    with SessionLocal() as db:
        old = db.get(InterviewBooking, bid)
        assert old.status.value == "rescheduled" and old.active_slot_id is None
        assert old.replaced_by_id == moved.json()["id"]


def test_the_candidate_cannot_change_within_12_hours(client, world, clock):
    bid, token = booked(client, world)  # starts 12 Nov 10:00 UTC
    (other,) = slot_ids(client, world, "2026-11-14T15:00")
    clock(hours=40, minutes=1)  # 11 Nov 22:01 UTC: 11 h 59 min before
    assert public(token).json()["interviews"][0]["booking"]["can_change"] is False
    late = public(f"{token}/bookings/{bid}/cancel", "POST")
    assert late.status_code == 409 and "12 hours" in late.json()["detail"]
    move = public(f"{token}/bookings/{bid}/reschedule", "POST", json={"slot_id": other})
    assert move.status_code == 409


def test_the_candidate_cancels_and_the_stage_goes_back(client, world):
    app_a = world["a"][0]
    bid, token = booked(client, world)
    assert stage_of(app_a) == "interview_scheduled"
    assert public(f"{token}/bookings/{bid}/cancel", "POST").status_code == 200
    assert stage_of(app_a) == "shortlisted"
    assert public(token).json()["interviews"][0]["booking"] is None


def test_a_recruiter_cancels_or_reschedules_any_time_with_a_reason(client, world, clock):
    bid, _ = booked(client, world)
    (other,) = slot_ids(client, world, "2026-11-12T17:00")
    clock(hours=50)  # inside the candidate's 12 hours
    login_as(client, make_user("recruiter"))
    no_reason = client.post(f"/api/interview-bookings/{bid}/reschedule", json={"slot_id": other})
    assert no_reason.status_code == 422
    moved = client.post(
        f"/api/interview-bookings/{bid}/reschedule",
        json={"slot_id": other, "reason": "Interviewer is unwell today"},
    )
    assert moved.status_code == 409  # the new slot is less than 12 hours ahead too
    clock(hours=-50)
    moved = client.post(
        f"/api/interview-bookings/{bid}/reschedule",
        json={"slot_id": other, "reason": "Interviewer is unwell today"},
    )
    assert moved.status_code == 200, moved.text
    clock(hours=50)
    new_id = moved.json()["id"]
    assert (
        client.post(
            f"/api/interview-bookings/{new_id}/cancel", json={"reason": "short"}
        ).status_code
        == 422
    )
    cancelled = client.post(
        f"/api/interview-bookings/{new_id}/cancel", json={"reason": "Position put on hold"}
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert stage_of(world["a"][0]) == "shortlisted"
    login_as(client, world["ira"])
    assert client.post(f"/api/interview-bookings/{new_id}/cancel", json={}).status_code == 403


def test_every_change_is_audited(client, world):
    app_a = world["a"][0]
    bid, token = booked(client, world)
    (other,) = slot_ids(client, world, "2026-11-13T15:00")
    moved = public(f"{token}/bookings/{bid}/reschedule", "POST", json={"slot_id": other}).json()
    public(f"{token}/bookings/{moved['id']}/cancel", "POST")
    with SessionLocal() as db:
        entries = (
            db.query(AuditLog)
            .filter_by(entity_type="application", entity_id=app_a)
            .order_by(AuditLog.id)
            .all()
        )
    actions = [(e.action, e.actor) for e in entries]
    assert actions == [
        ("interview_booked", "candidate"),
        ("stage_changed", "candidate"),
        ("interview_rescheduled", "candidate"),
        ("interview_cancelled", "candidate"),
        ("stage_changed", "candidate"),
    ]
    assert entries[1].detail["to_stage"] == "interview_scheduled"
    assert entries[-1].detail["to_stage"] == "shortlisted"


# ---------- calendar file ----------
def parse_ics(text: str) -> list[tuple[str, str]]:
    assert text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    lines = text.split("\r\n")[:-1]
    assert all(len(line.encode()) <= 75 for line in lines)
    unfolded = []
    for line in lines:
        if line.startswith(" "):
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    return [tuple(line.split(":", 1)) for line in unfolded]


def test_the_candidate_and_interviewer_calendar_files_parse_back(client, world):
    bid, token = booked(client, world)
    response = public(f"{token}/bookings/{bid}/ics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    fields = parse_ics(response.text)
    names = [k for k, _ in fields]
    assert names[:2] == ["BEGIN", "VERSION"] and names[-1] == "END"
    values = dict(fields)
    assert values["VERSION"] == "2.0"
    assert values["UID"] == f"cvere-interview-{world['a'][1]}@cvere"
    assert values["DTSTART"] == "20261112T100000Z" and values["DTEND"] == "20261112T110000Z"
    assert values["DTSTAMP"] == "20261110T060000Z"
    assert values["SUMMARY"] == "Interview: Backend engineer (Technical)"
    assert "Ann" not in response.text and "example.com" not in response.text

    login_as(client, world["ira"])
    staff_copy = client.get(f"/api/interview-bookings/{bid}/ics")
    assert staff_copy.status_code == 200
    values = dict(parse_ics(staff_copy.text))
    assert f"CV-{world['a'][0]:06d}" in values["DESCRIPTION"]
    assert "Ann" not in staff_copy.text and "example.com" not in staff_copy.text
    login_as(client, assigned_interviewer(world["job"]))  # not on the panel
    assert client.get(f"/api/interview-bookings/{bid}/ics").status_code == 404


def test_a_rescheduled_interview_keeps_its_uid_and_raises_the_sequence(client, world):
    bid, token = booked(client, world)
    (other,) = slot_ids(client, world, "2026-11-13T15:00")
    moved = public(f"{token}/bookings/{bid}/reschedule", "POST", json={"slot_id": other}).json()
    first = dict(parse_ics(public(f"{token}/bookings/{moved['id']}/ics").text))
    assert first["UID"] == f"cvere-interview-{world['a'][1]}@cvere" and first["SEQUENCE"] == "1"
    assert public(f"{token}/bookings/{bid}/ics").status_code == 409


def test_long_text_is_folded_and_escaped():
    lines = scheduling_service._fold("DESCRIPTION:" + "a, b; c " * 30)
    assert all(len(line.encode()) <= 75 for line in lines)
    assert all(line.startswith(" ") for line in lines[1:])
    assert scheduling_service._ics_text("a, b; c\\d\ne") == "a\\, b\\; c\\\\d\\ne"


def test_in_zone_names_the_zone():
    moment = datetime(2026, 11, 12, 10, 0, tzinfo=UTC).replace(tzinfo=None)
    assert scheduling_service.in_zone(moment) == "Thu 12 Nov 2026, 15:00 (Asia/Karachi, UTC+05:00)"
    assert scheduling_service.in_zone(moment, "America/New_York").endswith("UTC-05:00)")
