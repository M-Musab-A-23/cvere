"""CVere API entry point. Run from the repository root:

uvicorn backend.app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import auth as auth_module
from . import llm, models  # noqa: F401  (importing models registers the tables)
from .config import settings
from .db import engine
from .errors import BodySizeLimitMiddleware, InternalErrorMiddleware, install_error_handlers
from .frontend import frontend_app
from .handlers import build_runners, recover
from .migrate import check_schema_current
from .routers import (
    activity,
    applications,
    auth,
    board,
    candidate,
    compare,
    dashboard,
    decisions,
    demographics,
    fairness,
    feedback,
    interview_plan,
    interviewers,
    interviews,
    jobs,
    notes,
    offers,
    privacy,
    public,
    public_interviews,
    ranking,
    reviews,
    rubrics,
    scheduling,
    scorecards,
    users,
)
from .routers import queue as queue_router
from .security_headers import SecurityHeadersMiddleware, StrictCORSMiddleware
from .startup_checks import check_production
from .storage import check_storage_paths


@asynccontextmanager
async def lifespan(app: FastAPI):
    check_production(settings)  # before anything else: a bad configuration never starts
    # The schema is made by `alembic upgrade head`, never here.
    check_schema_current(engine)
    check_storage_paths()
    recover()
    runners = build_runners() if settings.job_workers else []
    for runner in runners:
        runner.start()
    try:
        yield
    finally:
        for runner in runners:
            runner.stop()


# The documentation pages show every route and schema; they are for development only.
_docs = settings.environment != "production"
app = FastAPI(
    title="CVere API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)
# Only the configured front end origins, and only they get credentials (an exact list, never "*").
app.add_middleware(
    StrictCORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", auth_module.CSRF_HEADER],
    max_age=600,
)
install_error_handlers(app)
# The last one added is the outermost: security headers, then the plain 500, then the body limit,
# then CORS. So every response, a 500 or a 413 included, gets the headers.
app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
app.add_middleware(InternalErrorMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.include_router(auth.router)
app.include_router(activity.router)
app.include_router(users.router)
app.include_router(notes.router)
app.include_router(queue_router.router)  # before jobs: /api/jobs/queue is not a job id
app.include_router(jobs.router)
app.include_router(board.router)
app.include_router(interviewers.router)
app.include_router(interview_plan.router)
app.include_router(interviews.router)
app.include_router(scheduling.router)
app.include_router(scorecards.router)
app.include_router(decisions.router)
app.include_router(feedback.router)
app.include_router(offers.router)
app.include_router(offers.public_router)
app.include_router(reviews.router)
app.include_router(reviews.public_router)
app.include_router(dashboard.router)
app.include_router(fairness.router)
app.include_router(applications.router)
app.include_router(applications.applications_router)
app.include_router(candidate.router)
app.include_router(ranking.router)
app.include_router(compare.router)
app.include_router(ranking.applications_router)
app.include_router(rubrics.router)
app.include_router(rubrics.rubrics_router)
app.include_router(public.router)
app.include_router(public_interviews.router)
app.include_router(demographics.public_router)
app.include_router(privacy.public_router)
app.include_router(privacy.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "llm_model": settings.llm_model, "llm_available": llm.is_available()}


# Last, so every API route is matched before the front end's catch-all.
if settings.frontend_dist and (spa := frontend_app(settings.frontend_dist)) is not None:
    app.mount("/", spa, name="frontend")
