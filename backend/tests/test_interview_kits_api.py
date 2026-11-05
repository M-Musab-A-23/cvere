"""Invitations and interview kits through the API: blinded input, the queue job, versions,
regeneration, edits and who may see a kit."""

import json

import pytest
from fastapi.testclient import TestClient

from backend.app.db import SessionLocal
from backend.app.interview_service import build_kit_input
from backend.app.main import app
from backend.app.models import (
    Application,
    AuditLog,
    EvidenceRecord,
    InterviewStage,
    Profile,
    QueueJob,
    QueueKind,
    SourceType,
    Verdict,
)
from backend.tests.helpers import (
    add_stage,
    assigned_interviewer,
    login_as,
    new_interview_job,
    seed_assessed,
)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def setup(client):
    job = new_interview_job(client)
    ira = assigned_interviewer(job, name="Ira Panel")
    stage = add_stage(job, [ira["id"]], keys=("python", "sql"))
    application = seed_assessed(job, "Zara Candidate", [3, None, 4, 4], stage="shortlisted")
    with SessionLocal() as db:
        db.add(
            Profile(
                application_id=application,
                data={
                    "name": "Zara Candidate",
                    "email": "zara@example.com",
                    "phone": "0300 1234567",
                },
                links=[],
            )
        )
        for claim_id, text, verdict in [
            ("exp-python", "Zara Candidate built a billing service in Python", Verdict.supported),
            ("proj-0", "Payments API, contact zara@example.com", Verdict.unverifiable),
        ]:
            db.add(
                EvidenceRecord(
                    application_id=application,
                    claim=text,
                    claim_id=claim_id,
                    source_type=SourceType.cv_span,
                    source_ref="cv",
                    verdict=verdict,
                    produced_by="test",
                )
            )
        from backend.app.models import DimensionScore

        score = (
            db.query(DimensionScore).filter_by(application_id=application, dimension="python").one()
        )
        score.citations = ["exp-python", "proj-0"]
        db.commit()
    return {"job": job, "ira": ira, "stage": stage, "application": application}


def invite(client, setup):
    return client.post(
        f"/api/applications/{setup['application']}/interview-invitations",
        json={"stage_id": setup["stage"]},
    )


def test_the_kit_input_is_blinded_and_sorted_into_claims_to_check_and_support(setup):
    with SessionLocal() as db:
        application = db.get(Application, setup["application"])
        data = build_kit_input(db, application, db.get(InterviewStage, setup["stage"]))
    text = json.dumps(
        [
            vars(d)
            | {
                "to_check": [vars(c) for c in d.to_check],
                "supporting": [vars(c) for c in d.supporting],
            }
            for d in data.dimensions
        ]
    )
    assert "Zara" not in text and "zara@example.com" not in text
    python, sql = data.dimensions
    assert [c.id for c in python.to_check] == ["proj-0"]
    assert [c.id for c in python.supporting] == ["exp-python"]
    assert python.level == 3 and python.anchors[5] == "Python at level 5."
    assert sql.level is None and sql.must_have_gap is False  # sql is not a must-have here
    assert python.must_have_gap is False


def test_inviting_a_shortlisted_candidate_starts_a_kit_and_gives_a_message(client, setup):
    response = invite(client, setup)
    assert response.status_code == 201, response.text
    out = response.json()
    assert out["link"].startswith("http://localhost:5173/status/")
    assert out["link"] in out["message"] and "Technical" in out["message"]
    kit = out["kit"]
    assert kit["version"] == 1
    # the kit job ran after the response (the model is unreachable in tests: the fallback)
    fresh = client.get(f"/api/interview-kits/{kit['id']}").json()
    assert fresh["status"] == "ready" and fresh["source"] == "fallback"
    keys = [d["key"] for d in fresh["dimensions"]]
    assert keys == ["python", "sql"]
    python = fresh["dimensions"][0]["questions"]
    assert any(q["claim_id"] == "proj-0" and q["purpose"] == "verify a claim" for q in python)
    assert "Zara" not in json.dumps(fresh)
    assert invite(client, setup).status_code == 409  # once per stage


