"""API tests for Document handlers (AC-02, AC-05, AC-06, AC-10, AC-14).

AC-05: POST /api/applications/{id}/documents returns 422 when no Master CV exists.
AC-10: Response includes stale_warning=true when job is older than 7 days.
AC-14: POST /api/master-cv saves a new version and returns confirmation.
AC-02: Response includes fact_sources in the generated Tailored CV.
AC-06: Response includes unverified_facts in the generated Tailored CV.

Findings fixed in this pass:
  #5: Pass real job dict to generate().
  #6: stale_acknowledged query param; 409 when stale and not acknowledged.
  #7: Route path is now POST /api/applications/{id}/documents.
  #8: GET /api/master-cv and GET /api/master-cv/history are present.
  #9: GET .../tailored-cv and GET .../cover-letter are present.
"""
import datetime
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.documents.handlers import (
    get_doc_repo,
    get_generation_service,
    get_docs_app_repo,
    get_docs_job_repo,
)
from backend.documents.generation import MasterCVRequired

EPOCH = datetime.datetime(2026, 12, 16, 12, 0, 0, tzinfo=datetime.timezone.utc)
FRESH_DATE = datetime.datetime(2026, 12, 15, 12, 0, 0, tzinfo=datetime.timezone.utc)
STALE_DATE = datetime.datetime(2026, 12, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)

SAMPLE_MASTER_CV = {
    "id": 1,
    "content": "Ten years of Python experience.",
    "file_path": None,
    "format": "text",
    "file_name": "cv.txt",
    "version": 1,
    "created_at": EPOCH,
    "updated_at": EPOCH,
}

SAMPLE_APPLICATION = {
    "id": 1,
    "job_id": 42,
    "status": "draft",
    "notes": None,
    "stale_job_acknowledged": False,
    "submitted_at": None,
    "created_at": EPOCH,
    "updated_at": EPOCH,
}

SAMPLE_JOB = {
    "id": 42,
    "title": "Solution Architect",
    "company_name": "Test GmbH",
    "location": "Berlin",
    "description": "Build scalable services.",
    "url": "https://example.com/job/42",
    "language": "de",
    "salary_min": 90000.0,
    "salary_max": 120000.0,
    "salary_currency": "EUR",
    "experience_level": "lead",
    "content_hash": "hash42",
    "ai_score": 92.5,
    "ai_score_explanation": "Strong match.",
    "scoring_status": "scored",
    "last_updated_from_source": FRESH_DATE,
    "created_at": EPOCH,
    "updated_at": EPOCH,
}

STALE_JOB = {**SAMPLE_JOB, "last_updated_from_source": STALE_DATE}

SAMPLE_TAILORED_CV = {
    "id": 10,
    "application_id": 1,
    "master_cv_id": 1,
    "job_id": 42,
    "content": "Tailored CV for Solution Architect.",
    "file_path": None,
    "format": "markdown",
    "language": "de",
    "fact_sources": {"Python experience": "Master CV"},
    "unverified_facts": ["5 years at company X"],
    "created_at": EPOCH,
    "updated_at": EPOCH,
}

SAMPLE_COVER_LETTER = {
    "id": 5,
    "application_id": 1,
    "job_id": 42,
    "content": "Dear hiring manager...",
    "file_path": None,
    "format": "markdown",
    "language": "de",
    "created_at": EPOCH,
    "updated_at": EPOCH,
}


def _mock_doc_repo(**overrides) -> MagicMock:
    repo = MagicMock()
    repo.create_master_cv.return_value = {**SAMPLE_MASTER_CV, **overrides}
    repo.get_current_master_cv.return_value = SAMPLE_MASTER_CV
    repo.list_master_cvs.return_value = [SAMPLE_MASTER_CV]
    repo.create_tailored_cv.return_value = SAMPLE_TAILORED_CV
    repo.create_cover_letter.return_value = SAMPLE_COVER_LETTER
    repo.get_tailored_cv.return_value = SAMPLE_TAILORED_CV
    repo.get_cover_letter.return_value = SAMPLE_COVER_LETTER
    return repo


def _mock_app_repo(**overrides) -> MagicMock:
    repo = MagicMock()
    repo.get.return_value = {**SAMPLE_APPLICATION, **overrides}
    repo.update_status.return_value = {**SAMPLE_APPLICATION, "status": "documents_ready"}
    return repo


