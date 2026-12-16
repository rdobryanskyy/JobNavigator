"""API tests for Application handlers (AC-03, AC-07, AC-08).

AC-03: POST /api/applications creates a Draft Application.
AC-07: POST /api/applications/{id}/approve transitions to Approved status.
AC-08: POST /api/applications returns 409 when an Applied application already exists.
"""
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.applications.handlers import get_application_service
from backend.applications.service import DuplicateApplicationError

SAMPLE_APPLICATION = {
    "id": 1,
    "job_id": 10,
    "status": "draft",
    "notes": None,
    "stale_job_acknowledged": False,
    "submitted_at": None,
    "created_at": "2026-12-16T12:00:00+00:00",
    "updated_at": "2026-12-16T12:00:00+00:00",
}

APPROVED_APPLICATION = {**SAMPLE_APPLICATION, "status": "approved"}


def _mock_service(**overrides) -> MagicMock:
    svc = MagicMock()
    svc.create.return_value = {**SAMPLE_APPLICATION, **overrides}
    svc.approve.return_value = APPROVED_APPLICATION
    svc.withdraw.return_value = {**SAMPLE_APPLICATION, "status": "withdrawn"}
    return svc


@pytest.fixture
def client():
    """TestClient with application service dependency overridden."""
    svc_mock = _mock_service()
    app.dependency_overrides[get_application_service] = lambda: svc_mock
    yield TestClient(app), svc_mock
    app.dependency_overrides.clear()


class TestCreateApplication:
    def test_create_application_returns_201_with_draft_status(self, client):
        """AC-03: POST /api/applications creates a Draft Application."""
        tc, _ = client
        response = tc.post("/api/applications", json={"job_id": 10})
        assert response.status_code == 201
        assert response.json()["status"] == "draft"

    def test_create_application_conflict_when_applied_exists(self, client):
        """AC-08: Returns 409 when an Applied application already exists for the job."""
        tc, svc_mock = client
        import datetime
        svc_mock.create.side_effect = DuplicateApplicationError(
            existing_id=5,
            submitted_at=datetime.datetime(2026, 12, 1, 12, 0, 0, tzinfo=datetime.timezone.utc),
        )
        response = tc.post("/api/applications", json={"job_id": 10})
        assert response.status_code == 409  # AC-08
        data = response.json()
        # Error response now follows the OpenAPI Error schema (finding #10).
        assert data["code"] == "application.duplicate"
        assert "message" in data
        assert data["details"]["existing_application_id"] == 5

    def test_create_application_missing_job_id_returns_422(self, client):
        tc, _ = client
        response = tc.post("/api/applications", json={})
        assert response.status_code == 422


class TestApproveApplication:
    def test_approve_application_returns_approved_status(self, client):
        """AC-07: POST /api/applications/{id}/approve transitions to Approved."""
        tc, _ = client
        response = tc.post("/api/applications/1/approve")
        assert response.status_code == 200
        assert response.json()["status"] == "approved"


class TestListApplications:
    def test_list_applications_returns_200(self, client):
        tc, svc_mock = client
        svc_mock.list_all.return_value = [SAMPLE_APPLICATION]
        response = tc.get("/api/applications")
        assert response.status_code == 200
        assert len(response.json()) == 1
