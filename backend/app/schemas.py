"""Request and response shapes for the API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .models import JobStatus, RubricSource, RubricStatus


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


class RubricActor(BaseModel):
    """Optional body for rubric actions; the actor defaults to the recruiter."""

    actor: str = Field(default="recruiter", min_length=1, max_length=200)


class RubricApprove(BaseModel):
    approved_by: str = Field(min_length=1, max_length=200)


class RubricEdit(BaseModel):
    dimensions: list[dict]
    notes: list[str] = Field(default_factory=list)
    edited_by: str = Field(default="recruiter", min_length=1, max_length=200)


class RubricStarted(BaseModel):
    id: int
    job_id: int
    version: int
    status: RubricStatus


class RubricSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    status: RubricStatus
    source: RubricSource | None
    created_at: datetime


class RubricOut(RubricSummary):
    job_id: int
    dimensions: list[dict]
    notes: list[str]
    warnings: list[str]
    error: str | None
    approved_at: datetime | None
    approved_by: str | None
    is_current: bool  # the highest approved version of the job
