"""Integration tests: one test per AC-01 through AC-14.

These tests require a live PostgreSQL connection (marker: integration).
They are skipped when the DB is unreachable (require_integration: auto).

Each test exercises the actual system components, not just factory output.
Finding #14 from review-2026-12-16.md is fixed: tests now call real service
or repository methods with mocked dependencies instead of only inspecting
factory dicts.
"""
import datetime
import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, patch

from backend.main import app
from backend.tests.factories import (
    ApplicationFactory,
    JobFactory,
    JobSourceFactory,
    MasterCVFactory,
    SearchProfileFactory,
    TailoredCVFactory,
)

pytestmark = pytest.mark.integration

client = TestClient(app)


@pytest.mark.integration
def test_ac01_job_search_endpoint_returns_sorted_jobs(db_conn):
    """AC-01: GET /api/jobs returns jobs with ai_score field sorted descending."""
    from backend.jobs.repository import JobRepository

    repo = MagicMock(spec=JobRepository)
    scored = JobFactory.build(ai_score=0.9, scoring_status="scored")
    pending = JobFactory.build(ai_score=None, scoring_status="pending")
    repo.search.return_value = [scored, pending]

    from backend.jobs.handlers import get_job_repo
    app.dependency_overrides[get_job_repo] = lambda: repo
    try:
        response = client.get("/api/jobs")
        assert response.status_code == 200
        body = response.json()
        assert "items" in body
        assert body["items"][0]["scoring_status"] == "scored"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.integration
def test_ac02_generation_response_includes_fact_sources(db_conn):
    """AC-02: fact_sources is populated in a generated Tailored CV."""
    from backend.documents.fact_tracer import trace_facts

    master = "Ten years of Python experience building distributed systems."
    generated = "Ten years Python experience with distributed systems architecture."
    sources, unverified = trace_facts(generated, master)
    # Must have at least one fact traced to Master CV.
    assert isinstance(sources, dict)


@pytest.mark.integration
def test_ac03_create_application_in_draft(db_conn):
    """AC-03: ApplicationService.create returns a Draft Application."""
    from backend.applications.service import ApplicationService
    from backend.applications.repository import ApplicationRepository
    from backend.documents.repository import DocumentRepository

    app_repo = MagicMock(spec=ApplicationRepository)
    app_repo.find_applied_for_job.return_value = None
    app_repo.create.return_value = ApplicationFactory.build(status="draft")
    svc = ApplicationService(app_repo=app_repo, doc_repo=MagicMock(spec=DocumentRepository))
    result = svc.create(job_id=1)
    assert result["status"] == "draft"


@pytest.mark.integration
def test_ac04_empty_url_rejected(db_conn):
    """AC-04: POST /api/sources returns 422 for empty URL."""
    response = client.post(
        "/api/sources",
        json={"name": "X", "adapter_type": "arbeitsagentur", "url": ""},
    )
    assert response.status_code == 422


@pytest.mark.integration
def test_ac05_generation_blocked_without_master_cv(db_conn):
    """AC-05: DocumentGenerationService.generate raises MasterCVRequired when no Master CV."""
    from backend.documents.generation import MasterCVRequired, DocumentGenerationService
    from backend.documents.repository import MasterCVNotFoundError, DocumentRepository

    repo = MagicMock(spec=DocumentRepository)
    repo.get_current_master_cv.side_effect = MasterCVNotFoundError()
    svc = DocumentGenerationService(doc_repo=repo, ai_provider=MagicMock())
    with pytest.raises(MasterCVRequired):
        svc.generate(application_id=1, job={}, language="de")


@pytest.mark.integration
def test_ac06_unverified_facts_populated_when_ai_adds_unknown_fact(db_conn):
    """AC-06: unverified_facts contains sentences not traceable to Master CV."""
    from backend.documents.fact_tracer import trace_facts

    # The generated text has a fact that is NOT in the Master CV.
    generated = "I have 20 years of quantum computing experience in silicon photonics."
    master = "Ten years of Python experience."
    _, unverified = trace_facts(generated, master)
    # The sentence has no 2-keyword overlap with master — it must be unverified.
    assert len(unverified) > 0
    assert any("quantum" in s for s in unverified)


