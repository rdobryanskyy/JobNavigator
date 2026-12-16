"""FastAPI route handlers for Application workflow (AC-03, AC-07, AC-08)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import create_engine

from backend.api.errors import APIError
from backend.applications.domain import ApplicationTransitionError
from backend.applications.repository import ApplicationRepository
from backend.applications.schemas import ApplicationCreate, ApplicationResponse
from backend.applications.service import ApplicationService, DocumentsMissingError, DuplicateApplicationError
from backend.config import DATABASE_URL
from backend.documents.repository import DocumentRepository

router = APIRouter(prefix="/api/applications", tags=["applications"])

# Module-level engine — created once per process, not per request (#13).
_engine = create_engine(DATABASE_URL)


def _get_app_repo() -> ApplicationRepository:
    with _engine.connect() as conn:
        yield ApplicationRepository(conn)
        conn.commit()


def _get_doc_repo() -> DocumentRepository:
    with _engine.connect() as conn:
        yield DocumentRepository(conn)
        conn.commit()


def get_application_service(
    app_repo: ApplicationRepository = Depends(_get_app_repo),
    doc_repo: DocumentRepository = Depends(_get_doc_repo),
) -> ApplicationService:
    """Dependency: build an ApplicationService."""
    return ApplicationService(app_repo=app_repo, doc_repo=doc_repo)


@router.get("", response_model=list[ApplicationResponse])
def list_applications(
    service: ApplicationService = Depends(get_application_service),
):
    """Return all applications sorted by status and date."""
    return service.list_all()


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_application(
    body: ApplicationCreate,
    service: ApplicationService = Depends(get_application_service),
) -> ApplicationResponse:
    """Create a Draft Application (AC-03).

    Returns 409 when an Applied application already exists for the same job (AC-08).
    """
    try:
        result = service.create(job_id=body.job_id, notes=body.notes)
    except DuplicateApplicationError as exc:
        raise APIError(
            status.HTTP_409_CONFLICT,
            "application.duplicate",
            str(exc),
            details={
                "existing_application_id": exc.existing_id,
                "submitted_at": exc.submitted_at.isoformat() if exc.submitted_at else None,
            },
        ) from exc
    return ApplicationResponse(**result)


@router.post("/{application_id}/approve", response_model=ApplicationResponse)
def approve_application(
    application_id: int,
    service: ApplicationService = Depends(get_application_service),
) -> ApplicationResponse:
    """Approve a Documents Ready application (AC-07)."""
    try:
        result = service.approve(application_id=application_id)
    except DocumentsMissingError as exc:
        raise APIError(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "application.documents_missing",
            str(exc),
        ) from exc
    except ApplicationTransitionError as exc:
        raise APIError(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "application.invalid_transition",
            exc.reason,
        ) from exc
    return ApplicationResponse(**result)


@router.post("/{application_id}/withdraw", response_model=ApplicationResponse)
def withdraw_application(
    application_id: int,
    service: ApplicationService = Depends(get_application_service),
) -> ApplicationResponse:
    """Withdraw an application (AC-07)."""
    try:
        result = service.withdraw(application_id=application_id)
    except ApplicationTransitionError as exc:
        raise APIError(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "application.invalid_transition",
            exc.reason,
        ) from exc
    return ApplicationResponse(**result)