def test_the_status_link_in_the_message_opens_the_status_page(client, setup):
    link = invite(client, setup).json()["link"]
    token = link.rsplit("/", 1)[1]
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        assert visitor.get(f"/api/public/applications/status/{token}").status_code == 200


def test_only_shortlisted_candidates_can_be_invited(client, setup):
    screened = seed_assessed(setup["job"], "Sam Screened", [3, 3, 3, 3], stage="screened")
    response = client.post(
        f"/api/applications/{screened}/interview-invitations", json={"stage_id": setup["stage"]}
    )
    assert response.status_code == 409


def test_a_stage_of_another_job_is_refused(client, setup):
    other = new_interview_job(client, title="Other")
    ira = assigned_interviewer(other)
    stage = add_stage(other, [ira["id"]])
    response = client.post(
        f"/api/applications/{setup['application']}/interview-invitations",
        json={"stage_id": stage},
    )
    assert response.status_code == 422


def test_regenerating_adds_a_version_and_the_old_one_stays(client, setup):
    first = invite(client, setup).json()["kit"]
    again = client.post(
        f"/api/applications/{setup['application']}/interview-kits/{setup['stage']}/regenerate"
    )
    assert again.status_code == 202
    assert again.json()["version"] == 2
    old = client.get(f"/api/interview-kits/{first['id']}").json()
    assert old["version"] == 1 and old["latest_version"] == 2 and old["status"] == "ready"


def test_regenerating_needs_an_invitation(client, setup):
    response = client.post(
        f"/api/applications/{setup['application']}/interview-kits/{setup['stage']}/regenerate"
    )
    assert response.status_code == 409


def test_an_interviewer_on_the_stage_edits_the_kit_into_a_new_version(client, setup):
    kit = invite(client, setup).json()["kit"]
    login_as(client, setup["ira"])
    current = client.get(f"/api/interview-kits/{kit['id']}").json()
    dims = current["dimensions"]
    dims[0]["questions"][0]["text"] = "Tell me about the hardest bug in your billing service."
    dims[0]["questions"].append({"text": "  ", "purpose": "probe depth"})  # dropped: empty
    saved = client.put(f"/api/interview-kits/{kit['id']}", json={"dimensions": dims})
    assert saved.status_code == 200, saved.text
    new = saved.json()
    assert new["version"] == 2 and new["source"] == "edited"
    first = new["dimensions"][0]["questions"][0]
    assert first["text"].startswith("Tell me about the hardest bug") and first["source"] == "edited"
    # the empty question was dropped
    assert len(new["dimensions"][0]["questions"]) == len(dims[0]["questions"]) - 1
    # an old version cannot be edited
    stale = client.put(f"/api/interview-kits/{kit['id']}", json={"dimensions": dims})
    assert stale.status_code == 409
    with SessionLocal() as db:
        actions = [
            e.action
            for e in db.query(AuditLog)
            .filter_by(entity_id=setup["application"])
            .order_by(AuditLog.id)
            if e.action.startswith("interview_")
        ]
    assert actions[:2] == ["interview_invited", "interview_kit_requested"]
    assert "interview_kit_generated" in actions and actions[-1] == "interview_kit_edited"


def test_an_interviewer_not_on_the_stage_cannot_see_the_kit(client, setup):
    kit = invite(client, setup).json()["kit"]
    other = assigned_interviewer(setup["job"])  # assigned to the job, not on the stage
    login_as(client, other)
    assert client.get(f"/api/interview-kits/{kit['id']}").status_code == 404
    interviews = client.get(f"/api/applications/{setup['application']}/interviews").json()
    assert interviews["stages"] == []
    login_as(client, setup["ira"])
    interviews = client.get(f"/api/applications/{setup['application']}/interviews").json()
    assert [s["stage"]["name"] for s in interviews["stages"]] == ["Technical"]
    assert interviews["stages"][0]["kit"]["version"] == 1


