"""Application workflow service: creation, approval, and duplicate Applied guard.

AC-03: create returns a Draft Application. Transitions follow ADR-0008.
AC-07: Transition to Documents Ready is blocked without attached documents.
       Approve transitions to Approved.
AC-08: Creating a second Application for a job with status Applied raises
       DuplicateApplicationError with the existing Application ID and submitted_at.
"""
from __future__ import annotations

import datetime
import logging
from typing import TYPE_CHECKING

from backend.applications.domain import ApplicationState, transition

if TYPE_CHECKING:
    from backend.applications.repository import ApplicationRepository
    from backend.documents.repository import DocumentRepository

logger = logging.getLogger(__name__)


class DuplicateApplicationError(Exception):
    """Raised when an Applied application already exists for the job (AC-08)."""

    def __init__(self, existing_id: int, submitted_at: datetime.datetime | None) -> None:
        self.existing_id = existing_id
        self.submitted_at = submitted_at
        super().__init__(
            f"An Applied application (id={existing_id}) already exists for this job "
            f"(submitted_at={submitted_at})."
        )


class DocumentsMissingError(Exception):
    """Raised when approve() is called without a Tailored CV attached (AC-07)."""


class ApplicationService:
    """Workflow service for the application lifecycle."""

    def __init__(
        self,
        app_repo: "ApplicationRepository",
        doc_repo: "DocumentRepository",
    ) -> None:
        self._app_repo = app_repo
        self._doc_repo = doc_repo

    def list_all(self) -> list[dict]:
        """Return all applications sorted by status and date."""
        return self._app_repo.list_all()

    def create(self, *, job_id: int, notes: str | None = None) -> dict:
        """Create a Draft Application for the given job.

        Raises DuplicateApplicationError when an Applied application already
        exists for the same job (AC-08).
        """
        existing = self._app_repo.find_applied_for_job(job_id)
        if existing is not None:
            raise DuplicateApplicationError(
                existing_id=existing["id"],
                submitted_at=existing.get("submitted_at"),
            )
        return self._app_repo.create(job_id=job_id, notes=notes)

    def mark_documents_ready(self, *, application_id: int) -> dict:
        """Transition from draft to documents_ready (AC-03, AC-07)."""
        app = self._app_repo.get(application_id)
        new_state = transition(
            ApplicationState(app["status"]),
            ApplicationState.DOCUMENTS_READY,
        )
        return self._app_repo.update_status(application_id, status=new_state.value)

    def approve(self, *, application_id: int) -> dict:
        """Transition from documents_ready to approved.

        Raises DocumentsMissingError when no Tailored CV is attached (AC-07).
        """
        app = self._app_repo.get(application_id)
        current = ApplicationState(app["status"])

        # Approval from documents_ready requires a Tailored CV.
        if current in (ApplicationState.DOCUMENTS_READY, ApplicationState.DRAFT):
            tailored_cv = self._doc_repo.get_tailored_cv(application_id)
            if tailored_cv is None:
                raise DocumentsMissingError(
                    "A Tailored CV must be generated before the application can be approved."
                )

        new_state = transition(current, ApplicationState.APPROVED)
        return self._app_repo.update_status(application_id, status=new_state.value)

    def mark_applied(self, *, application_id: int) -> dict:
        """Transition from approved to applied (AC-03)."""
        app = self._app_repo.get(application_id)
        new_state = transition(ApplicationState(app["status"]), ApplicationState.APPLIED)
        now = datetime.datetime.now(datetime.timezone.utc)
        return self._app_repo.update_status(
            application_id, status=new_state.value, submitted_at=now
        )

    def withdraw(self, *, application_id: int) -> dict:
        """Withdraw the application from any non-terminal state (AC-07)."""
        app = self._app_repo.get(application_id)
        new_state = transition(ApplicationState(app["status"]), ApplicationState.WITHDRAWN)
        return self._app_repo.update_status(application_id, status=new_state.value)
