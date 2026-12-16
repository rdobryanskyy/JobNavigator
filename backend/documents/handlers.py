"""FastAPI route handlers for Master CV upload and document generation.

AC-02: generate-documents response includes fact_sources.
AC-05: generate-documents returns 422 when no Master CV exists.
AC-06: generate-documents response includes unverified_facts.
AC-10: generate-documents returns 409 stale_warning when job is older than 7 days.
AC-14: POST /api/master-cv saves a new version; GET /api/master-cv returns current.

Findings fixed:
  #5: Pass real job dict to generate().
  #6: stale_acknowledged query param; 409 when stale and not acknowledged.
  #7: Route path is POST /api/applications/{id}/documents.
  #8: Added GET /api/master-cv and GET /api/master-cv/history.
  #9: Added GET .../tailored-cv and GET .../cover-letter.
  #13: Module-level engine; not created per request.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy import create_engine

from backend.api.errors import APIError
from backend.applications.repository import ApplicationRepository
from backend.config import DATABASE_URL
from backend.documents.generation import DocumentGenerationService, MasterCVRequired, _is_stale
from backend.documents.repository import DocumentRepository, MasterCVNotFoundError
from backend.documents.schemas import (
    CoverLetterResponse,
    GeneratedDocumentsResponse,
    MasterCVHistoryPage,
    MasterCVResponse,
    MasterCVUpload,
    TailoredCVResponse,
)
from backend.jobs.repository import JobNotFoundError, JobRepository

router = APIRouter(tags=["documents"])

# Module-level engine — created once per process, not per request (#13).
_engine = create_engine(DATABASE_URL)


def get_doc_repo() -> DocumentRepository:
    """Dependency: return a DocumentRepository connected to the app DB."""
    with _engine.connect() as conn:
        yield DocumentRepository(conn)
        conn.commit()


def get_docs_app_repo() -> ApplicationRepository:
    """Dependency: return an ApplicationRepository for the documents handler."""
    with _engine.connect() as conn:
        yield ApplicationRepository(conn)
        conn.commit()


def get_docs_job_repo() -> JobRepository:
    """Dependency: return a JobRepository for the documents handler."""
    with _engine.connect() as conn:
        yield JobRepository(conn)
        conn.commit()


def get_generation_service(
    doc_repo: DocumentRepository = Depends(get_doc_repo),
) -> DocumentGenerationService:
    """Dependency: build a DocumentGenerationService with an AI provider."""
    from backend.ai.provider import AIProvider

    ai = AIProvider()
    return DocumentGenerationService(doc_repo=doc_repo, ai_provider=ai)


# ------------------------------------------------------------------
# Master CV (AC-14)
# ------------------------------------------------------------------


@router.get("/api/master-cv", response_model=MasterCVResponse)
def get_master_cv(
    repo: DocumentRepository = Depends(get_doc_repo),
) -> MasterCVResponse:
    """Return the current Master CV (highest version) (AC-14, finding #8).

    Returns 404 when no Master CV has been uploaded yet.
    """
    try:
        result = repo.get_current_master_cv()
    except MasterCVNotFoundError:
        raise APIError(
            status.HTTP_404_NOT_FOUND,
            "master_cv.not_found",
            "No Master CV has been uploaded yet. Upload a Master CV first.",
        )
    return MasterCVResponse(**result)


@router.get("/api/master-cv/history", response_model=MasterCVHistoryPage)
def list_master_cv_history(
    repo: DocumentRepository = Depends(get_doc_repo),
) -> MasterCVHistoryPage:
    """Return all Master CV versions in descending order (AC-14, finding #8)."""
    rows = repo.list_master_cvs()
    return MasterCVHistoryPage(items=[MasterCVResponse(**r) for r in rows])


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


# ------------------------------------------------------------------
# Document generation (AC-02, AC-05, AC-06, AC-10)
# ------------------------------------------------------------------


@router.post(
    "/api/applications/{application_id}/documents",
    response_model=GeneratedDocumentsResponse,
)
def generate_documents(
    application_id: int,
    stale_acknowledged: bool = False,
    language: Optional[str] = "de",
    app_repo: ApplicationRepository = Depends(get_docs_app_repo),
    job_repo: JobRepository = Depends(get_docs_job_repo),
    doc_repo: DocumentRepository = Depends(get_doc_repo),
    service: DocumentGenerationService = Depends(get_generation_service),
) -> GeneratedDocumentsResponse:
    """Generate Tailored CV and Cover Letter for an application.

    Two-step staleness flow (AC-10):
      - Returns 409 job.stale_warning when the job is older than 7 days
        and stale_acknowledged is false.
      - Proceed normally when stale_acknowledged is true.

    Returns 422 master_cv.missing when no Master CV has been uploaded (AC-05).
    Returns 404 application.not_found or job.not_found when the resource is missing.
    """
    # Get application to find job_id.
    try:
        application = app_repo.get(application_id)
    except (ValueError, Exception):
        raise APIError(
            status.HTTP_404_NOT_FOUND,
            "application.not_found",
            f"No application found with ID {application_id}.",
        )

    # Get real job for staleness check and generation context (#5).
    try:
        job = job_repo.get(application["job_id"])
    except JobNotFoundError:
        raise APIError(
            status.HTTP_404_NOT_FOUND,
            "job.not_found",
            f"No job found with ID {application['job_id']}.",
        )

    # AC-10: return 409 stale_warning when job is stale and not acknowledged (#6).
    if _is_stale(job.get("last_updated_from_source")) and not stale_acknowledged:
        import datetime as dt

        last_updated = job["last_updated_from_source"]
        if last_updated.tzinfo is None:
            last_updated = last_updated.replace(tzinfo=dt.timezone.utc)
        days = (dt.datetime.now(dt.timezone.utc) - last_updated).days
        raise APIError(
            status.HTTP_409_CONFLICT,
            "job.stale_warning",
            f"This job has not been updated from the source for {days} days. It may be outdated.",
            details={"days_since_update": days, "source_url": job.get("url")},
        )

    # AC-05: generate documents; raises MasterCVRequired when no Master CV.
    try:
        result = service.generate(
            application_id=application_id,
            job=job,
            language=language or "de",
        )
    except MasterCVRequired as exc:
        raise APIError(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "master_cv.missing",
            str(exc),
        )

    # Persist Tailored CV (AC-02, AC-06).
    master_cv = doc_repo.get_current_master_cv()
    tailored_cv_row = doc_repo.create_tailored_cv(
        application_id=application_id,
        master_cv_id=master_cv["id"],
        job_id=job["id"],
        content=result.content,
        format="markdown",
        language=result.language,
        fact_sources=result.fact_sources,
        unverified_facts=result.unverified_facts,
    )

    # Generate and persist Cover Letter (AC-02).
    cover_letter_content = service.generate_cover_letter(
        job=job,
        language=result.language,
        master_cv=master_cv,
    )
    cover_letter_row = doc_repo.create_cover_letter(
        application_id=application_id,
        job_id=job["id"],
        content=cover_letter_content,
        format="markdown",
        language=result.language,
    )

    # Transition application to documents_ready.
    app_repo.update_status(application_id, status="documents_ready")

    return GeneratedDocumentsResponse(
        application_id=application_id,
        status="documents_ready",
        tailored_cv=TailoredCVResponse(**tailored_cv_row),
        cover_letter=CoverLetterResponse(**cover_letter_row),
    )


# ------------------------------------------------------------------
# Document retrieval (finding #9, AC-02, AC-03)
# ------------------------------------------------------------------


@router.get(
    "/api/applications/{application_id}/documents/tailored-cv",
    response_model=TailoredCVResponse,
)
def get_tailored_cv(
    application_id: int,
    repo: DocumentRepository = Depends(get_doc_repo),
) -> TailoredCVResponse:
    """Return the Tailored CV for an application (finding #9, AC-02)."""
    row = repo.get_tailored_cv(application_id)
    if row is None:
        raise APIError(
            status.HTTP_404_NOT_FOUND,
            "tailored_cv.not_found",
            f"No Tailored CV found for application {application_id}.",
        )
    return TailoredCVResponse(**row)


@router.get(
    "/api/applications/{application_id}/documents/cover-letter",
    response_model=CoverLetterResponse,
)
def get_cover_letter(
    application_id: int,
    repo: DocumentRepository = Depends(get_doc_repo),
) -> CoverLetterResponse:
    """Return the Cover Letter for an application (finding #9, AC-02)."""
    row = repo.get_cover_letter(application_id)
    if row is None:
        raise APIError(
            status.HTTP_404_NOT_FOUND,
            "cover_letter.not_found",
            f"No Cover Letter found for application {application_id}.",
        )
    return CoverLetterResponse(**row)
