"""What each role may see of a job and its applications.

Admins and recruiters see every job and every application. An interviewer sees only the jobs they
are assigned to (`JobInterviewer`), and of those only the applications in the interview stages:
shortlisted and invited to an interview stage, interview scheduled, interviewed, decided.
Anything else looks like it does not exist to them, so a guessed id tells them nothing.
"""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import Application, ApplicationStage, Job, User

STAFF_ROLES = ("admin", "recruiter")

# Stages that are interview stages for every candidate in them. A shortlisted candidate is in
# the interviews once invited to a stage.
INTERVIEWER_STAGES = (
    ApplicationStage.interview_scheduled,
    ApplicationStage.interviewed,
    ApplicationStage.decided,
)


def is_staff(user: User) -> bool:
    return user.role.value in STAFF_ROLES


def can_see_job(user: User, job: Job) -> bool:
    return is_staff(user) or user.id in job.interviewer_ids


def in_interview_stage(application: Application) -> bool:
    if application.stage == ApplicationStage.shortlisted:
        return bool(application.invitations)
    return application.stage in INTERVIEWER_STAGES


def can_see(user: User, application: Application) -> bool:
    if is_staff(user):
        return True
    return can_see_job(user, application.job) and in_interview_stage(application)


def visible_job(db: Session, user: User, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None or not can_see_job(user, job):
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def visible_application(db: Session, user: User, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None or not can_see(user, application):
        raise HTTPException(status_code=404, detail="Application not found")
    return application
