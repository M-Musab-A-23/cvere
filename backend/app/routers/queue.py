"""The background job queue, for the recruiter's header."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import auth, queue_service
from ..db import get_db

router = APIRouter(prefix="/api/jobs", tags=["queue"])


@router.get("/queue", dependencies=[Depends(auth.anyone)])
def get_queue(db: Session = Depends(get_db)):
    """Jobs by status and by kind, the running jobs with the seconds they have been running, and
    a summary of the model worker (`model.busy`, `model.queued`, `model.running`)."""
    return queue_service.stats(db)
