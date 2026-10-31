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
