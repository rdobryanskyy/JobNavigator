"""FastAPI route handlers for Search Profile management."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi import status
from sqlalchemy import create_engine

from backend.config import DATABASE_URL
from backend.search.repository import SearchProfileRepository
from backend.search.schemas import SearchProfileCreate, SearchProfileResponse

router = APIRouter(prefix="/api/search-profiles", tags=["search-profiles"])


def _get_engine():
    return create_engine(DATABASE_URL)


def get_search_profile_repo() -> SearchProfileRepository:
    """Dependency: return a SearchProfileRepository connected to the app DB."""
    with _get_engine().connect() as conn:
        yield SearchProfileRepository(conn)
        conn.commit()


@router.get("", response_model=list[SearchProfileResponse])
def list_search_profiles(
    repo: SearchProfileRepository = Depends(get_search_profile_repo),
):
    """Return all search profiles."""
    return repo.list_all()


@router.post("", response_model=SearchProfileResponse, status_code=status.HTTP_201_CREATED)
def create_search_profile(
    body: SearchProfileCreate,
    repo: SearchProfileRepository = Depends(get_search_profile_repo),
):
    """Create a new search profile."""
    return repo.create(
        name=body.name,
        job_titles=body.job_titles,
        skills=body.skills,
        locations=body.locations,
        salary_min=body.salary_min,
        salary_max=body.salary_max,
        languages=body.languages,
        experience_levels=body.experience_levels,
        is_active=body.is_active,
    )
