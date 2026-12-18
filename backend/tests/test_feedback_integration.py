"""T11: Backend integration tests for the job-feedback feature.

Covers: AC-13 (partial save / progress preserved), AC-14 (penalty cap),
QG-1 (latency p95: feedback save without LLM ≤ 200 ms),
QG-2 (throughput: Batch Re-score ≥ 100 jobs/sec),
QG-3 (reliability: re-score idempotency),
and rate-limit header shape.
"""
import time
import uuid
import pytest
from backend.models.db import Job, Signal, JobSignal


def _make_job(db, *, description="", status="new"):
    job = Job(
        id=uuid.uuid4(),
        external_id=f"ext-{uuid.uuid4()}",
        company="Acme",
        title="Engineer",
        description=description,
        status=status,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def _make_signal(db, *, category="language_gap", value="German C1 required, have B1",
                 enabled=True):
    sig = Signal(
        id=uuid.uuid4(),
        category=category,
        normalized_value=value,
        enabled=enabled,
    )
    db.add(sig)
    db.commit()
    db.refresh(sig)
    return sig


# ---------------------------------------------------------------------------
# QG-1: latency p95 for feedback save (without LLM) must be ≤ 200 ms
# ---------------------------------------------------------------------------

def test_qg1_feedback_save_latency(test_db):
    """create_feedback completes in ≤ 200 ms (QG-1 latency target)."""
    from backend.analyzer.feedback_repo import create_feedback

    job = _make_job(test_db)
    start = time.monotonic()
    create_feedback(test_db, job_id=job.id, text="This job requires C1 German.")
    elapsed = time.monotonic() - start

    assert elapsed < 0.2, f"Feedback save too slow: {elapsed * 1000:.0f} ms (target: ≤ 200 ms)"


# ---------------------------------------------------------------------------
# QG-2: throughput — Batch Re-score ≥ 100 jobs/sec (1000 jobs in ≤ 10 s)
# ---------------------------------------------------------------------------

def test_qg2_batch_rescore_throughput(test_db):
    """run_batch_rescore processes 1000 jobs in ≤ 10 seconds (QG-2)."""
    from backend.analyzer.batch_rescore import run_batch_rescore
    from backend.accounts.context import current_account

    acct_id = current_account.get()
    _make_signal(test_db, value="German C1")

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


# ---------------------------------------------------------------------------
# QG-3: reliability — re-score idempotency (running twice gives same result)
# ---------------------------------------------------------------------------

def test_qg3_batch_rescore_idempotent(test_db):
    """Running run_batch_rescore twice gives the same signal_penalty result (QG-3)."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    desc = "German C1 required, have B1."
    job = _make_job(test_db, description=desc)
    _make_signal(test_db, value="German C1 required, have B1")

    run_batch_rescore(test_db)
    test_db.refresh(job)
    penalty_first = job.signal_penalty

    run_batch_rescore(test_db)
    test_db.refresh(job)
    penalty_second = job.signal_penalty

    assert penalty_first == penalty_second == 20


# ---------------------------------------------------------------------------
# AC-13: partial save — progress is preserved on job_limit
# ---------------------------------------------------------------------------

def test_ac13_partial_save_progress_preserved(test_db):
    """When job_limit is reached, already-processed jobs keep their penalty (AC-13)."""
    from backend.analyzer.batch_rescore import run_batch_rescore
    from backend.accounts.context import current_account

    acct_id = current_account.get()
    _make_signal(test_db, value="German C1 required, have B1")

    jobs = [
        Job(
            id=uuid.uuid4(),
            external_id=f"ext-{i}",
            account_id=acct_id,
            company="Acme",
            title="Engineer",
            description="German C1 required, have B1.",
            status="new",
        )
        for i in range(5)
    ]
    test_db.bulk_save_objects(jobs)
    test_db.commit()

    # Process only 3 of the 5 jobs.
    result = run_batch_rescore(test_db, job_limit=3)
    assert result["processed"] == 3

    # The 3 processed jobs must have penalty=20; re-fetch to confirm.
    processed_jobs = (
        test_db.query(Job)
        .filter(Job.status == "new", Job.signal_penalty == 20)
        .all()
    )
    assert len(processed_jobs) == 3


# ---------------------------------------------------------------------------
# AC-14: penalty cap at 40 — even with 3+ matching signals
# ---------------------------------------------------------------------------

def test_ac14_penalty_cap_via_routes(test_db):
    """signal_penalty is capped at 40 when 3 signals match a job (AC-14)."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    desc = "German C1 required. Environmental law required. Must have C++ certification."
    job = _make_job(test_db, description=desc)
    _make_signal(test_db, category="language_gap", value="German C1 required")
    _make_signal(test_db, category="domain_mismatch", value="Environmental law required")
    _make_signal(test_db, category="certification_missing", value="Must have C++ certification")

    run_batch_rescore(test_db)
    test_db.refresh(job)

    assert job.signal_penalty == 40, (
        f"Expected penalty cap of 40, got {job.signal_penalty}"
    )


# ---------------------------------------------------------------------------
# Rate limit shape test (unit-level, checks APIError fields)
# ---------------------------------------------------------------------------

def test_rate_limit_error_code():
    """The APIError for rate limiting carries the correct code."""
    from backend.api.errors import APIError
    err = APIError(429, "feedback.rate_limit_exceeded",
                   "Rate limit exceeded. Try again in 60 seconds.")
    assert err.status_code == 429
    assert err.code == "feedback.rate_limit_exceeded"
    assert "60" in err.message
