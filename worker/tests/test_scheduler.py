"""Unit tests for worker scheduler and scoring queue (AC-01, AC-09, AC-11, AC-12).

AC-09: Scraped jobs pass through the two-stage deduplication pipeline.
AC-11: When AI Provider is unavailable, scoring_status is set to unavailable.
AC-12: health_status and last_run_at are updated after each adapter run.
"""
from unittest.mock import MagicMock, call

import pytest

from worker.scheduler import ScrapingScheduler
from worker.scoring_queue import ScoringQueue

SAMPLE_SOURCE = {
    "id": 1,
    "name": "Arbeitsagentur",
    "adapter_type": "arbeitsagentur",
    "schedule": "0 */6 * * *",
    "is_enabled": True,
    "url": "https://example.com",
}

SAMPLE_JOB = {
    "id": 10,
    "title": "Solution Architect",
    "scoring_status": "pending",
}


class TestScrapingScheduler:
    def setup_method(self):
        self.mock_scheduler = MagicMock()
        self.mock_source_repo = MagicMock()
        self.mock_dedup = MagicMock()
        self.mock_adapter = MagicMock()
        self.adapter_registry = {"arbeitsagentur": self.mock_adapter}

        self.sched = ScrapingScheduler(
            scheduler=self.mock_scheduler,
            source_repo=self.mock_source_repo,
            dedup_service=self.mock_dedup,
            adapter_registry=self.adapter_registry,
        )

    def test_register_sources_adds_job_per_enabled_source(self):
        """AC-12: Each enabled source is registered with APScheduler."""
        self.mock_source_repo.list_enabled.return_value = [SAMPLE_SOURCE]
        self.sched.register_sources()
        self.mock_scheduler.add_job.assert_called_once()

    def test_register_sources_skips_unknown_adapter(self):
        """Unknown adapter_type does not raise; source is skipped."""
        source = {**SAMPLE_SOURCE, "adapter_type": "unknown_board"}
        self.mock_source_repo.list_enabled.return_value = [source]
        self.sched.register_sources()
        self.mock_scheduler.add_job.assert_not_called()

    def test_run_source_calls_dedup_for_each_job(self):
        """AC-09: Each scraped job passes through the deduplication service."""
        from backend.sources.adapters.base import AdapterJob

        mock_job = AdapterJob(
            title="Dev",
            company_name="Acme",
            source_id="ext1",
            url="https://example.com",
        )
        self.mock_adapter.search.return_value = [mock_job]
        self.sched._run_source(SAMPLE_SOURCE, self.mock_adapter)
        self.mock_dedup.process.assert_called_once_with(mock_job)

    def test_run_source_records_working_health_on_success(self):
        """AC-12: health_status is set to working after a successful run."""
        self.mock_adapter.search.return_value = []
        self.sched._run_source(SAMPLE_SOURCE, self.mock_adapter)
        self.mock_source_repo.update_health.assert_called_once()
        call_kwargs = self.mock_source_repo.update_health.call_args.kwargs
        assert call_kwargs.get("health_status") == "working"

    def test_run_source_records_error_health_on_failure(self):
        """AC-12: update_health_error is called when the adapter raises (finding #17).

        update_health_error preserves last_success_at; it does not reset it to None.
        """
        self.mock_adapter.search.side_effect = RuntimeError("network error")
        self.sched._run_source(SAMPLE_SOURCE, self.mock_adapter)
        # Must call update_health_error, NOT update_health, to preserve last_success_at.
        self.mock_source_repo.update_health_error.assert_called_once()
        call_kwargs = self.mock_source_repo.update_health_error.call_args.kwargs
        assert "last_error" in call_kwargs
        assert "network error" in call_kwargs["last_error"]
        # update_health must NOT be called on the error path.
        self.mock_source_repo.update_health.assert_not_called()


class TestScoringQueue:
    def setup_method(self):
        self.mock_job_repo = MagicMock()
        self.mock_ai = MagicMock()
        self.queue = ScoringQueue(job_repo=self.mock_job_repo, ai_provider=self.mock_ai)

    def test_process_pending_scores_each_pending_job(self):
        """AC-11: Each pending job is scored."""
        from backend.ai.provider import ScoringResult
        from backend.jobs.domain import ScoringStatus

        self.mock_job_repo.search.return_value = [SAMPLE_JOB]
        self.mock_ai.score_job.return_value = ScoringResult(
            ai_score=0.9,
            explanation="Great fit.",
            scoring_status=ScoringStatus.SCORED,
        )
        self.queue.process_pending()
        self.mock_ai.score_job.assert_called_once_with(SAMPLE_JOB, {})
        self.mock_job_repo.update_score.assert_called_once()

    def test_process_pending_sets_unavailable_when_ai_fails(self):
        """AC-11: When AI is unavailable, scoring_status is set to unavailable."""
        from backend.ai.provider import ScoringResult
        from backend.jobs.domain import ScoringStatus

        self.mock_job_repo.search.return_value = [SAMPLE_JOB]
        self.mock_ai.score_job.return_value = ScoringResult(
            ai_score=None,
            explanation=None,
            scoring_status=ScoringStatus.UNAVAILABLE,
        )
        self.queue.process_pending()
        call_kwargs = self.mock_job_repo.update_score.call_args.kwargs
        assert call_kwargs["scoring_status"] == ScoringStatus.UNAVAILABLE

    def test_process_pending_no_jobs_is_a_no_op(self):
        """No pending jobs means no AI calls."""
        self.mock_job_repo.search.return_value = []
        self.queue.process_pending()
        self.mock_ai.score_job.assert_not_called()
