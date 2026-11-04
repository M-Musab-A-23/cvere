"""CVere API entry point. Run from the repository root:

uvicorn backend.app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import llm, models  # noqa: F401  (importing models registers the tables)
from .config import settings
from .db import Base, add_missing_columns, engine
from .recovery import recover_interrupted_jobs
from .routers import applications, compare, jobs, public, ranking, rubrics


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Creates tables on first run. To be replaced by migrations once the schema settles.
    Base.metadata.create_all(bind=engine)
    add_missing_columns()
    recover_interrupted_jobs()
    yield


app = FastAPI(title="CVere API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(jobs.router)
app.include_router(applications.router)
app.include_router(applications.applications_router)
app.include_router(ranking.router)
app.include_router(compare.router)
app.include_router(ranking.applications_router)
app.include_router(rubrics.router)
app.include_router(rubrics.rubrics_router)
app.include_router(public.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "llm_model": settings.llm_model, "llm_available": llm.is_available()}
