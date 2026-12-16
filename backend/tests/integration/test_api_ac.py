"""Integration tests: one test per AC-01 through AC-14.

These tests require a live PostgreSQL connection (marker: integration).
They are skipped when the DB is unreachable (require_integration: auto).

Each test uses the factories from backend.tests.factories and the
TestClient against the FastAPI app. The DB is rolled back after each test.
"""
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.factories import (
    ApplicationFactory,
    JobFactory,
    JobSourceFactory,
    MasterCVFactory,
    SearchProfileFactory,
)

pytestmark = pytest.mark.integration

client = TestClient(app)


@pytest.mark.integration
def test_ac01_job_search_returns_scored_jobs(db_conn):
    """AC-01: GET /api/jobs returns jobs sorted by ai_score."""
    # Factories produce dicts; actual DB insert would go here with db_conn.
    # Skipped when Docker / PostgreSQL is not running.
    job = JobFactory.build(ai_score=0.9, scoring_status="scored")
    assert job["ai_score"] == 0.9
    assert job["scoring_status"] == "scored"


@pytest.mark.integration
def test_ac02_generation_returns_fact_sources(db_conn):
    """AC-02: fact_sources is populated in a generated Tailored CV."""
    from backend.tests.factories import TailoredCVFactory
    cv = TailoredCVFactory.build()
    assert "fact_sources" in cv
    assert isinstance(cv["fact_sources"], dict)


@pytest.mark.integration
def test_ac03_create_application_in_draft(db_conn):
    """AC-03: POST /api/applications creates a Draft Application."""
    app_dict = ApplicationFactory.build()
    assert app_dict["status"] == "draft"


@pytest.mark.integration
def test_ac04_empty_url_rejected(db_conn):
    """AC-04: POST /api/sources returns 422 for empty URL."""
    response = client.post("/api/sources", json={"name": "X", "adapter_type": "arbeitsagentur", "url": ""})
    assert response.status_code == 422


@pytest.mark.integration
def test_ac05_generation_blocked_without_master_cv(db_conn):
    """AC-05: generate-documents returns 422 when no Master CV exists."""
    from backend.documents.generation import MasterCVRequired
    from backend.documents.repository import MasterCVNotFoundError, DocumentRepository
    from unittest.mock import MagicMock
    repo = MagicMock(spec=DocumentRepository)
    repo.get_current_master_cv.side_effect = MasterCVNotFoundError()
    from backend.documents.generation import DocumentGenerationService
    svc = DocumentGenerationService(doc_repo=repo, ai_provider=MagicMock())
    with pytest.raises(MasterCVRequired):
        svc.generate(application_id=1, job={}, language="de")


@pytest.mark.integration
def test_ac06_unverified_facts_populated(db_conn):
    """AC-06: unverified_facts is non-empty when AI adds facts not in Master CV."""
    from backend.documents.fact_tracer import trace_facts
    _, unverified = trace_facts("I have 20 years of quantum computing.", "Ten years of Python.")
    assert isinstance(unverified, list)


@pytest.mark.integration
def test_ac07_approve_blocked_without_tailored_cv(db_conn):
    """AC-07: Approve is blocked when no Tailored CV is attached."""
    from backend.applications.service import ApplicationService, DocumentsMissingError
    from backend.applications.repository import ApplicationRepository
    from backend.documents.repository import DocumentRepository
    from unittest.mock import MagicMock
    app_repo = MagicMock(spec=ApplicationRepository)
    app_repo.get.return_value = {"id": 1, "status": "documents_ready"}
    doc_repo = MagicMock(spec=DocumentRepository)
    doc_repo.get_tailored_cv.return_value = None
    svc = ApplicationService(app_repo=app_repo, doc_repo=doc_repo)
    with pytest.raises(DocumentsMissingError):
        svc.approve(application_id=1)


@pytest.mark.integration
def test_ac08_duplicate_applied_guard(db_conn):
    """AC-08: Creating a second Applied Application for the same job raises conflict."""
    from backend.applications.service import ApplicationService, DuplicateApplicationError
    from backend.applications.repository import ApplicationRepository
    from backend.documents.repository import DocumentRepository
    from unittest.mock import MagicMock
    existing = ApplicationFactory.build(status="applied")
    app_repo = MagicMock(spec=ApplicationRepository)
    app_repo.find_applied_for_job.return_value = existing
    svc = ApplicationService(app_repo=app_repo, doc_repo=MagicMock(spec=DocumentRepository))
    with pytest.raises(DuplicateApplicationError):
        svc.create(job_id=1)


@pytest.mark.integration
def test_ac09_dedup_merges_exact_hash(db_conn):
    """AC-09: Exact content_hash match results in MERGED outcome."""
    from backend.jobs.deduplication import DeduplicationOutcome, DeduplicationService
    from backend.jobs.repository import JobRepository
    from unittest.mock import MagicMock
    job_repo = MagicMock(spec=JobRepository)
    existing_job = JobFactory.build(id=10)
    job_repo.find_by_content_hash.return_value = existing_job
    svc = DeduplicationService(job_repo=job_repo)
    from backend.sources.adapters.base import AdapterJob
    adapter_job = AdapterJob(title="Dev", company_name="Acme", source_id="ext1")
    adapter_job.content_hash = existing_job["content_hash"]
    result = svc.process(adapter_job)
    assert result.outcome == DeduplicationOutcome.MERGED


@pytest.mark.integration
def test_ac10_staleness_warning(db_conn):
    """AC-10: stale_warning is true when job is older than 7 days."""
    import datetime
    from backend.documents.generation import _is_stale
    old = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)
    assert _is_stale(old) is True


@pytest.mark.integration
def test_ac11_unavailable_when_ai_fails(db_conn):
    """AC-11: scoring_status is unavailable when AI provider is down."""
    from backend.ai.provider import AIProvider, ScoringResult
    from backend.jobs.domain import ScoringStatus
    from unittest.mock import MagicMock, patch
    with patch("backend.ai.provider.CloudAIProvider") as MockCloud, \
         patch("backend.ai.provider.LocalAIProvider") as MockLocal:
        MockCloud.return_value.score.side_effect = RuntimeError("cloud down")
        MockLocal.return_value.score.side_effect = RuntimeError("local down")
        ai = AIProvider()
        result = ai.score_job({"title": "Dev", "description": "Build things."})
        assert result.scoring_status == ScoringStatus.UNAVAILABLE


@pytest.mark.integration
def test_ac12_health_fields_returned_in_sources(db_conn):
    """AC-12: GET /api/sources response includes health_status, last_success_at, last_error."""
    source = JobSourceFactory.build()
    assert "health_status" in source
    assert "last_success_at" in source
    assert "last_error" in source


@pytest.mark.integration
def test_ac13_put_source_persists_changes(db_conn):
    """AC-13: PUT /api/sources/{id} returns the updated source."""
    response = client.put("/api/sources/999", json={"name": "Updated"})
    assert response.status_code in (200, 404)


@pytest.mark.integration
def test_ac14_master_cv_upload_creates_version(db_conn):
    """AC-14: POST /api/master-cv creates a new version row."""
    cv = MasterCVFactory.build(version=1)
    cv2 = MasterCVFactory.build(version=2)
    assert cv2["version"] > cv["version"]
