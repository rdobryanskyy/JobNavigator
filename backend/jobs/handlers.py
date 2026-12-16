"""FastAPI route handlers for Job search (AC-01, AC-11)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import create_engine

from backend.config import DATABASE_URL
from backend.jobs.repository import JobRepository
from backend.jobs.schemas import JobListResponse, JobResponse

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

# Module-level engine — created once per process, not per request (#13).
_engine = create_engine(DATABASE_URL)


def get_job_repo() -> JobRepository:
    """Dependency: return a JobRepository connected to the app DB."""
    with _engine.connect() as conn:
        yield JobRepository(conn)
        conn.commit()


@router.get("", response_model=JobListResponse)
def list_jobs(
    title: Optional[str] = None,
    skills: Optional[str] = None,
    locations: Optional[str] = None,
    language: Optional[str] = None,
    experience_level: Optional[str] = None,
    salary_min: Optional[float] = None,
    salary_max: Optional[float] = None,
    repo: JobRepository = Depends(get_job_repo),
) -> JobListResponse:
    """Return jobs filtered by query parameters, sorted by ai_score DESC (AC-01).

    Sets ai_scoring_unavailable=true when any job has scoring_status=unavailable (AC-11).
    """
    filters: dict = {}
    if title:
        filters["job_titles"] = [title]
    if skills:
        filters["skills"] = [s.strip() for s in skills.split(",") if s.strip()]
    if locations:
        filters["locations"] = [loc.strip() for loc in locations.split(",") if loc.strip()]
    if language:
        filters["languages"] = [language]
    if experience_level:
        filters["experience_levels"] = [experience_level]
    if salary_min is not None:
        filters["salary_min"] = salary_min
    if salary_max is not None:
        filters["salary_max"] = salary_max

    rows = repo.search(filters)
    items = [JobResponse(**row) for row in rows]
    unavailable = any(item.scoring_status == "unavailable" for item in items)
    return JobListResponse(items=items, ai_scoring_unavailable=unavailable, total=len(items))
