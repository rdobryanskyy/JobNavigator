"""Unit tests for AI Provider abstraction.

AC-11:
- Cloud provider scores a job and returns ai_score with explanation.
- Local provider generates a document.
- When cloud provider is unavailable, service sets scoring_status=unavailable without raising.
- Local provider is used as scoring fallback when cloud is down.
"""
from unittest.mock import MagicMock, patch

import pytest

from backend.ai.provider import AIProvider, ScoringResult
from backend.jobs.domain import ScoringStatus


SAMPLE_JOB = {
    "id": 1,
    "title": "Python Developer",
    "company_name": "Acme GmbH",
    "description": "Build great APIs with Python and FastAPI.",
    "location": "Berlin",
}

SAMPLE_PROFILE = {
    "job_titles": ["Python Developer"],
    "skills": ["python", "fastapi"],
    "locations": ["Berlin"],
}


class TestCloudScoring:
    def test_cloud_provider_returns_score_and_explanation(self):
        """Cloud provider returns ai_score and ai_score_explanation (AC-11)."""
        mock_cloud = MagicMock()
        mock_cloud.score.return_value = ScoringResult(
            ai_score=0.87,
            explanation="Strong Python skills match.",
            scoring_status=ScoringStatus.SCORED,
        )
        svc = AIProvider(cloud_provider=mock_cloud, local_provider=None)
        result = svc.score_job(SAMPLE_JOB, SAMPLE_PROFILE)
        assert result.ai_score == pytest.approx(0.87)
        assert "Python" in result.explanation
        assert result.scoring_status == ScoringStatus.SCORED

    def test_cloud_provider_unavailable_sets_unavailable_status(self):
        """When cloud fails, scoring_status is set to unavailable without raising (AC-11)."""
        mock_cloud = MagicMock()
        mock_cloud.score.side_effect = Exception("API timeout")
        svc = AIProvider(cloud_provider=mock_cloud, local_provider=None)
        result = svc.score_job(SAMPLE_JOB, SAMPLE_PROFILE)
        assert result.scoring_status == ScoringStatus.UNAVAILABLE
        assert result.ai_score is None

    def test_local_fallback_used_when_cloud_is_down(self):
        """When cloud fails and local provider is set, use local for scoring (AC-11)."""
        mock_cloud = MagicMock()
        mock_cloud.score.side_effect = Exception("API timeout")
        mock_local = MagicMock()
        mock_local.score.return_value = ScoringResult(
            ai_score=0.72,
            explanation="Local model match.",
            scoring_status=ScoringStatus.SCORED,
        )
        svc = AIProvider(cloud_provider=mock_cloud, local_provider=mock_local)
        result = svc.score_job(SAMPLE_JOB, SAMPLE_PROFILE)
        assert result.scoring_status == ScoringStatus.SCORED
        assert result.ai_score == pytest.approx(0.72)
        mock_local.score.assert_called_once()


class TestLocalGeneration:
    def test_local_provider_generates_document(self):
        """Local provider generates content for a CV or cover letter."""
        mock_local = MagicMock()
        mock_local.generate.return_value = "Generated CV content"
        svc = AIProvider(cloud_provider=None, local_provider=mock_local)
        content = svc.generate_document(
            prompt="Generate a tailored CV.",
            context={"job": SAMPLE_JOB, "cv": "Master CV text"},
        )
        assert content == "Generated CV content"
        mock_local.generate.assert_called_once()

    def test_no_local_provider_raises_on_generation(self):
        """When no local provider is configured, generation raises ValueError."""
        svc = AIProvider(cloud_provider=None, local_provider=None)
        with pytest.raises(ValueError, match="No local AI provider configured"):
            svc.generate_document(prompt="...", context={})
