"""Health recording helper: write adapter run results to job_sources.

AC-12: After each adapter run, record health_status, last_run_at, last_success_at,
       last_error, success_rate, and last_processed_hash.
AC-13: The source's is_enabled flag is not changed by health recording.
"""
from __future__ import annotations

import datetime
import hashlib
import logging

from sqlalchemy.engine import Connection

from backend.sources.adapters.base import AdapterHealthStatus
from backend.sources.registry.repository import SourceRepository

logger = logging.getLogger(__name__)


def record_run_result(
    conn: Connection,
    *,
    source_id: int,
    status: AdapterHealthStatus,
    error: str | None = None,
    processed_hash: str | None = None,
    success_rate: float | None = None,
) -> None:
    """Write the result of an adapter run to job_sources (AC-12).

    Args:
        conn: Active database connection.
        source_id: ID of the job source row.
        status: Health status reported by the adapter.
        error: Error message if status is ERROR or RATE_LIMITED.
        processed_hash: Hash of the last successfully processed batch.
        success_rate: Rolling success rate (0–100).
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    repo = SourceRepository(conn)
    repo.update_health(
        source_id,
        health_status=status.value,
        last_run_at=now,
        last_success_at=now if status == AdapterHealthStatus.WORKING else None,
        last_error=error,
        success_rate=success_rate,
        last_processed_hash=processed_hash,
    )
    logger.info("Source %d health recorded: %s", source_id, status.value)
