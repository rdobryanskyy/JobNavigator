"""Two-stage deduplication service (ADR-0006).

Stage 1: Exact content_hash match — fastest; identifies bitwise-identical postings.
Stage 2: Fuzzy match by normalized_company_name and normalized_title at >= 80%.

AC-09:
- Exact content_hash match merges the new source into the existing Job.
- Fuzzy match at similarity >= 80% merges sources.
- No match inserts a new Job.
- After max_retries store errors the job is logged to the dead-letter log
  and processing continues.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from rapidfuzz import fuzz

from backend.jobs.domain import compute_content_hash, normalize_company_name, normalize_title
from backend.sources.adapters.base import AdapterJob

if TYPE_CHECKING:
    from backend.jobs.repository import JobRepository
    from backend.sources.registry.repository import SourceRepository

logger = logging.getLogger(__name__)

_FUZZY_THRESHOLD = 80.0  # Minimum similarity score to consider a match (ADR-0006).


class DeduplicationOutcome(str, Enum):
    MERGED = "merged"       # Job already existed; new source entry added.
    INSERTED = "inserted"   # New job row created.
    DEAD_LETTERED = "dead_lettered"  # Store failed after max_retries; logged.


@dataclass
class DeduplicationResult:
    outcome: DeduplicationOutcome
    job_id: int | None


class DeduplicationService:
    """Process an AdapterJob through the two-stage dedup pipeline."""

    def __init__(
        self,
        job_repo: "JobRepository",
        source_repo: "SourceRepository | None" = None,
        *,
        source_id: int | None = None,
        max_retries: int = 3,
        dead_letter_log: str = "/tmp/jobnavigator_dead_letter.log",
    ) -> None:
        self._job_repo = job_repo
        self._source_repo = source_repo
        self._source_id = source_id
        self._max_retries = max_retries
        self._dead_letter_log = dead_letter_log

    def process(self, job: AdapterJob) -> DeduplicationResult:
        """Run the two-stage dedup pipeline for a single AdapterJob."""
        norm_title = normalize_title(job.title)
        norm_company = normalize_company_name(job.company_name)
        content_hash = compute_content_hash(job.title, job.company_name, job.description or "")

        # Stage 1: Exact hash match.
        existing = self._job_repo.find_by_content_hash(content_hash)
        if existing is not None:
            logger.debug("Exact hash match: job_id=%d", existing["id"])
            return DeduplicationResult(outcome=DeduplicationOutcome.MERGED, job_id=existing["id"])

        # Stage 2: Fuzzy match by normalized company + title.
        candidates = self._job_repo.find_fuzzy_candidates(norm_company, norm_title)
        for candidate in candidates:
            title_sim = fuzz.ratio(norm_title, candidate.get("normalized_title", ""))
            company_sim = fuzz.ratio(norm_company, candidate.get("normalized_company_name", ""))
            if title_sim >= _FUZZY_THRESHOLD and company_sim >= _FUZZY_THRESHOLD:
                logger.debug(
                    "Fuzzy match: job_id=%d (title_sim=%.1f, company_sim=%.1f)",
                    candidate["id"], title_sim, company_sim,
                )
                return DeduplicationResult(
                    outcome=DeduplicationOutcome.MERGED,
                    job_id=candidate["id"],
                )

        # No match — insert new job.
        return self._insert_with_retry(job, norm_title, norm_company, content_hash)

    def _insert_with_retry(
        self,
        job: AdapterJob,
        norm_title: str,
        norm_company: str,
        content_hash: str,
    ) -> DeduplicationResult:
        last_error: Exception | None = None
        for attempt in range(1, self._max_retries + 1):
            try:
                new_job = self._job_repo.create(
                    title=job.title,
                    normalized_title=norm_title,
                    company_name=job.company_name,
                    normalized_company_name=norm_company,
                    location=job.location,
                    description=job.description,
                    url=job.url,
                    language=job.language or "de",
                    salary_min=job.salary_min,
                    salary_max=job.salary_max,
                    salary_currency=job.salary_currency,
                    experience_level=job.experience_level,
                    content_hash=content_hash,
                )
                return DeduplicationResult(
                    outcome=DeduplicationOutcome.INSERTED,
                    job_id=new_job["id"],
                )
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Dedup insert attempt %d/%d failed: %s", attempt, self._max_retries, exc
                )

        # All retries exhausted — write to dead-letter log.
        self._write_dead_letter(job, last_error)
        return DeduplicationResult(outcome=DeduplicationOutcome.DEAD_LETTERED, job_id=None)

    def _write_dead_letter(self, job: AdapterJob, error: Exception | None) -> None:
        entry = {
            "title": job.title,
            "company_name": job.company_name,
            "source_id": job.source_id,
            "url": job.url,
            "error": str(error),
        }
        try:
            with open(self._dead_letter_log, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            logger.error("Job dead-lettered: %s — %s", job.title, error)
        except OSError as write_exc:
            logger.error("Failed to write dead-letter log: %s", write_exc)
