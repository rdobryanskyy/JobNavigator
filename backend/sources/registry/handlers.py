"""FastAPI route handlers for the Source Registry (AC-04, AC-12, AC-13)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import create_engine

from backend.api.errors import APIError
from backend.config import DATABASE_URL
from backend.sources.registry.repository import JobSourceNotFoundError, SourceRepository
from backend.sources.registry.schemas import (
    JobSourceCreate,
    JobSourceEnableRequest,
    JobSourcePage,
    JobSourceResponse,
    JobSourceUpdate,
)

router = APIRouter(prefix="/api/sources", tags=["sources"])

# Module-level engine — created once per process, not per request (#13).
_engine = create_engine(DATABASE_URL)


def get_source_repo() -> SourceRepository:
    """Dependency: return a SourceRepository connected to the app DB."""
    with _engine.connect() as conn:
        yield SourceRepository(conn)
        conn.commit()


@router.get("", response_model=JobSourcePage)
def list_sources(repo: SourceRepository = Depends(get_source_repo)):
    """Return all job sources in a pagination envelope (AC-12, finding #20)."""
    items = repo.list_all()
    return JobSourcePage(items=items)


@router.post("", response_model=JobSourceResponse, status_code=status.HTTP_201_CREATED)
def create_source(body: JobSourceCreate, repo: SourceRepository = Depends(get_source_repo)):
    """Create a new job source (AC-04)."""
    return repo.create(
        name=body.name,
        adapter_type=body.adapter_type,
        url=body.url,
        schedule=body.schedule,
        is_enabled=body.is_enabled,
    )


@router.get("/{source_id}", response_model=JobSourceResponse)
def get_source(source_id: int, repo: SourceRepository = Depends(get_source_repo)):
    try:
        return repo.get(source_id)
    except JobSourceNotFoundError:
        raise APIError(404, "source.not_found", f"Source {source_id} not found.")


@router.put("/{source_id}", response_model=JobSourceResponse)
def update_source(
    source_id: int,
    body: JobSourceUpdate,
    repo: SourceRepository = Depends(get_source_repo),
):
    """Update a job source (AC-13)."""
    try:
        return repo.update(source_id, **body.model_dump(exclude_none=True))
    except JobSourceNotFoundError:
        raise APIError(404, "source.not_found", f"Source {source_id} not found.")


@router.patch("/{source_id}/enable", response_model=JobSourceResponse)
def set_source_enabled(
    source_id: int,
    body: JobSourceEnableRequest,
    repo: SourceRepository = Depends(get_source_repo),
):
    """Enable or disable a job source (AC-13)."""
    try:
        return repo.set_enabled(source_id, enabled=body.is_enabled)
    except JobSourceNotFoundError:
        raise APIError(404, "source.not_found", f"Source {source_id} not found.")


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: int, repo: SourceRepository = Depends(get_source_repo)):
    try:
        repo.delete(source_id)
    except JobSourceNotFoundError:
        raise APIError(404, "source.not_found", f"Source {source_id} not found.")
