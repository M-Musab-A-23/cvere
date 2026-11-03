"""Shared test helpers."""

from datetime import UTC, datetime

from agents.rubric.fallback import fallback_rubric
from backend.app.db import SessionLocal
from backend.app.models import Rubric, RubricSource, RubricStatus


def open_job(client, job_id: int) -> None:
    """Give the job an approved rubric, then publish it through the API."""
    draft = fallback_rubric("Role", "Python and SQL experience.")
    with SessionLocal() as db:
        db.add(
            Rubric(
                job_id=job_id,
                version=1,
                status=RubricStatus.approved,
                source=RubricSource.fallback,
                dimensions=[d.model_dump() for d in draft.dimensions],
                approved_by="Sam",
                approved_at=datetime.now(UTC).replace(tzinfo=None),
            )
        )
        db.commit()
    published = client.post(f"/api/jobs/{job_id}/publish")
    assert published.status_code == 200, published.text


def new_open_job(client, **fields) -> int:
    payload = {"title": "Lecturer", "description": "Teach.", **fields}
    job_id = client.post("/api/jobs", json=payload).json()["id"]
    open_job(client, job_id)
    return job_id
