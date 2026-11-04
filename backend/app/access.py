"""What each role may see of an application.

Admins and recruiters see every application. Interviewers see the shortlisted ones and those
after them (assigning an interviewer to a candidate comes with scheduling; until then every
shortlisted candidate is visible to every interviewer). Anything else looks like it does not
exist to them, so a guessed id tells them nothing.
"""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import Application, ApplicationStage, User

INTERVIEWER_STAGES = (
    ApplicationStage.shortlisted,
    ApplicationStage.scheduled,
    ApplicationStage.interviewed,
    ApplicationStage.decided,
)


def can_see(user: User, application: Application) -> bool:
    if user.role.value in ("admin", "recruiter"):
        return True
    return application.stage in INTERVIEWER_STAGES


def visible_application(db: Session, user: User, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None or not can_see(user, application):
        raise HTTPException(status_code=404, detail="Application not found")
    return application
