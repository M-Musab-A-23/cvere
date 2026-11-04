"""The side-by-side comparison of 2 to 4 candidates."""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

from .helpers import new_open_job, seed_assessed


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def job(client):
    job_id = new_open_job(client)
    ids = [
        seed_assessed(job_id, "Ada Best", [5, 5, 5, 5]),
        seed_assessed(job_id, "Bo Mid", [3, 5, None, 2], confidence=0.4),
        seed_assessed(job_id, "Cy Low", [1, 2, 2, 1]),
    ]
    client.post(f"/api/jobs/{job_id}/ranking/refresh")
    return job_id, ids


def compare(client, job_id, ids, **params):
    query = ids if isinstance(ids, str) else ",".join(map(str, ids))
    return client.get(f"/api/jobs/{job_id}/compare", params={"ids": query, **params})


def test_compare_lists_every_dimension_with_levels_confidence_and_evidence(client, job):
    job_id, ids = job
    body = compare(client, job_id, ids).json()
    assert [c["application_id"] for c in body["candidates"]] == ids
    assert [d["dimension_key"] for d in body["dimensions"]] == ["python", "sql", "git", "talk"]
    git = body["dimensions"][2]
    assert [v["level"] for v in git["values"]] == [5, None, 2]
    assert [v["evidence_count"] for v in git["values"]] == [1, 0, 1]
    assert git["values"][1]["confidence"] is None
    assert git["differs"] is True and git["spread"] == 3 and git["highest"] == [ids[0]]
    python = body["dimensions"][0]
    assert python["values"][1]["confidence"] == 0.4 and python["must_have"] is True


def test_dimension_with_equal_levels_does_not_differ(client, job):
    job_id, ids = job
    sql = compare(client, job_id, ids[:2]).json()["dimensions"][1]
    assert sql["differs"] is False and sql["spread"] == 0


def test_compare_carries_rank_tier_and_blinded_labels(client, job):
    job_id, ids = job
    first = compare(client, job_id, ids).json()["candidates"][0]
    assert first["rank"] == 1 and first["tier"] == "strong_match" and first["name"] is None
    assert first["label"] == f"CV-{ids[0]:06d}"
    revealed = compare(client, job_id, ids, reveal="true").json()["candidates"][0]
    assert revealed["name"] == "Ada Best"


@pytest.mark.parametrize("bad", ["1", "1,2,3,4,5", "", "a,b", "1,1"])
def test_compare_needs_two_to_four_distinct_numeric_ids(client, job, bad):
    job_id, _ = job
    assert compare(client, job_id, bad).status_code == 422


def test_compare_four_is_allowed(client, job):
    job_id, ids = job
    extra = seed_assessed(job_id, "Di Extra", [4, 4, 4, 4])
    assert compare(client, job_id, [*ids, extra]).status_code == 200


def test_compare_refuses_other_jobs_and_unknown_job(client, job):
    job_id, ids = job
    foreign = seed_assessed(new_open_job(client), "Di Other", [4, 4, 4, 4])
    assert compare(client, job_id, [ids[0], foreign]).status_code == 404
    assert compare(client, 99999, ids[:2]).status_code == 404
