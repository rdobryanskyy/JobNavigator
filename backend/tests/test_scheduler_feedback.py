"""T7: Integration test for the batch_rescore APScheduler daily job.

Calls _batch_rescore_for_account directly (bypassing tracked_run) and verifies
the result dict has the expected keys.
"""
import uuid
import pytest
from unittest.mock import patch
from backend.models.db import Job, Signal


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


class _FakeRun:
    summary = None


class _FakeTrackedRun:
    """No-op async context manager that replaces tracked_run in tests."""

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return _FakeRun()

    async def __aexit__(self, *args):
        return False


async def test_batch_rescore_job_function_returns_result_dict(test_db, monkeypatch):
    """_batch_rescore_for_account returns {processed, errors} with the correct values."""
    _make_job(test_db, description="German C1 required, have B1.")
    sig = Signal(
        id=uuid.uuid4(),
        category="language_gap",
        normalized_value="German C1 required, have B1",
        enabled=True,
    )
    test_db.add(sig)
    test_db.commit()

    # Patch SessionLocal to return the test session.
    import backend.scheduler as sched_mod
    monkeypatch.setattr(sched_mod, "SessionLocal", lambda: test_db)

    with patch("backend.job_monitor.tracked_run", _FakeTrackedRun):
        from backend.scheduler import _batch_rescore_for_account
        result = await _batch_rescore_for_account()

    assert result is not None
    assert "processed" in result
    assert "errors" in result
    assert result["processed"] >= 1
    assert result["errors"] == 0


async def test_batch_rescore_job_no_active_signals_returns_zero(test_db, monkeypatch):
    """_batch_rescore_for_account returns processed=0 when there are no active signals."""
    _make_job(test_db)
    # No signals in DB.

    import backend.scheduler as sched_mod
    monkeypatch.setattr(sched_mod, "SessionLocal", lambda: test_db)

    with patch("backend.job_monitor.tracked_run", _FakeTrackedRun):
        from backend.scheduler import _batch_rescore_for_account
        result = await _batch_rescore_for_account()

    assert result["processed"] == 0