def _mock_job_repo(job: dict = SAMPLE_JOB) -> MagicMock:
    repo = MagicMock()
    repo.get.return_value = job
    return repo


def _mock_generation_service(
    tailored_content: str = "Tailored CV content.",
    cover_letter_content: str = "Cover letter content.",
) -> MagicMock:
    svc = MagicMock()
    # generate() returns the tailored CV content (as a string, consumed by handler)
    svc.generate.return_value = MagicMock(
        content=tailored_content,
        language="de",
        fact_sources={"Python experience": "Master CV"},
        unverified_facts=["5 years at company X"],
        stale_warning=False,
    )
    svc.generate_cover_letter.return_value = cover_letter_content
    return svc


@pytest.fixture
def client():
    """TestClient with all document handler dependencies overridden."""
    doc_mock = _mock_doc_repo()
    app_mock = _mock_app_repo()
    job_mock = _mock_job_repo()
    gen_mock = _mock_generation_service()
    app.dependency_overrides[get_doc_repo] = lambda: doc_mock
    app.dependency_overrides[get_docs_app_repo] = lambda: app_mock
    app.dependency_overrides[get_docs_job_repo] = lambda: job_mock
    app.dependency_overrides[get_generation_service] = lambda: gen_mock
    yield TestClient(app), doc_mock, app_mock, job_mock, gen_mock
    app.dependency_overrides.clear()


# ------------------------------------------------------------------
# Master CV upload (AC-14)
# ------------------------------------------------------------------


class TestUploadMasterCV:
    def test_upload_master_cv_returns_201(self, client):
        """AC-14: POST /api/master-cv saves a new version."""
        tc, doc_mock, *_ = client
        response = tc.post(
            "/api/master-cv",
            json={"content": "Ten years of Python.", "format": "text"},
        )
        assert response.status_code == 201

    def test_upload_master_cv_calls_repo_create(self, client):
        """AC-14: The handler calls create_master_cv on the repository."""
        tc, doc_mock, *_ = client
        tc.post("/api/master-cv", json={"content": "Ten years.", "format": "text"})
        doc_mock.create_master_cv.assert_called_once()

    def test_upload_master_cv_missing_content_returns_422(self, client):
        tc, *_ = client
        response = tc.post("/api/master-cv", json={"format": "text"})
        assert response.status_code == 422


# ------------------------------------------------------------------
# GET /api/master-cv (finding #8, AC-14)
# ------------------------------------------------------------------


class TestGetMasterCV:
    def test_get_current_master_cv_returns_200(self, client):
        """#8: GET /api/master-cv returns the current Master CV."""
        tc, doc_mock, *_ = client
        response = tc.get("/api/master-cv")
        assert response.status_code == 200
        assert response.json()["version"] == 1

    def test_get_master_cv_not_found_returns_404(self, client):
        """#8: GET /api/master-cv returns 404 when no Master CV exists."""
        from backend.documents.repository import MasterCVNotFoundError
        tc, doc_mock, *_ = client
        doc_mock.get_current_master_cv.side_effect = MasterCVNotFoundError()
        response = tc.get("/api/master-cv")
        assert response.status_code == 404
        body = response.json()
        assert body["code"] == "master_cv.not_found"
        assert "message" in body


class TestListMasterCVHistory:
    def test_get_master_cv_history_returns_200(self, client):
        """#8: GET /api/master-cv/history returns a paginated list."""
        tc, doc_mock, *_ = client
        response = tc.get("/api/master-cv/history")
        assert response.status_code == 200
        body = response.json()
        assert "items" in body
        assert isinstance(body["items"], list)
        assert "has_next" in body


# ------------------------------------------------------------------
# GET tailored-cv and cover-letter (finding #9, AC-02, AC-03)
# ------------------------------------------------------------------


class TestGetTailoredCV:
    def test_get_tailored_cv_returns_200(self, client):
        """#9: GET /api/applications/{id}/documents/tailored-cv returns the CV."""
        tc, doc_mock, *_ = client
        response = tc.get("/api/applications/1/documents/tailored-cv")
        assert response.status_code == 200
        body = response.json()
        assert "fact_sources" in body
        assert "unverified_facts" in body

    def test_get_tailored_cv_not_found_returns_404(self, client):
        """#9: Returns 404 when no Tailored CV exists for this application."""
        tc, doc_mock, *_ = client
        doc_mock.get_tailored_cv.return_value = None
        response = tc.get("/api/applications/1/documents/tailored-cv")
        assert response.status_code == 404


