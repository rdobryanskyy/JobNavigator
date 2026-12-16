"""FastAPI route handlers for Master CV upload and document generation.

AC-02: generate-documents response includes fact_sources.
AC-05: generate-documents returns 422 when no Master CV exists.
AC-06: generate-documents response includes unverified_facts.
AC-10: generate-documents response includes stale_warning.
AC-14: POST /api/master-cv saves a new version.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import create_engine

from backend.config import DATABASE_URL
from backend.documents.generation import DocumentGenerationService, MasterCVRequired
from backend.documents.repository import DocumentRepository
from backend.documents.schemas import (
    GenerateDocumentsRequest,
    GenerateDocumentsResponse,
    MasterCVResponse,
    MasterCVUpload,
)

router = APIRouter(tags=["documents"])


def _get_engine():
    return create_engine(DATABASE_URL)


def get_doc_repo() -> DocumentRepository:
    """Dependency: return a DocumentRepository connected to the app DB."""
    with _get_engine().connect() as conn:
        yield DocumentRepository(conn)
        conn.commit()


def get_generation_service(
    doc_repo: DocumentRepository = Depends(get_doc_repo),
) -> DocumentGenerationService:
    """Dependency: build a DocumentGenerationService with a no-op AI provider.

    In production the worker performs AI generation. The handler stores
    the result that the worker produces. For the generate-documents endpoint,
    a lightweight AI provider is wired here for immediate on-demand generation.
    """
    from backend.ai.provider import AIProvider

    ai = AIProvider()
    return DocumentGenerationService(doc_repo=doc_repo, ai_provider=ai)


@router.post("/api/master-cv", response_model=MasterCVResponse, status_code=status.HTTP_201_CREATED)
def upload_master_cv(
    body: MasterCVUpload,
    repo: DocumentRepository = Depends(get_doc_repo),
) -> MasterCVResponse:
    """Upload a new Master CV version (AC-14).

    Each call creates a new version row. The latest row (highest id) is
    the current Master CV.
    """
    try:
        current = repo.get_current_master_cv()
        next_version = current["version"] + 1
    except Exception:
        next_version = 1

    result = repo.create_master_cv(
        content=body.content,
        file_path=None,
        format=body.format,
        file_name=body.file_name,
        version=next_version,
    )
    return MasterCVResponse(**result)


@router.post(
    "/api/applications/{application_id}/generate-documents",
    response_model=GenerateDocumentsResponse,
)
def generate_documents(
    application_id: int,
    body: GenerateDocumentsRequest,
    service: DocumentGenerationService = Depends(get_generation_service),
) -> GenerateDocumentsResponse:
    """Generate a Tailored CV for the application (AC-02, AC-05, AC-06, AC-10).

    Returns 422 when no Master CV has been uploaded (AC-05).
    Sets stale_warning=true when the job posting is older than 7 days (AC-10).
    Includes fact_sources and unverified_facts in the response (AC-02, AC-06).
    """
    try:
        result = service.generate(
            application_id=application_id,
            job={},
            language=body.language,
        )
    except MasterCVRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return GenerateDocumentsResponse(
        content=result.content,
        language=result.language,
        fact_sources=result.fact_sources,
        unverified_facts=result.unverified_facts,
        stale_warning=result.stale_warning,
    )
