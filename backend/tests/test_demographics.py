"""The candidate's voluntary self-identification through the status link (M9)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import Application, ApplicationStage, AuditLog, DemographicResponse
from backend.app.routers.public import hash_token
from backend.tests.helpers import seed_assessed

ANSWERS = {
    "gender": "woman",
    "age_band": "25_34",
    "disability": "no",
    "first_generation_graduate": "yes",
}


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def db_job() -> int:
    """An open job with an approved rubric, straight into the database (no login needed)."""
    from backend.app.models import Job, JobStatus, Rubric, RubricSource, RubricStatus
    from backend.tests.helpers import seed_rubric_dimensions

    with SessionLocal() as db:
        job = Job(title="Backend engineer", description="Build APIs.", status=JobStatus.open)
        db.add(job)
        db.flush()
        db.add(
            Rubric(
                job_id=job.id,
                version=1,
                status=RubricStatus.approved,
                source=RubricSource.manual,
                dimensions=seed_rubric_dimensions(),
            )
        )
        db.commit()
        return job.id


@pytest.fixture
def case():
    job = db_job()
    application = seed_assessed(job, "Noor Candidate", [4, 3, 3, 3])
    token = f"tok-{uuid.uuid4().hex}"
    with SessionLocal() as db:
        db.get(Application, application).status_token_hash = hash_token(token)
        db.commit()
    return {"application": application, "token": token, "job": job}


def path(case):
    return f"/api/public/applications/status/{case['token']}/demographics"


def visitor():
    client = TestClient(app)
    client.cookies.clear()
    return client


def set_stage(application_id: int, stage: str) -> None:
    with SessionLocal() as db:
        db.get(Application, application_id).stage = ApplicationStage(stage)
        db.commit()


def stored(application_id: int) -> DemographicResponse | None:
    with SessionLocal() as db:
        return db.query(DemographicResponse).filter_by(application_id=application_id).first()


@pytest.mark.usefixtures("anonymous")
def test_nothing_is_stored_until_the_candidate_answers(case):
    with visitor() as v:
        view = v.get(path(case)).json()
    assert view["answers"] is None and view["editable"] is True
    assert view["options"]["gender"][-1] == "prefer_not"
    assert set(view["options"]) == set(ANSWERS)
    assert stored(case["application"]) is None


@pytest.mark.usefixtures("anonymous")
def test_the_candidate_answers_and_every_question_left_out_is_prefer_not(case):
    with visitor() as v:
        saved = v.post(path(case), json={"gender": "non_binary"})
        assert saved.status_code == 200
        assert saved.json()["answers"] == {
            "gender": "non_binary",
            "age_band": "prefer_not",
            "disability": "prefer_not",
            "first_generation_graduate": "prefer_not",
        }
        assert v.get(path(case)).json()["answers"]["gender"] == "non_binary"
        empty = v.post(path(case))
        assert set(empty.json()["answers"].values()) == {"prefer_not"}


@pytest.mark.usefixtures("anonymous")
def test_the_answers_can_be_edited_and_stay_one_row(case):
    with visitor() as v:
        v.post(path(case), json=ANSWERS)
        edited = v.post(path(case), json={**ANSWERS, "age_band": "35_44"})
    assert edited.json()["answers"]["age_band"] == "35_44"
    with SessionLocal() as db:
        assert (
            db.query(DemographicResponse).filter_by(application_id=case["application"]).count() == 1
        )


@pytest.mark.usefixtures("anonymous")
def test_unknown_values_are_refused_and_no_free_text_is_kept(case):
    with visitor() as v:
        assert v.post(path(case), json={"gender": "other"}).status_code == 422
        assert v.post(path(case), json={"age_band": "30"}).status_code == 422
        saved = v.post(path(case), json={"gender": "self_describe", "description": "my words"})
    assert saved.json()["answers"]["gender"] == "self_describe"
    columns = set(DemographicResponse.__table__.columns.keys())
    assert columns == {
        "id",
        "application_id",
        "gender",
        "age_band",
        "disability",
        "first_generation_graduate",
        "submitted_at",
    }


@pytest.mark.usefixtures("anonymous")
def test_a_wrong_token_finds_nothing(case):
    with visitor() as v:
        bad = "/api/public/applications/status/not-a-token/demographics"
        assert v.get(bad).status_code == 404
        assert v.post(bad, json=ANSWERS).status_code == 404
        assert v.delete(bad).status_code == 404


@pytest.mark.usefixtures("anonymous")
def test_the_candidate_removes_the_answers_at_any_time(case):
    with visitor() as v:
        v.post(path(case), json=ANSWERS)
        removed = v.delete(path(case))
        assert removed.status_code == 200 and removed.json()["answers"] is None
        assert stored(case["application"]) is None
        assert v.delete(path(case)).status_code == 200  # nothing left to remove is fine


@pytest.mark.parametrize("stage", ["rejected", "offered", "hired", "offer_declined"])
@pytest.mark.usefixtures("anonymous")
def test_after_a_final_decision_answers_are_locked_but_can_be_removed(case, stage):
    with visitor() as v:
        v.post(path(case), json=ANSWERS)
        set_stage(case["application"], stage)
        view = v.get(path(case)).json()
        assert view["editable"] is False and view["answers"] == ANSWERS
        refused = v.post(path(case), json={**ANSWERS, "gender": "man"})
        assert refused.status_code == 409 and "remove" in refused.json()["detail"]
        assert stored(case["application"]).gender.value == "woman"
        assert v.delete(path(case)).status_code == 200
        assert stored(case["application"]) is None


@pytest.mark.parametrize("stage", ["screened", "shortlisted", "interviewed", "on_hold"])
@pytest.mark.usefixtures("anonymous")
def test_before_a_final_decision_answers_can_be_changed(case, stage):
    set_stage(case["application"], stage)
    with visitor() as v:
        assert v.post(path(case), json=ANSWERS).status_code == 200


def test_staff_never_see_the_answers_of_a_candidate(client, case):
    with visitor() as v:
        v.post(path(case), json={**ANSWERS, "gender": "self_describe"})
    application = case["application"]
    for url in (
        f"/api/applications/{application}",
        f"/api/applications/{application}/timeline",
        f"/api/applications/{application}/assessment",
        f"/api/jobs/{case['job']}/applications",
        f"/api/jobs/{case['job']}/board",
        "/api/activity",
    ):
        response = client.get(url)
        assert response.status_code == 200, url
        body = response.text.lower()
        assert "self_describe" not in body and "demographic" not in body, url
    with SessionLocal() as db:
        actions = {e.action for e in db.query(AuditLog).filter_by(entity_id=application)}
    assert not any("demographic" in a for a in actions)


@pytest.mark.usefixtures("anonymous")
def test_the_status_page_itself_does_not_carry_the_answers(case):
    with visitor() as v:
        v.post(path(case), json={**ANSWERS, "gender": "self_describe"})
        status = v.get(f"/api/public/applications/status/{case['token']}").text
    assert "self_describe" not in status
