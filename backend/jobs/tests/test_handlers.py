"""API tests for Job and Search Profile handlers.

AC-01: GET /api/jobs returns sorted jobs with ai_score and ai_score_explanation.
AC-11: GET /api/jobs response includes ai_scoring_unavailable=true when any job has scoring_status=unavailable.
"""
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.jobs.handlers import get_job_repo
from backend.search.handlers import get_search_profile_repo

SAMPLE_JOB = {
    "id": 1,
    "title": "Solution Architect",
    "normalized_title": "solution architect",
    "company_name": "Acme GmbH",
    "normalized_company_name": "acme",
    "location": "Berlin",
    "description": "Build distributed systems.",
    "url": "https://example.com/job/1",
    "language": "de",
    "salary_min": 90000.0,
    "salary_max": 130000.0,
    "salary_currency": "EUR",
    "experience_level": "senior",
    "ai_score": 0.92,
    "ai_score_explanation": "Strong match for distributed systems.",
    "scoring_status": "scored",
    "content_hash": "abc123",
    "last_updated_from_source": "2026-12-16T12:00:00+00:00",
    "created_at": "2026-12-16T12:00:00+00:00",
    "updated_at": "2026-12-16T12:00:00+00:00",
}

SAMPLE_PROFILE = {
    "id": 1,
    "name": "Solution Architect DE",
    "job_titles": ["Solution Architect", "Technical Lead"],
    "skills": ["Python", "FastAPI"],
    "locations": ["Berlin"],
    "salary_min": 90000.0,
    "salary_max": 130000.0,
    "languages": ["de"],
    "experience_levels": ["senior"],
    "is_active": True,
    "created_at": "2026-12-16T12:00:00+00:00",
    "updated_at": "2026-12-16T12:00:00+00:00",
}


def _mock_job_repo(jobs=None) -> MagicMock:
    repo = MagicMock()
    repo.search.return_value = jobs if jobs is not None else [SAMPLE_JOB]
    return repo


def _mock_profile_repo(profiles=None) -> MagicMock:
    repo = MagicMock()
    repo.list_all.return_value = profiles if profiles is not None else [SAMPLE_PROFILE]
    repo.create.return_value = SAMPLE_PROFILE
    return repo


@pytest.fixture
def client():
    """TestClient with job and search-profile repo dependencies overridden."""
    job_mock = _mock_job_repo()
    profile_mock = _mock_profile_repo()
    app.dependency_overrides[get_job_repo] = lambda: job_mock
    app.dependency_overrides[get_search_profile_repo] = lambda: profile_mock
    yield TestClient(app), job_mock, profile_mock
    app.dependency_overrides.clear()


class TestGetJobs:
    def test_get_jobs_returns_list_with_ai_score(self, client):
        """AC-01: GET /api/jobs returns jobs with ai_score and ai_score_explanation."""
        tc, _, _ = client
        response = tc.get("/api/jobs")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert len(data["items"]) == 1
        job = data["items"][0]
        assert "ai_score" in job           # AC-01
        assert "ai_score_explanation" in job  # AC-01

    def test_get_jobs_no_unavailable_flag_when_all_scored(self, client):
        """AC-11: ai_scoring_unavailable is false when all jobs are scored."""
        tc, _, _ = client
        response = tc.get("/api/jobs")
        assert response.status_code == 200
        assert response.json()["ai_scoring_unavailable"] is False

    def test_get_jobs_unavailable_flag_when_any_job_unavailable(self, client):
        """AC-11: ai_scoring_unavailable is true when any job has scoring_status=unavailable."""
        tc, job_mock, profile_mock = client
        unavailable_job = {**SAMPLE_JOB, "ai_score": None, "scoring_status": "unavailable"}
        app.dependency_overrides[get_job_repo] = lambda: _mock_job_repo([unavailable_job])
        response = tc.get("/api/jobs")
        assert response.status_code == 200
        assert response.json()["ai_scoring_unavailable"] is True

    def test_get_jobs_passes_title_filter_to_repo(self, client):
        """AC-01: Title query param is forwarded to the repository search."""
        tc, job_mock, _ = client
        tc.get("/api/jobs?title=architect")
        job_mock.search.assert_called_once()
        call_filters = job_mock.search.call_args[0][0]
        assert "architect" in call_filters.get("job_titles", [])

    def test_get_jobs_passes_location_filter_to_repo(self, client):
        """AC-01: Location query param is forwarded to the repository search."""
        tc, job_mock, _ = client
        tc.get("/api/jobs?locations=Berlin")
        job_mock.search.assert_called_once()
        call_filters = job_mock.search.call_args[0][0]
        assert "Berlin" in call_filters.get("locations", [])


class TestGetSearchProfiles:
    def test_get_search_profiles_returns_list(self, client):
        tc, _, _ = client
        response = tc.get("/api/search-profiles")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "Solution Architect DE"

    def test_get_search_profiles_has_expected_fields(self, client):
        tc, _, _ = client
        response = tc.get("/api/search-profiles")
        profile = response.json()[0]
        assert "job_titles" in profile
        assert "skills" in profile
        assert "locations" in profile
        assert "is_active" in profile


class TestCreateSearchProfile:
    def test_create_search_profile_success(self, client):
        tc, _, _ = client
        response = tc.post(
            "/api/search-profiles",
            json={
                "name": "Solution Architect DE",
                "job_titles": ["Solution Architect"],
                "skills": ["Python"],
                "locations": ["Berlin"],
                "languages": ["de"],
                "experience_levels": ["senior"],
            },
        )
        assert response.status_code == 201

    def test_create_search_profile_missing_name_returns_422(self, client):
        tc, _, _ = client
        response = tc.post(
            "/api/search-profiles",
            json={"job_titles": ["Developer"]},
        )
        assert response.status_code == 422
