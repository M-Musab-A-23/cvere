from fastapi.testclient import TestClient

from backend.app.main import app


def test_health_reports_status():
    with TestClient(app) as client:
        body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["llm_available"] is False


def test_create_and_list_jobs():
    with TestClient(app) as client:
        created = client.post(
            "/api/jobs", json={"title": "Lecturer", "description": "Teach and publish."}
        )
        assert created.status_code == 201
        job_id = created.json()["id"]
        assert client.get(f"/api/jobs/{job_id}").json()["title"] == "Lecturer"
        assert any(j["id"] == job_id for j in client.get("/api/jobs").json())
        assert client.get("/api/jobs/99999").status_code == 404


def test_shortlist_target_defaults_to_five_can_be_set_and_is_validated():
    with TestClient(app) as client:
        base = {"title": "Lecturer", "description": "Teach."}
        job = client.post("/api/jobs", json=base).json()
        assert job["shortlist_target"] == 5
        custom = client.post("/api/jobs", json={**base, "shortlist_target": 3}).json()
        assert custom["shortlist_target"] == 3
        updated = client.put(f"/api/jobs/{job['id']}", json={**base, "shortlist_target": 8})
        assert updated.json()["shortlist_target"] == 8
        for bad in (0, 51):
            assert (
                client.post("/api/jobs", json={**base, "shortlist_target": bad}).status_code == 422
            )
