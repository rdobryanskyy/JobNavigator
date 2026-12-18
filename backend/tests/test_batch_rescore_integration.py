"""T5: Throughput integration test for batch_rescore.py.

Requirement (spec NFR): Batch Re-score >= 100 jobs/sec (arithmetic only, no LLM).
Test: 1000 jobs scored in <= 10 seconds.
"""
import time
import uuid
import pytest
from backend.models.db import Job, Signal


def test_throughput_1000_jobs(test_db):
    """run_batch_rescore processes 1000 jobs in <= 10 seconds (spec NFR)."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    # One matching signal — every job will match it.
    sig = Signal(
        id=uuid.uuid4(),
        category="language_gap",
        normalized_value="German C1",
        enabled=True,
    )
    test_db.add(sig)

    # bulk_save_objects bypasses before_flush, so stamp account_id explicitly.
    from backend.accounts.context import current_account
    acct_id = current_account.get()
    jobs = [
        Job(
            id=uuid.uuid4(),
            external_id=f"ext-{i}",
            account_id=acct_id,
            company="Acme",
            title="Engineer",
            description="German C1 required.",
            status="new",
        )
        for i in range(1000)
    ]
    test_db.bulk_save_objects(jobs)
    test_db.commit()

    start = time.monotonic()
    result = run_batch_rescore(test_db, job_limit=1000)
    elapsed = time.monotonic() - start

    assert result["processed"] == 1000
    assert elapsed <= 10, f"Throughput too slow: 1000 jobs in {elapsed:.1f}s (limit: 10s)"
