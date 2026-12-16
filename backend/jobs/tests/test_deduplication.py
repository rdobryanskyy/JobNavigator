"""Unit tests for two-stage deduplication service.

AC-09: Exact content_hash match merges; fuzzy match at >=80% merges;
       no match inserts a new Job; dead-letter log after 3 store errors.
"""
from unittest.mock import MagicMock, patch, call

import pytest

from backend.jobs.deduplication import (
    DeduplicationService,
    DeduplicationResult,
    DeduplicationOutcome,
)
from backend.sources.adapters.base import AdapterJob


def _make_job(
    title: str = "Python Developer",
    company: str = "Acme",
    description: str = "Build APIs with Python.",
    source_id: str = "src_001",
) -> AdapterJob:
    return AdapterJob(
        title=title,
        company_name=company,
        source_id=source_id,
        location="Berlin",
        description=description,
        url=f"https://example.com/{source_id}",
    )


class TestExactHashMatch:
    def test_exact_match_returns_merged_outcome(self):
        mock_job_repo = MagicMock()
        mock_source_repo = MagicMock()

        existing = {"id": 42, "content_hash": "EXISTING_HASH"}
        mock_job_repo.find_by_content_hash.return_value = existing

        svc = DeduplicationService(mock_job_repo, mock_source_repo, source_id=1)
        job = _make_job()
        result = svc.process(job)

        assert result.outcome == DeduplicationOutcome.MERGED
        assert result.job_id == 42
        mock_job_repo.find_by_content_hash.assert_called_once()
        mock_job_repo.create.assert_not_called()


class TestFuzzyMatch:
    def test_fuzzy_match_at_80_percent_merges(self):
        mock_job_repo = MagicMock()
        mock_source_repo = MagicMock()

        # No exact hash match.
        mock_job_repo.find_by_content_hash.return_value = None
        # Fuzzy candidates: one candidate with the same normalized names.
        candidate = {
            "id": 7,
            "normalized_title": "python developer",
            "normalized_company_name": "acme",
        }
        mock_job_repo.find_fuzzy_candidates.return_value = [candidate]

        svc = DeduplicationService(mock_job_repo, mock_source_repo, source_id=1)
        result = svc.process(_make_job())

        assert result.outcome == DeduplicationOutcome.MERGED
        assert result.job_id == 7

    def test_no_fuzzy_match_inserts_new_job(self):
        mock_job_repo = MagicMock()
        mock_source_repo = MagicMock()

        mock_job_repo.find_by_content_hash.return_value = None
        mock_job_repo.find_fuzzy_candidates.return_value = []
        mock_job_repo.create.return_value = {"id": 99}

        svc = DeduplicationService(mock_job_repo, mock_source_repo, source_id=1)
        result = svc.process(_make_job())

        assert result.outcome == DeduplicationOutcome.INSERTED
        assert result.job_id == 99
        mock_job_repo.create.assert_called_once()


class TestDeadLetterLog:
    def test_three_store_errors_logs_to_dead_letter(self, tmp_path):
        mock_job_repo = MagicMock()
        mock_source_repo = MagicMock()

        mock_job_repo.find_by_content_hash.return_value = None
        mock_job_repo.find_fuzzy_candidates.return_value = []
        mock_job_repo.create.side_effect = Exception("DB write error")

        dead_letter_path = tmp_path / "dead_letter.log"
        svc = DeduplicationService(
            mock_job_repo,
            mock_source_repo,
            source_id=1,
            max_retries=3,
            dead_letter_log=str(dead_letter_path),
        )

        result = svc.process(_make_job())

        assert result.outcome == DeduplicationOutcome.DEAD_LETTERED
        assert dead_letter_path.exists()
        log_text = dead_letter_path.read_text()
        assert "Python Developer" in log_text

    def test_processing_continues_after_dead_letter(self, tmp_path):
        """After 3 store errors, process returns DEAD_LETTERED and does not raise."""
        mock_job_repo = MagicMock()
        mock_source_repo = MagicMock()

        mock_job_repo.find_by_content_hash.return_value = None
        mock_job_repo.find_fuzzy_candidates.return_value = []
        mock_job_repo.create.side_effect = Exception("DB write error")

        svc = DeduplicationService(
            mock_job_repo,
            mock_source_repo,
            source_id=1,
            max_retries=3,
            dead_letter_log=str(tmp_path / "dl.log"),
        )

        # Must not raise.
        result = svc.process(_make_job())
        assert result.outcome == DeduplicationOutcome.DEAD_LETTERED
