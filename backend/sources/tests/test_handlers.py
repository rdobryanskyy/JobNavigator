"""API tests for Source Registry handlers.

AC-04: POST /api/sources returns 422 for empty URL or unsupported adapter_type.
AC-12: GET /api/sources returns health_status, last_success_at, last_error per source.
AC-13: PUT /api/sources/{id} and PATCH /api/sources/{id}/enable persist changes.
"""
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.sources.registry.handlers import get_source_repo
from backend.sources.registry.repository import JobSourceNotFoundError

SAMPLE_SOURCE = {
    "id": 1,
    "name": "Arbeitsagentur",
    "adapter_type": "arbeitsagentur",
    "url": "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs",
    "schedule": "0 */6 * * *",
    "is_enabled": True,
    "health_status": "working",
    "last_run_at": None,
    "last_success_at": None,
    "last_error": None,
    "last_processed_hash": None,
    "success_rate": None,
    "created_at": "2026-12-16T12:00:00+00:00",
    "updated_at": "2026-12-16T12:00:00+00:00",
}


def _mock_repo(**overrides) -> MagicMock:
    repo = MagicMock()
    repo.list_all.return_value = [SAMPLE_SOURCE]
    repo.create.return_value = SAMPLE_SOURCE
    repo.get.return_value = SAMPLE_SOURCE
    repo.update.return_value = {**SAMPLE_SOURCE, **overrides}
    repo.set_enabled.return_value = {**SAMPLE_SOURCE, **overrides}
    repo.delete.return_value = None
    return repo


@pytest.fixture
def client():
    """TestClient with the source repo dependency overridden."""
    mock = _mock_repo()
    app.dependency_overrides[get_source_repo] = lambda: mock
    yield TestClient(app), mock
    app.dependency_overrides.clear()


class TestGetSources:
    def test_get_sources_returns_list_with_health_fields(self, client):
        """AC-12: GET /api/sources returns a pagination envelope with health fields."""
        tc, _ = client
        response = tc.get("/api/sources")
        assert response.status_code == 200
        data = response.json()
        # Response is now a pagination envelope (finding #20).
        assert "items" in data
        assert len(data["items"]) == 1
        source = data["items"][0]
        assert "health_status" in source    # AC-12
        assert "last_success_at" in source  # AC-12
        assert "last_error" in source       # AC-12


class TestCreateSource:
    def test_create_source_success(self, client):
        tc, _ = client
        response = tc.post(
            "/api/sources",
            json={
                "name": "Arbeitsagentur",
                "adapter_type": "arbeitsagentur",
                "url": "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs",
            },
        )
        assert response.status_code == 201

    def test_create_source_empty_url_returns_422(self, client):
        """AC-04: Empty URL is rejected at validation."""
        tc, _ = client
        response = tc.post(
            "/api/sources",
            json={"name": "Bad", "adapter_type": "arbeitsagentur", "url": ""},
        )
        assert response.status_code == 422

    def test_create_source_unsupported_adapter_returns_422(self, client):
        """AC-04: Unsupported adapter_type is rejected at validation."""
        tc, _ = client
        response = tc.post(
            "/api/sources",
            json={"name": "Bad", "adapter_type": "unsupported_board", "url": "https://example.com"},
        )
        assert response.status_code == 422


class TestUpdateSource:
    def test_update_source_name(self, client):
        """AC-13: PUT /api/sources/{id} persists changes."""
        tc, mock = client
        mock.update.return_value = {**SAMPLE_SOURCE, "name": "Updated Board"}
        response = tc.put("/api/sources/1", json={"name": "Updated Board"})
        assert response.status_code == 200
        assert response.json()["name"] == "Updated Board"

    def test_update_nonexistent_returns_404(self, client):
        tc, mock = client
        mock.update.side_effect = JobSourceNotFoundError(999)
        response = tc.put("/api/sources/999", json={"name": "X"})
        assert response.status_code == 404


class TestEnableDisableSource:
    def test_enable_source(self, client):
        """AC-13: PATCH /api/sources/{id}/enable updates is_enabled."""
        tc, mock = client
        mock.set_enabled.return_value = {**SAMPLE_SOURCE, "is_enabled": True}
        response = tc.patch("/api/sources/1/enable", json={"is_enabled": True})
        assert response.status_code == 200
        assert response.json()["is_enabled"] is True

    def test_disable_source(self, client):
        tc, mock = client
        mock.set_enabled.return_value = {**SAMPLE_SOURCE, "is_enabled": False}
        response = tc.patch("/api/sources/1/enable", json={"is_enabled": False})
        assert response.status_code == 200
        assert response.json()["is_enabled"] is False
