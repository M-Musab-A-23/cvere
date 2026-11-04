"""The interview plan: stages, the dimensions they cover and the interviewers on them."""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.tests.helpers import (
    assigned_interviewer,
    login_as,
    make_user,
    new_open_job,
)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def job(client):
    return new_open_job(client)


def plan(client, job):
    return client.get(f"/api/jobs/{job}/interview-stages").json()


def body(keys, people, **extra):
    return {
        "name": "Technical",
        "duration_minutes": 60,
        "dimension_keys": keys,
        "interviewer_ids": people,
        **extra,
    }


def test_the_plan_lists_the_rubric_dimensions_and_marks_the_interview_ones(client, job):
    dims = plan(client, job)["dimensions"]
    assert len(dims) >= 3
    assert all({"key", "name", "interview", "anchors"} <= set(d) for d in dims)
    assert any(d["interview"] for d in dims)  # the fallback rubric has interview evidence
    assert plan(client, job)["stages"] == []


def test_a_recruiter_defines_stages_in_order(client, job):
    ira = assigned_interviewer(job)
    keys = [d["key"] for d in plan(client, job)["dimensions"]]
    first = client.post(f"/api/jobs/{job}/interview-stages", json=body(keys[:2], [ira["id"]]))
    assert first.status_code == 201
    second = client.post(
        f"/api/jobs/{job}/interview-stages",
        json=body(keys[2:3], [ira["id"]], name="Team fit", duration_minutes=30),
    )
    stages = second.json()["stages"]
    assert [s["name"] for s in stages] == ["Technical", "Team fit"]
    assert [s["position"] for s in stages] == [1, 2]
    assert stages[0]["dimension_keys"] == keys[:2]
    assert stages[0]["interviewers"] == [{"id": ira["id"], "full_name": ira["name"]}]

    updated = client.put(
        f"/api/interview-stages/{stages[1]['id']}",
        json=body(keys[:1], [ira["id"]], name="Team fit", position=0 + 1, duration_minutes=45),
    ).json()["stages"]
    assert {s["name"]: s["duration_minutes"] for s in updated}["Team fit"] == 45

    left = client.delete(f"/api/interview-stages/{stages[0]['id']}").json()["stages"]
    assert [s["name"] for s in left] == ["Team fit"]


@pytest.mark.parametrize("minutes", [14, 181, 0])
def test_the_duration_is_15_to_180_minutes(client, job, minutes):
    ira = assigned_interviewer(job)
    keys = [d["key"] for d in plan(client, job)["dimensions"]]
    response = client.post(
        f"/api/jobs/{job}/interview-stages",
        json=body(keys[:1], [ira["id"]], duration_minutes=minutes),
    )
    assert response.status_code == 422


@pytest.mark.parametrize("minutes", [15, 180])
def test_the_duration_limits_themselves_are_allowed(client, job, minutes):
    ira = assigned_interviewer(job)
    keys = [d["key"] for d in plan(client, job)["dimensions"]]
    response = client.post(
        f"/api/jobs/{job}/interview-stages",
        json=body(keys[:1], [ira["id"]], duration_minutes=minutes),
    )
    assert response.status_code == 201


def test_a_stage_needs_a_dimension_and_an_interviewer(client, job):
    ira = assigned_interviewer(job)
    keys = [d["key"] for d in plan(client, job)["dimensions"]]
    url = f"/api/jobs/{job}/interview-stages"
    assert client.post(url, json=body([], [ira["id"]])).status_code == 422
    assert client.post(url, json=body(keys[:1], [])).status_code == 422
    assert client.post(url, json=body(keys[:1], [ira["id"]], name="")).status_code == 422


def test_unknown_dimensions_and_unassigned_interviewers_are_refused(client, job):
    ira = assigned_interviewer(job)
    outsider = make_user("interviewer")
    keys = [d["key"] for d in plan(client, job)["dimensions"]]
    url = f"/api/jobs/{job}/interview-stages"
    unknown = client.post(url, json=body(["no_such_dimension"], [ira["id"]]))
    assert unknown.status_code == 422 and "no_such_dimension" in unknown.json()["detail"]
    stranger = client.post(url, json=body(keys[:1], [outsider["id"]]))
    assert stranger.status_code == 422 and "assigned" in stranger.json()["detail"]


def test_a_job_without_an_approved_rubric_has_no_stages(client):
    draft = client.post("/api/jobs", json={"title": "Draft", "description": "x"}).json()["id"]
    ira = assigned_interviewer(draft)
    response = client.post(
        f"/api/jobs/{draft}/interview-stages", json=body(["python"], [ira["id"]])
    )
    assert response.status_code == 409


def test_an_interviewer_on_a_stage_cannot_be_removed_from_the_job(client, job):
    ira = assigned_interviewer(job)
    keys = [d["key"] for d in plan(client, job)["dimensions"]]
    client.post(f"/api/jobs/{job}/interview-stages", json=body(keys[:1], [ira["id"]]))
    refused = client.delete(f"/api/jobs/{job}/interviewers/{ira['id']}")
    assert refused.status_code == 409 and "Technical" in refused.json()["detail"]


def test_assigned_interviewers_read_the_plan_and_others_do_not(client, job):
    ira = assigned_interviewer(job)
    keys = [d["key"] for d in plan(client, job)["dimensions"]]
    client.post(f"/api/jobs/{job}/interview-stages", json=body(keys[:1], [ira["id"]]))
    login_as(client, ira)
    assert len(plan(client, job)["stages"]) == 1
    assert (
        client.post(
            f"/api/jobs/{job}/interview-stages", json=body(keys[:1], [ira["id"]])
        ).status_code
        == 403
    )
    login_as(client, role="interviewer")
    assert client.get(f"/api/jobs/{job}/interview-stages").status_code == 404
