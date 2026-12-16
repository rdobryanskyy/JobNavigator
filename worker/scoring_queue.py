"""AI scoring queue: score PENDING jobs using the AI Provider.

AC-11: When AI Provider is unavailable, scoring_status is set to unavailable.
AC-01: Scored jobs have ai_score and ai_score_explanation.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.ai.provider import AIProvider
    from backend.jobs.repository import JobRepository

logger = logging.getLogger(__name__)


class ScoringQueue:
    """Score pending jobs using the AI Provider."""

    def __init__(
        self,
        *,
        job_repo: "JobRepository",
        ai_provider: "AIProvider",
        default_profile: dict | None = None,
    ) -> None:
        self._job_repo = job_repo
        self._ai = ai_provider
        self._profile = default_profile or {}

    def process_pending(self) -> None:
        """Find all PENDING jobs and score them (AC-01, AC-11)."""
        pending = self._job_repo.search({"scoring_status": "pending"})
        logger.info("Scoring queue: %d pending jobs.", len(pending))

        for job in pending:
            result = self._ai.score_job(job, self._profile)
            self._job_repo.update_score(
                job["id"],
                ai_score=result.ai_score,
                scoring_status=result.scoring_status,
                explanation=result.explanation,
            )
            logger.info(
                "job_id=%s scored: status=%s score=%s",
                job["id"],
                result.scoring_status,
                result.ai_score,
            )
