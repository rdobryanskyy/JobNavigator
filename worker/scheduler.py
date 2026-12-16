"""APScheduler-based scraping scheduler for all enabled job sources.

AC-09: Scraped jobs pass through the two-stage deduplication pipeline.
AC-12: health_status and last_run_at are updated after each adapter run.
"""
from __future__ import annotations

import datetime
import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from backend.jobs.deduplication import DeduplicationService
    from backend.sources.registry.repository import SourceRepository

logger = logging.getLogger(__name__)


class ScrapingScheduler:
    """Register enabled job sources in APScheduler and run the scraping pipeline."""

    def __init__(
        self,
        *,
        scheduler: Any,
        source_repo: "SourceRepository",
        dedup_service: "DeduplicationService",
        adapter_registry: dict,
    ) -> None:
        self._scheduler = scheduler
        self._source_repo = source_repo
        self._dedup = dedup_service
        self._adapters = adapter_registry

    def register_sources(self) -> None:
        """Read enabled sources from the DB and register each in APScheduler (AC-12)."""
        sources = self._source_repo.list_enabled()
        for source in sources:
            adapter_cls = self._adapters.get(source["adapter_type"])
            if adapter_cls is None:
                logger.warning(
                    "No adapter for adapter_type=%s (source_id=%s). Skipping.",
                    source["adapter_type"],
                    source["id"],
                )
                continue

            cron_expr = (source.get("schedule") or "0 */6 * * *").split()
            minute, hour = cron_expr[0], cron_expr[1]
            day, month, day_of_week = cron_expr[2], cron_expr[3], cron_expr[4]

            adapter = adapter_cls(source)
            self._scheduler.add_job(
                self._run_source,
                "cron",
                args=[source, adapter],
                id=f"source_{source['id']}",
                minute=minute,
                hour=hour,
                day=day,
                month=month,
                day_of_week=day_of_week,
                replace_existing=True,
            )
            logger.info(
                "Registered source_id=%s adapter_type=%s schedule=%s",
                source["id"],
                source["adapter_type"],
                source.get("schedule"),
            )

    def _run_source(self, source: dict, adapter: Any) -> None:
        """Run one adapter: scrape, deduplicate, record health (AC-09, AC-12)."""
        source_id = source["id"]
        try:
            jobs = adapter.search({})
            for job in jobs:
                self._dedup.process(job)

            now = datetime.datetime.now(datetime.timezone.utc)
            self._source_repo.update_health(
                source_id,
                health_status="working",
                last_run_at=now,
                last_success_at=now,
                last_error=None,
                success_rate=None,
                last_processed_hash=None,
            )
            logger.info("source_id=%s scraped %d jobs.", source_id, len(jobs))
        except Exception as exc:
            logger.error("source_id=%s scraping failed: %s", source_id, exc)
            self._source_repo.update_health(
                source_id,
                health_status="error",
                last_run_at=datetime.datetime.now(datetime.timezone.utc),
                last_success_at=None,
                last_error=str(exc),
                success_rate=None,
                last_processed_hash=None,
            )
