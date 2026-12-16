"""FastAPI entry point for JobNavigator DE."""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.applications.handlers import router as applications_router
from backend.documents.handlers import router as documents_router
from backend.jobs.handlers import router as jobs_router
from backend.search.handlers import router as search_profiles_router
from backend.sources.registry.handlers import router as sources_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("jobnavigator")

app = FastAPI(
    title="JobNavigator DE",
    description="German IT job aggregator with AI scoring and CV generation.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(sources_router)
app.include_router(jobs_router)
app.include_router(search_profiles_router)
app.include_router(documents_router)
app.include_router(applications_router)


@app.get("/health")
def health() -> dict:
    """Health check endpoint."""
    return {"status": "ok"}
