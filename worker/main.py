"""APScheduler worker entry point.

This process runs independently from the API. It schedules periodic scraping
of job sources and queues jobs for AI scoring.

T18 adds the full scheduler, scoring queue, and adapter orchestration.
"""
import logging
import signal
import sys

from apscheduler.schedulers.blocking import BlockingScheduler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("jobnavigator.worker")

scheduler = BlockingScheduler()


def _shutdown(signum: int, frame: object) -> None:
    logger.info("Shutdown signal received. Stopping scheduler.")
    scheduler.shutdown(wait=False)
    sys.exit(0)


def main() -> None:
    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    logger.info("JobNavigator worker starting. Scheduler ready.")
    # T18 registers jobs here.
    scheduler.start()


if __name__ == "__main__":
    main()
