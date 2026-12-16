"""API tests for Document handlers (AC-02, AC-05, AC-06, AC-10, AC-14).

AC-05: POST /api/applications/{id}/generate-documents returns 422 when no Master CV exists.
AC-10: Response includes stale_warning=true when job is older than 7 days.
AC-14: POST /api/master-cv saves a new version and returns confirmation.
AC-02: Response includes fact_sources in the generated Tailored CV.
AC-06: Response includes unverified_facts in the generated Tailored CV.
"""
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.documents.handlers import get_doc_repo, get_generation_service
from backend.documents.generation import GenerationResult, MasterCVRequired

SAMPLE_MASTER_CV = {
    "id": 1,
    "content": "Ten years of Python experience.",
    "file_path": None,
    "format": "text",
    "file_name": "cv.txt",
    "version": 1,
    "created_at": "2026-12-16T12:00:00+00:00",
    "updated_at": "2026-12-16T12:00:00+00:00",
}

SAMPLE_GENERATION_RESULT = GenerationResult(
    content="Tailored CV for Solution Architect role.",
    language="de",
    fact_sources={"Python experience": "Master CV line 1"},
    unverified_facts=["5 years at company X"],
    stale_warning=False,
)

STALE_GENERATION_RESULT = GenerationResult(
    content="Tailored CV content.",
    language="de",
    fact_sources={},
    unverified_facts=[],
    stale_warning=True,
)


def _mock_doc_repo(**overrides) -> MagicMock:
    repo = MagicMock()
    repo.create_master_cv.return_value = {**SAMPLE_MASTER_CV, **overrides}
    repo.get_current_master_cv.return_value = SAMPLE_MASTER_CV
    return repo


def _mock_generation_service(result: GenerationResult = SAMPLE_GENERATION_RESULT) -> MagicMock:
    svc = MagicMock()
    svc.generate.return_value = result
    return svc


@pytest.fixture
def client():
    """TestClient with doc repo and generation service dependencies overridden."""
    doc_mock = _mock_doc_repo()
    gen_mock = _mock_generation_service()
    app.dependency_overrides[get_doc_repo] = lambda: doc_mock
    app.dependency_overrides[get_generation_service] = lambda: gen_mock
    yield TestClient(app), doc_mock, gen_mock
    app.dependency_overrides.clear()


class TestUploadMasterCV:
    def test_upload_master_cv_returns_201(self, client):
        """AC-14: POST /api/master-cv saves a new version."""
        tc, doc_mock, _ = client
        response = tc.post(
            "/api/master-cv",
            json={"content": "Ten years of Python.", "format": "text"},
        )
        assert response.status_code == 201

    def test_upload_master_cv_calls_repo_create(self, client):
        """AC-14: The handler calls create_master_cv on the repository."""
        tc, doc_mock, _ = client
        tc.post("/api/master-cv", json={"content": "Ten years.", "format": "text"})
        doc_mock.create_master_cv.assert_called_once()

    def test_upload_master_cv_missing_content_returns_422(self, client):
        tc, _, _ = client
        response = tc.post("/api/master-cv", json={"format": "text"})
        assert response.status_code == 422


class TestGenerateDocuments:
    def test_generate_documents_success_returns_200(self, client):
        """AC-02, AC-06: Response includes fact_sources and unverified_facts."""
        tc, _, _ = client
        response = tc.post(
            "/api/applications/1/generate-documents",
            json={"language": "de"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "fact_sources" in data   # AC-02
        assert "unverified_facts" in data  # AC-06

    def test_generate_documents_stale_warning(self, client):
        """AC-10: stale_warning is true when job is older than 7 days."""
        tc, doc_mock, _ = client
        stale_gen = _mock_generation_service(STALE_GENERATION_RESULT)
        app.dependency_overrides[get_generation_service] = lambda: stale_gen
        response = tc.post(
            "/api/applications/1/generate-documents",
            json={"language": "de"},
        )
        assert response.status_code == 200
        assert response.json()["stale_warning"] is True  # AC-10

    def test_generate_documents_no_master_cv_returns_422(self, client):
        """AC-05: Returns 422 when no Master CV has been uploaded."""
        tc, _, _ = client
        no_cv_gen = MagicMock()
        no_cv_gen.generate.side_effect = MasterCVRequired("No Master CV uploaded.")
        app.dependency_overrides[get_generation_service] = lambda: no_cv_gen
        response = tc.post(
            "/api/applications/1/generate-documents",
            json={"language": "de"},
        )
        assert response.status_code == 422  # AC-05
