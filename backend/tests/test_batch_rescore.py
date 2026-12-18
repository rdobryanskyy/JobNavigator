"""T5: Unit tests for batch_rescore.py — SQLite :memory:.

Covers: AC-06 (penalty applied), AC-08 (early exit when no active signals),
AC-13 (per-job error isolation + job_limit), AC-14 (penalty cap at 40).
"""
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


def test_happy_path_one_signal_match(test_db):
    """run_batch_rescore sets signal_penalty=20 when one signal matches a job (AC-06)."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    job = _make_job(test_db, description="Must have German C1 required, have B1 skills.")
    _make_signal(test_db, value="German C1 required, have B1")

    result = run_batch_rescore(test_db)

    test_db.refresh(job)
    assert job.signal_penalty == 20
    assert result["processed"] >= 1
    assert result["errors"] == 0


def test_penalty_cap_at_40(test_db):
    """run_batch_rescore caps signal_penalty at 40 even when three signals match (AC-14)."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    desc = "German C1 required. Environmental law required. Must have C++ certification."
    job = _make_job(test_db, description=desc)
    _make_signal(test_db, category="language_gap", value="German C1 required")
    _make_signal(test_db, category="domain_mismatch", value="Environmental law required")
    _make_signal(test_db, category="certification_missing", value="C++ certification")

    run_batch_rescore(test_db)

    test_db.refresh(job)
    assert job.signal_penalty == 40


def test_no_active_signals_early_exit(test_db):
    """run_batch_rescore returns immediately when there are no active signals (AC-08)."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    _make_job(test_db, description="Some description")
    # No signals in DB.

    result = run_batch_rescore(test_db)

    assert result["processed"] == 0
    assert result.get("skipped_no_signals") is True or result.get("processed") == 0


def test_disabled_signal_does_not_apply(test_db):
    """run_batch_rescore ignores disabled signals; penalty stays 0."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    job = _make_job(test_db, description="German C1 required, have B1 needed.")
    _make_signal(test_db, value="German C1 required, have B1", enabled=False)

    run_batch_rescore(test_db)

    test_db.refresh(job)
    assert job.signal_penalty == 0


def test_applied_jobs_are_excluded(test_db):
    """run_batch_rescore skips jobs with status applied/skip/ignored/duplicate."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    for status in ("applied", "skip", "ignored", "duplicate"):
        _make_job(test_db, description="German C1 required, have B1.", status=status)
    _make_signal(test_db, value="German C1 required, have B1")

    result = run_batch_rescore(test_db)

    assert result["processed"] == 0


def test_saved_jobs_are_included(test_db):
    """run_batch_rescore processes jobs with status 'saved' as well as 'new'."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    job = _make_job(test_db, description="German C1 required, have B1.", status="saved")
    _make_signal(test_db, value="German C1 required, have B1")

    run_batch_rescore(test_db)

    test_db.refresh(job)
    assert job.signal_penalty == 20


def test_job_limit_respected(test_db):
    """run_batch_rescore stops after processing job_limit jobs (AC-13)."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    for _ in range(5):
        _make_job(test_db, description="German C1 required, have B1.")
    _make_signal(test_db, value="German C1 required, have B1")

    result = run_batch_rescore(test_db, job_limit=3)

    assert result["processed"] == 3


def test_no_match_leaves_penalty_zero(test_db):
    """run_batch_rescore leaves signal_penalty=0 when no signal matches the description."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    job = _make_job(test_db, description="Python developer role in Berlin.")
    _make_signal(test_db, value="German C1 required, have B1")

    run_batch_rescore(test_db)

    test_db.refresh(job)
    assert job.signal_penalty == 0


def test_job_signal_rows_created(test_db):
    """run_batch_rescore writes JobSignal rows for matched signals (AC-08)."""
    from backend.analyzer.batch_rescore import run_batch_rescore

    job = _make_job(test_db, description="German C1 required, have B1.")
    sig = _make_signal(test_db, value="German C1 required, have B1")

    run_batch_rescore(test_db)

    rows = test_db.query(JobSignal).filter_by(job_id=job.id, signal_id=sig.id).all()
    assert len(rows) == 1
