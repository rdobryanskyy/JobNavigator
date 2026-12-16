"""AI Provider abstraction: cloud scoring, local generation, and graceful fallback.

AC-11:
- Cloud provider scores a job and returns ai_score with explanation.
- Local provider generates documents (CV, cover letter).
- When cloud provider is unavailable, scoring_status is set to unavailable
  without raising. The caller writes this to the jobs table.
- Local provider is used as scoring fallback when cloud is down.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from backend.jobs.domain import ScoringStatus

if TYPE_CHECKING:
    from backend.ai.cloud import CloudAIProvider
    from backend.ai.local import LocalAIProvider

logger = logging.getLogger(__name__)


@dataclass
class ScoringResult:
    """Result returned by score_job()."""

    ai_score: float | None
    explanation: str | None
    scoring_status: ScoringStatus


class AIProvider:
    """Facade that selects between cloud and local AI providers.

    Usage:
        svc = AIProvider(cloud_provider=ClaudeProvider(), local_provider=LMStudioProvider())
        result = svc.score_job(job_dict, profile_dict)
        content = svc.generate_document(prompt, context)
    """

    def __init__(
        self,
        *,
        cloud_provider: "CloudAIProvider | None" = None,
        local_provider: "LocalAIProvider | None" = None,
    ) -> None:
        self._cloud = cloud_provider
        self._local = local_provider

    def score_job(self, job: dict, profile: dict) -> ScoringResult:
        """Score a job against a Search Profile (AC-11).

        Tries cloud provider first. Falls back to local if cloud fails.
        Returns scoring_status=unavailable when both are down or not configured.
        """
        # Try cloud first.
        if self._cloud is not None:
            try:
                return self._cloud.score(job, profile)
            except Exception as exc:
                logger.warning("Cloud scoring failed: %s. Trying local fallback.", exc)

        # Try local fallback.
        if self._local is not None:
            try:
                return self._local.score(job, profile)
            except Exception as exc:
                logger.warning("Local scoring failed: %s.", exc)

        # Both providers failed or are not configured.
        logger.warning("All AI providers unavailable for job_id=%s", job.get("id"))
        return ScoringResult(
            ai_score=None,
            explanation=None,
            scoring_status=ScoringStatus.UNAVAILABLE,
        )

    def generate_document(self, *, prompt: str, context: dict[str, Any]) -> str:
        """Generate a document (tailored CV, cover letter) using the local provider.

        The local provider is used for generation because generation requires
        large context windows and produces verbose output — cloud calls are
        expensive for this workload.

        Raises ValueError when no provider is configured.
        """
        if self._local is not None:
            return self._local.generate(prompt=prompt, context=context)
        # Cloud fallback removed: spec §6.1 requires Master CV (PII) to stay
        # on the local machine. Only the local AI provider generates documents.
        raise ValueError(
            "No local AI provider configured for document generation. "
            "Set LOCAL_AI_BASE_URL and LOCAL_AI_MODEL in .env."
        )