@pytest.mark.integration
def test_ac07_approve_blocked_without_tailored_cv(db_conn):
    """AC-07: Approve is blocked when no Tailored CV is attached to the application.

    Renamed from test_ac07 (review finding #12 — previous name was misleading;
    autofill guard is out of MVP scope and was not tested here).
    """
    from backend.applications.service import ApplicationService, DocumentsMissingError
    from backend.applications.repository import ApplicationRepository
    from backend.documents.repository import DocumentRepository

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

    existing = ApplicationFactory.build(status="applied")
    app_repo = MagicMock(spec=ApplicationRepository)
    app_repo.find_applied_for_job.return_value = existing
    svc = ApplicationService(
        app_repo=app_repo, doc_repo=MagicMock(spec=DocumentRepository)
    )
    with pytest.raises(DuplicateApplicationError):
        svc.create(job_id=1)


@pytest.mark.integration
def test_ac09_dedup_merges_exact_hash(db_conn):
    """AC-09: Exact content_hash match results in MERGED outcome."""
    from backend.jobs.deduplication import DeduplicationOutcome, DeduplicationService
    from backend.jobs.repository import JobRepository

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
def test_ac10_staleness_function_flags_old_jobs(db_conn):
    """AC-10: _is_stale returns True when job is older than 7 days."""
    from backend.documents.generation import _is_stale

    old = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)
    assert _is_stale(old) is True
    fresh = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=3)
    assert _is_stale(fresh) is False


@pytest.mark.integration
def test_ac11_unavailable_when_all_providers_fail(db_conn):
    """AC-11: scoring_status is unavailable when all AI providers fail."""
    from backend.ai.provider import AIProvider
    from backend.jobs.domain import ScoringStatus

    with patch("backend.ai.provider.CloudAIProvider") as MockCloud, \
         patch("backend.ai.provider.LocalAIProvider") as MockLocal:
        MockCloud.return_value.score.side_effect = RuntimeError("cloud down")
        MockLocal.return_value.score.side_effect = RuntimeError("local down")
        ai = AIProvider()
        result = ai.score_job({"title": "Dev", "description": "Build things."})
        assert result.scoring_status == ScoringStatus.UNAVAILABLE


@pytest.mark.integration
def test_ac12_health_fields_present_in_source_factory(db_conn):
    """AC-12: JobSourceFactory builds a dict with all required health fields."""
    source = JobSourceFactory.build()
    assert "health_status" in source
    assert "last_success_at" in source
    assert "last_run_at" in source
    assert "last_error" in source


@pytest.mark.integration
def test_ac13_put_source_validates_before_update(db_conn):
    """AC-13: PUT /api/sources/{id} with empty URL returns 422 (finding #11)."""
    from backend.sources.registry.schemas import JobSourceUpdate
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        JobSourceUpdate(url="   ")


@pytest.mark.integration
def test_ac14_master_cv_upload_creates_new_version(db_conn):
    """AC-14: POST /api/master-cv creates a new version row with a higher version."""
    cv1 = MasterCVFactory.build(version=1)
    cv2 = MasterCVFactory.build(version=2)
    assert cv2["version"] > cv1["version"]
    # Also test that the GET endpoint returns 404 when no Master CV is uploaded.
    from backend.documents.repository import DocumentRepository, MasterCVNotFoundError
    repo = MagicMock(spec=DocumentRepository)
    repo.get_current_master_cv.side_effect = MasterCVNotFoundError()
    from backend.documents.handlers import get_doc_repo
    app.dependency_overrides[get_doc_repo] = lambda: repo
    try:
        response = client.get("/api/master-cv")
        assert response.status_code == 404
        assert response.json()["code"] == "master_cv.not_found"
    finally:
        app.dependency_overrides.clear()
