"""T3: Integration tests for signal_repo.py — SQLite :memory:.

Account scoping is provided by the test_db fixture (all rows belong to the
owner account; queries are auto-filtered to that account).
"""
import uuid
import pytest
from backend.models.db import Job


def _make_job(db):
    job = Job(
        id=uuid.uuid4(),
        external_id=f"ext-{uuid.uuid4()}",
        company="Acme",
        title="Engineer",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_create_signal(test_db):
    """create_signal returns a Signal row with the correct fields."""
    from backend.analyzer.signal_repo import create_signal
    sig = create_signal(
        test_db,
        category="language_gap",
        normalized_value="German C1 required, have B1",
    )
    assert sig.id is not None
    assert sig.category == "language_gap"
    assert sig.enabled is True


def test_find_duplicate_returns_existing(test_db):
    """find_duplicate returns the existing Signal when category+value match."""
    from backend.analyzer.signal_repo import create_signal, find_duplicate
    create_signal(
        test_db,
        category="language_gap",
        normalized_value="German C1 required, have B1",
    )
    dup = find_duplicate(test_db,
                         category="language_gap",
                         normalized_value="German C1 required, have B1")
    assert dup is not None


def test_find_duplicate_returns_none_when_absent(test_db):
    """find_duplicate returns None when no duplicate exists."""
    from backend.analyzer.signal_repo import find_duplicate
    result = find_duplicate(test_db,
                            category="language_gap",
                            normalized_value="German C1 required, have B1")
    assert result is None


def test_count_active_signals(test_db):
    """count_active_signals returns the number of enabled signals."""
    from backend.analyzer.signal_repo import create_signal, count_active_signals
    create_signal(test_db, category="language_gap", normalized_value="German C1")
    create_signal(test_db, category="domain_mismatch", normalized_value="Environmental law")
    count = count_active_signals(test_db)
    assert count == 2


def test_upsert_job_signal_idempotent(test_db):
    """upsert_job_signal called twice creates only one JobSignal row."""
    from backend.models.db import JobSignal
    from backend.analyzer.signal_repo import create_signal, upsert_job_signal
    job = _make_job(test_db)
    sig = create_signal(test_db, category="domain_mismatch", normalized_value="Env law")
    upsert_job_signal(test_db, job_id=job.id, signal_id=sig.id)
    upsert_job_signal(test_db, job_id=job.id, signal_id=sig.id)
    rows = test_db.query(JobSignal).filter_by(job_id=job.id, signal_id=sig.id).all()
    assert len(rows) == 1


def test_get_signals_for_account(test_db):
    """get_signals_for_account returns signals in the current account scope."""
    from backend.analyzer.signal_repo import create_signal, get_signals_for_account
    create_signal(test_db, category="language_gap", normalized_value="German C1")
    signals = get_signals_for_account(test_db)
    assert len(signals) >= 1


def test_delete_signal_removes_row(test_db):
    """delete_signal removes the Signal row from the database."""
    from backend.models.db import Signal
    from backend.analyzer.signal_repo import create_signal, delete_signal
    sig = create_signal(test_db, category="other", normalized_value="Some blocker")
    delete_signal(test_db, signal_id=sig.id)
    fetched = test_db.query(Signal).filter_by(id=sig.id).first()
    assert fetched is None


def test_update_signal_enabled_false(test_db):
    """update_signal can set enabled=False (AC-05)."""
    from backend.analyzer.signal_repo import create_signal, update_signal
    sig = create_signal(test_db, category="language_gap", normalized_value="German C1")
    updated = update_signal(test_db, signal_id=sig.id, enabled=False)
    assert updated.enabled is False


def test_update_signal_category_and_value(test_db):
    """update_signal can change category and normalized_value (AC-12)."""
    from backend.analyzer.signal_repo import create_signal, update_signal
    sig = create_signal(test_db, category="language_gap", normalized_value="German C1")
    updated = update_signal(test_db, signal_id=sig.id, category="domain_mismatch",
                            normalized_value="Environmental law")
    assert updated.category == "domain_mismatch"
    assert updated.normalized_value == "Environmental law"
