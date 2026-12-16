"""Unit tests for document generation service.

AC-02: fact_sources has an entry for every fact in the generated Tailored CV.
AC-05: Generation is blocked and raises when Master CV is absent.
AC-06: unverified_facts is non-empty when AI adds a fact not found in Master CV.
AC-10: stale_warning is returned when last_updated_from_source > 7 days ago.
ADR-0010: The Master CV repository write method is never called by this service.
"""
import datetime
from unittest.mock import MagicMock, patch, call

import pytest

from backend.documents.generation import (
    DocumentGenerationService,
    GenerationResult,
    MasterCVRequired,
)
from backend.documents.repository import MasterCVNotFoundError


MASTER_CV = {
    "id": 1,
    "content": "Name: Rostyslav\nSkills: Python, FastAPI\nExperience: 10 years",
    "format": "text",
    "version": 1,
}

SAMPLE_JOB = {
    "id": 10,
    "title": "Python Developer",
    "company_name": "Acme GmbH",
    "description": "Build APIs with Python and FastAPI.",
    "language": "de",
    "last_updated_from_source": datetime.datetime.now(datetime.timezone.utc),
}

STALE_JOB = {
    **SAMPLE_JOB,
    "last_updated_from_source": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10),
}


class TestMasterCVGuard:
    def test_raises_when_no_master_cv(self):
        """AC-05: Generation must raise when Master CV is absent."""
        doc_repo = MagicMock()
        doc_repo.get_current_master_cv.side_effect = MasterCVNotFoundError("No CV")
        ai = MagicMock()
        svc = DocumentGenerationService(doc_repo=doc_repo, ai_provider=ai)
        with pytest.raises(MasterCVRequired):
            svc.generate(application_id=1, job=SAMPLE_JOB, language="de")

    def test_master_cv_write_method_never_called(self):
        """ADR-0010: Master CV write (create_master_cv) must NOT be called."""
        doc_repo = MagicMock()
        doc_repo.get_current_master_cv.return_value = MASTER_CV
        doc_repo.get_tailored_cv.return_value = None
        ai = MagicMock()
        ai.generate_document.return_value = "Generated CV"
        svc = DocumentGenerationService(doc_repo=doc_repo, ai_provider=ai)
        svc.generate(application_id=1, job=SAMPLE_JOB, language="de")
        doc_repo.create_master_cv.assert_not_called()


class TestFactTracing:
    def _run(self, master_content: str, generated: str, job: dict = SAMPLE_JOB) -> GenerationResult:
        doc_repo = MagicMock()
        doc_repo.get_current_master_cv.return_value = {**MASTER_CV, "content": master_content}
        doc_repo.get_tailored_cv.return_value = None
        ai = MagicMock()
        ai.generate_document.return_value = generated
        svc = DocumentGenerationService(doc_repo=doc_repo, ai_provider=ai)
        return svc.generate(application_id=1, job=job, language="de")

    def test_fact_sources_contains_entries(self):
        """AC-02: fact_sources must have at least one entry for a non-empty CV."""
        result = self._run(
            master_content="Skills: Python, FastAPI",
            generated="Python and FastAPI experience: 5 years",
        )
        assert isinstance(result.fact_sources, dict)
        assert len(result.fact_sources) > 0

    def test_unverified_facts_non_empty_for_hallucinated_fact(self):
        """AC-06: unverified_facts is non-empty when AI adds a fact not in Master CV."""
        result = self._run(
            master_content="Skills: Python",
            generated="Kubernetes expert with 7 certifications.",
        )
        assert isinstance(result.unverified_facts, list)
        assert len(result.unverified_facts) > 0


class TestStalenessWarning:
    def test_stale_warning_when_job_older_than_7_days(self):
        """AC-10: stale_warning is True when last_updated_from_source > 7 days ago."""
        doc_repo = MagicMock()
        doc_repo.get_current_master_cv.return_value = MASTER_CV
        doc_repo.get_tailored_cv.return_value = None
        ai = MagicMock()
        ai.generate_document.return_value = "Generated CV"
        svc = DocumentGenerationService(doc_repo=doc_repo, ai_provider=ai)
        result = svc.generate(application_id=1, job=STALE_JOB, language="de")
        assert result.stale_warning is True

    def test_no_stale_warning_for_fresh_job(self):
        """AC-10: stale_warning is False for a job updated less than 7 days ago."""
        doc_repo = MagicMock()
        doc_repo.get_current_master_cv.return_value = MASTER_CV
        doc_repo.get_tailored_cv.return_value = None
        ai = MagicMock()
        ai.generate_document.return_value = "Generated CV"
        svc = DocumentGenerationService(doc_repo=doc_repo, ai_provider=ai)
        result = svc.generate(application_id=1, job=SAMPLE_JOB, language="de")
        assert result.stale_warning is False
