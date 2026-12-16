"""Unit tests for Application workflow service.

AC-03: create returns a Draft Application.
AC-07: Approve transitions status to Approved.
AC-08: Creating a second Applied application raises a conflict error.
       Withdraw succeeds from Draft, Documents Ready, and Approved only.
"""
from unittest.mock import MagicMock, call
import datetime

import pytest

from backend.applications.service import (
    ApplicationService,
    DuplicateApplicationError,
    DocumentsMissingError,
)
from backend.applications.domain import ApplicationState


def _mock_repos(*, existing_applied=None, existing_app=None):
    app_repo = MagicMock()
    doc_repo = MagicMock()

    app_repo.find_applied_for_job.return_value = existing_applied
    if existing_app:
        app_repo.get.return_value = existing_app
    else:
        app_repo.get.return_value = {
            "id": 1,
            "job_id": 10,
            "status": "draft",
        }
    app_repo.create.return_value = {"id": 1, "job_id": 10, "status": "draft"}
    app_repo.update_status.side_effect = lambda app_id, *, status, **kw: {
        "id": app_id, "job_id": 10, "status": status
    }
    return app_repo, doc_repo


class TestCreateApplication:
    def test_create_returns_draft(self):
        app_repo, doc_repo = _mock_repos()
        svc = ApplicationService(app_repo, doc_repo)
        result = svc.create(job_id=10)
        assert result["status"] == "draft"
        app_repo.create.assert_called_once_with(job_id=10, notes=None)

    def test_create_raises_on_existing_applied(self):
        existing = {
            "id": 5,
            "job_id": 10,
            "status": "applied",
            "submitted_at": datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc),
        }
        app_repo, doc_repo = _mock_repos(existing_applied=existing)
        svc = ApplicationService(app_repo, doc_repo)
        with pytest.raises(DuplicateApplicationError) as exc_info:
            svc.create(job_id=10)
        assert exc_info.value.existing_id == 5
        assert exc_info.value.submitted_at == existing["submitted_at"]


class TestApproveApplication:
    def test_approve_transitions_to_approved(self):
        app_repo, doc_repo = _mock_repos(
            existing_app={"id": 1, "job_id": 10, "status": "documents_ready"}
        )
        doc_repo.get_tailored_cv.return_value = {"id": 1}
        svc = ApplicationService(app_repo, doc_repo)
        result = svc.approve(application_id=1)
        assert result["status"] == "approved"

    def test_approve_blocked_without_documents(self):
        app_repo, doc_repo = _mock_repos(
            existing_app={"id": 1, "job_id": 10, "status": "draft"}
        )
        doc_repo.get_tailored_cv.return_value = None
        svc = ApplicationService(app_repo, doc_repo)
        with pytest.raises(DocumentsMissingError):
            svc.approve(application_id=1)


class TestWithdrawApplication:
    def _withdraw_from(self, status: str):
        app_repo, doc_repo = _mock_repos(
            existing_app={"id": 1, "job_id": 10, "status": status}
        )
        svc = ApplicationService(app_repo, doc_repo)
        return svc.withdraw(application_id=1)

    def test_withdraw_from_draft(self):
        result = self._withdraw_from("draft")
        assert result["status"] == "withdrawn"

    def test_withdraw_from_documents_ready(self):
        result = self._withdraw_from("documents_ready")
        assert result["status"] == "withdrawn"

    def test_withdraw_from_approved(self):
        result = self._withdraw_from("approved")
        assert result["status"] == "withdrawn"

    def test_withdraw_from_applied_raises(self):
        from backend.applications.domain import ApplicationTransitionError
        app_repo, doc_repo = _mock_repos(
            existing_app={"id": 1, "job_id": 10, "status": "applied"}
        )
        svc = ApplicationService(app_repo, doc_repo)
        with pytest.raises(ApplicationTransitionError):
            svc.withdraw(application_id=1)