def test_an_interviewer_sees_a_shortlisted_candidate_only_once_invited(client, setup):
    login_as(client, setup["ira"])
    assert client.get(f"/api/applications/{setup['application']}").status_code == 404
    login_as(client, role="recruiter")
    invite(client, setup)
    login_as(client, setup["ira"])
    assert client.get(f"/api/applications/{setup['application']}").status_code == 200


def test_a_new_message_replaces_the_link(client, setup):
    first = invite(client, setup).json()
    second = client.post(f"/api/interview-invitations/{first['invitation']['id']}/message").json()
    assert second["link"] != first["link"]
    old, new = first["link"].rsplit("/", 1)[1], second["link"].rsplit("/", 1)[1]
    with TestClient(app) as visitor:
        visitor.cookies.clear()
        assert visitor.get(f"/api/public/applications/status/{old}").status_code == 404
        assert visitor.get(f"/api/public/applications/status/{new}").status_code == 200


def test_a_failed_kit_job_marks_the_kit_failed(client, setup, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr("backend.app.interview_service.generate_kit", broken)
    kit = invite(client, setup).json()["kit"]
    with SessionLocal() as db:
        job = db.query(QueueJob).filter_by(kind=QueueKind.interview_kit, target_id=kit["id"]).one()
        assert job.status.value == "failed"
    assert client.get(f"/api/interview-kits/{kit['id']}").json()["status"] == "failed"


def _touch(model, application, **fields):
    with SessionLocal() as db:
        row = db.query(model).filter_by(application_id=application).one()
        for name, value in fields.items():
            setattr(row, name, value)
        db.commit()


def test_a_kit_is_marked_out_of_date_after_a_reassessment_or_reverification(client, setup):
    from datetime import datetime

    from backend.app.models import Assessment, Verification, VerificationStatus

    _touch(Assessment, setup["application"], finished_at=datetime(2026, 11, 1, 9, 0))
    with SessionLocal() as db:
        db.add(
            Verification(
                application_id=setup["application"],
                status=VerificationStatus.skipped,
                finished_at=datetime(2026, 11, 1, 9, 5),
                counts={},
                results={},
            )
        )
        db.commit()
    kit = invite(client, setup).json()["kit"]
    fresh = client.get(f"/api/interview-kits/{kit['id']}").json()
    assert fresh["stale"] is False
    with SessionLocal() as db:
        from backend.app.models import InterviewKit

        row = db.get(InterviewKit, kit["id"])
        assert row.assessment_id is not None and row.assessment_at == datetime(2026, 11, 1, 9, 0)

    _touch(Assessment, setup["application"], finished_at=datetime(2026, 11, 2, 9, 0))
    assert client.get(f"/api/interview-kits/{kit['id']}").json()["stale"] is True

    # a regenerated kit is built from the new assessment and is current again
    regenerated = client.post(
        f"/api/applications/{setup['application']}/interview-kits/{setup['stage']}/regenerate"
    ).json()
    assert client.get(f"/api/interview-kits/{regenerated['id']}").json()["stale"] is False
    _touch(Verification, setup["application"], finished_at=datetime(2026, 11, 3, 9, 0))
    assert client.get(f"/api/interview-kits/{regenerated['id']}").json()["stale"] is True
    # the edit of a stale kit stays stale: it still holds the old questions
    login_as(client, setup["ira"])
    current = client.get(f"/api/interview-kits/{regenerated['id']}").json()
    edited = client.put(
        f"/api/interview-kits/{regenerated['id']}", json={"dimensions": current["dimensions"]}
    ).json()
    assert edited["stale"] is True


def test_the_interview_page_carries_the_stale_flag(client, setup):
    from datetime import datetime

    from backend.app.models import Assessment

    kit = invite(client, setup).json()["kit"]
    _touch(Assessment, setup["application"], finished_at=datetime(2026, 12, 1, 9, 0))
    listing = client.get(f"/api/applications/{setup['application']}/interviews").json()
    assert kit["id"] and any(s["kit"]["stale"] for s in listing["stages"] if s["kit"])
