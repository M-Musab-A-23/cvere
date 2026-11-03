"""Request and response shapes for the API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from .models import JobStatus


class JobCreate(BaseModel):
    title: str
    description: str


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str
    status: JobStatus
    created_at: datetime


class ApplicationOut(BaseModel):
    id: int
    job_id: int
    candidate_id: int
    stage: str
    consent_given: bool
    created_at: datetime | None = None
    parse_status: str  # parsed | partial | failed
    parse_error: str | None = None
    profile: dict | None = None  # parsed profile, without the raw CV text