class TestGetCoverLetter:
    def test_get_cover_letter_returns_200(self, client):
        """#9: GET /api/applications/{id}/documents/cover-letter returns the letter."""
        tc, doc_mock, *_ = client
        response = tc.get("/api/applications/1/documents/cover-letter")
        assert response.status_code == 200
        assert response.json()["language"] == "de"

    def test_get_cover_letter_not_found_returns_404(self, client):
        """#9: Returns 404 when no Cover Letter exists for this application."""
        tc, doc_mock, *_ = client
        doc_mock.get_cover_letter.return_value = None
        response = tc.get("/api/applications/1/documents/cover-letter")
        assert response.status_code == 404


# ------------------------------------------------------------------
# Generate documents (findings #5, #6, #7, AC-02, AC-05, AC-06, AC-10)
# ------------------------------------------------------------------


class TestGenerateDocuments:
    def test_generate_uses_new_route(self, client):
        """#7: POST /api/applications/{id}/documents is the correct route."""
        tc, *_ = client
        response = tc.post("/api/applications/1/documents", params={"language": "de"})
        # New route must exist (not 404 or 405)
        assert response.status_code != 404
        assert response.status_code != 405

    def test_old_route_does_not_exist(self, client):
        """#7: Old route /generate-documents must be gone."""
        tc, *_ = client
        response = tc.post(
            "/api/applications/1/generate-documents",
            json={"language": "de"},
        )
        assert response.status_code == 404

    def test_generate_success_returns_200(self, client):
        """AC-02, AC-06: Response includes tailored_cv with fact_sources and unverified_facts."""
        tc, *_ = client
        response = tc.post("/api/applications/1/documents", params={"language": "de"})
        assert response.status_code == 200
        body = response.json()
        assert "tailored_cv" in body
        assert "cover_letter" in body
        assert "fact_sources" in body["tailored_cv"]
        assert "unverified_facts" in body["tailored_cv"]

    def test_generate_passes_real_job_to_service(self, client):
        """#5: The handler passes real job data (not empty dict) to generate()."""
        tc, _, _, job_mock, gen_mock = client
        tc.post("/api/applications/1/documents", params={"language": "de"})
        _, call_kwargs = gen_mock.generate.call_args
        # job dict passed to service must have "id" and "title"
        assert "job" in call_kwargs
        assert call_kwargs["job"].get("id") == 42

    def test_stale_job_without_acknowledgement_returns_409(self, client):
        """#6: Returns 409 with code job.stale_warning when job is stale."""
        tc, doc_mock, app_mock, job_mock, gen_mock = client
        # Replace job_mock with a stale job
        app.dependency_overrides[get_docs_job_repo] = lambda: _mock_job_repo(STALE_JOB)
        try:
            response = tc.post(
                "/api/applications/1/documents",
                params={"language": "de", "stale_acknowledged": "false"},
            )
            assert response.status_code == 409
            body = response.json()
            assert body["code"] == "job.stale_warning"
            assert "message" in body
        finally:
            app.dependency_overrides.clear()

    def test_stale_job_with_acknowledgement_returns_200(self, client):
        """#6: Returns 200 when stale_acknowledged=true."""
        tc, *_ = client
        app.dependency_overrides[get_docs_job_repo] = lambda: _mock_job_repo(STALE_JOB)
        try:
            response = tc.post(
                "/api/applications/1/documents",
                params={"language": "de", "stale_acknowledged": "true"},
            )
            assert response.status_code == 200
        finally:
            app.dependency_overrides.clear()

    def test_generate_no_master_cv_returns_422_with_error_code(self, client):
        """AC-05: Returns 422 with code master_cv.missing when no Master CV."""
        tc, _, _, _, _ = client
        no_cv_gen = MagicMock()
        no_cv_gen.generate.side_effect = MasterCVRequired("No Master CV uploaded.")
        app.dependency_overrides[get_generation_service] = lambda: no_cv_gen
        try:
            response = tc.post("/api/applications/1/documents", params={"language": "de"})
            assert response.status_code == 422
            body = response.json()
            assert body["code"] == "master_cv.missing"
        finally:
            app.dependency_overrides.clear()
