"""T1: ORM model smoke tests — JobFeedback, Signal, JobSignal, Job.signal_penalty.

These tests run with SQLite :memory: (the test_db fixture) and confirm that:
- The three new tables can be created.
- Rows can be inserted and read back.
- Job.signal_penalty exists and defaults to 0.
"""
import uuid
import pytest
from backend.models.db import Job


def _make_job(db):
    job = Job(
        external_id="ext-123",
        account_id=None,
        company="Acme",
        title="Engineer",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_job_signal_penalty_default(test_db):
    """Job.signal_penalty exists and defaults to 0."""
    job = _make_job(test_db)
    assert hasattr(job, "signal_penalty")
    assert job.signal_penalty == 0


def test_job_feedback_create(test_db):
    """JobFeedback row can be created and read back."""
    from backend.models.db import JobFeedback
    job = _make_job(test_db)
    fb = JobFeedback(
        id=uuid.uuid4(),
        account_id=None,
        job_id=job.id,
        text="This job requires C1 German. I have B1.",
        note_only=False,
    )
    test_db.add(fb)
    test_db.commit()

    fetched = test_db.query(JobFeedback).filter_by(id=fb.id).first()
    assert fetched is not None
    assert fetched.text == "This job requires C1 German. I have B1."
    assert fetched.note_only is False


def test_signal_create(test_db):
    """Signal row can be created and read back."""
    from backend.models.db import Signal
    sig = Signal(
        id=uuid.uuid4(),
        account_id=None,
        category="language_gap",
        normalized_value="German C1 required, have B1",
        enabled=True,
    )
    test_db.add(sig)
    test_db.commit()

    fetched = test_db.query(Signal).filter_by(id=sig.id).first()
    assert fetched is not None
    assert fetched.category == "language_gap"
    assert fetched.enabled is True


def test_job_signal_create(test_db):
    """JobSignal row can be created and read back."""
    from backend.models.db import Signal, JobSignal
    job = _make_job(test_db)
    sig = Signal(
        id=uuid.uuid4(),
        account_id=None,
        category="domain_mismatch",
        normalized_value="environmental law",
        enabled=True,
    )
    test_db.add(sig)
    test_db.commit()

    js = JobSignal(
        id=uuid.uuid4(),
        job_id=job.id,
        signal_id=sig.id,
    )
    test_db.add(js)
    test_db.commit()

    fetched = test_db.query(JobSignal).filter_by(id=js.id).first()
    assert fetched is not None
    assert fetched.job_id == job.id
    assert fetched.signal_id == sig.id


def test_job_feedback_note_only(test_db):
    """JobFeedback.note_only can be set to True."""
    from backend.models.db import JobFeedback
    job = _make_job(test_db)
    fb = JobFeedback(
        id=uuid.uuid4(),
        account_id=None,
        job_id=job.id,
        text="I do not like it.",
        note_only=True,
    )
    test_db.add(fb)
    test_db.commit()

    fetched = test_db.query(JobFeedback).filter_by(id=fb.id).first()
    assert fetched.note_only is True


def test_signal_dedup_constraint(test_db):
    """UNIQUE(account_id, category, normalized_value) prevents duplicates."""
    from backend.models.db import Signal
    from sqlalchemy.exc import IntegrityError
    account_id = uuid.uuid4()
    sig1 = Signal(
        id=uuid.uuid4(),
        account_id=account_id,
        category="language_gap",
        normalized_value="German C1 required, have B1",
        enabled=True,
    )
    test_db.add(sig1)
    test_db.commit()

    sig2 = Signal(
        id=uuid.uuid4(),
        account_id=account_id,
        category="language_gap",
        normalized_value="German C1 required, have B1",
        enabled=True,
    )
    test_db.add(sig2)
    with pytest.raises(IntegrityError):
        test_db.commit()
    test_db.rollback()


def test_seed_migration_includes_signal_penalty():
    """seed.run_migrations SQL list includes the signal_penalty ALTER statement."""
    import inspect
    import backend.seed as seed_mod

    src = inspect.getsource(seed_mod.run_migrations)
    assert "signal_penalty" in src, (
        "run_migrations must include ALTER TABLE jobs ADD COLUMN IF NOT EXISTS signal_penalty"
    )
