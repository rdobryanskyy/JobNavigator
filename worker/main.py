"""APScheduler worker entry point (AC-01, AC-09, AC-11, AC-12).

This process runs independently from the API. It:
1. Registers enabled job sources in APScheduler on their configured cron schedules.
2. Runs a periodic scoring pass to score PENDING jobs.
"""
import logging
import signal
import sys

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import create_engine

from backend.ai.provider import AIProvider
from backend.config import DATABASE_URL, SCRAPE_SCHEDULE_CRON
from backend.jobs.deduplication import DeduplicationService
from backend.jobs.repository import JobRepository
from backend.sources.adapters.arbeitsagentur.adapter import ArbeitsagenturAdapter
from backend.sources.registry.repository import SourceRepository
from worker.scheduler import ScrapingScheduler
from worker.scoring_queue import ScoringQueue

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("jobnavigator.worker")

_ADAPTER_REGISTRY = {
    "arbeitsagentur": ArbeitsagenturAdapter,
}

_SCORING_CRON = SCRAPE_SCHEDULE_CRON or "*/15 * * * *"

scheduler = BlockingScheduler()


def _make_conn():
    engine = create_engine(DATABASE_URL)
    return engine.connect()


def _shutdown(signum: int, frame: object) -> None:
    logger.info("Shutdown signal received. Stopping scheduler.")
    scheduler.shutdown(wait=False)
    sys.exit(0)


def _run_scoring() -> None:
    with _make_conn() as conn:
        queue = ScoringQueue(job_repo=JobRepository(conn), ai_provider=AIProvider())
        queue.process_pending()
        conn.commit()


def main() -> None:
    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    with _make_conn() as conn:
        source_repo = SourceRepository(conn)
        dedup = DeduplicationService(
            job_repo=JobRepository(conn),
            source_repo=source_repo,
        )
        scraping = ScrapingScheduler(
            scheduler=scheduler,
            source_repo=source_repo,
            dedup_service=dedup,
            adapter_registry=_ADAPTER_REGISTRY,
        )
        scraping.register_sources()
        conn.commit()

    cron_parts = _SCORING_CRON.split()
    scheduler.add_job(
        _run_scoring,
        "cron",
        id="scoring_queue",
        minute=cron_parts[0],
        hour=cron_parts[1],
    )

    logger.info("JobNavigator worker started. Scheduler running.")
    scheduler.start()


if __name__ == "__main__":
    main()
