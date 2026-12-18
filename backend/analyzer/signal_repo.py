"""Data access for the signals and job_signals tables.

All functions take an open SQLAlchemy session and return ORM objects.
Account scoping is handled by the ORM middleware (install_scoping). Do not add
explicit account_id filters to queries — the middleware adds them automatically.
No business-rule enforcement lives here — see signal_domain.py for invariants.
"""
import uuid
import logging
from sqlalchemy.exc import IntegrityError
from backend.models.db import Signal, JobSignal, utcnow

logger = logging.getLogger("jobnavigator.signal_repo")


def create_signal(db, *, category: str, normalized_value: str,
                  source_feedback_id=None, account_id=None) -> Signal:
    """Create and persist a new Signal row.

    account_id is optional: when None, the ORM before_flush listener stamps the
    current account onto the row (AccountScoped / MT-2).

    Args:
        db: SQLAlchemy session.
        category: One of the SIGNAL_CATEGORIES values.
        normalized_value: Extracted and normalized signal text.
        source_feedback_id: UUID of the feedback row that produced this signal (nullable).
        account_id: UUID of the owning account (None → stamped by scoping).

    Returns:
        The new Signal row.
    """
    sig = Signal(
        id=uuid.uuid4(),
        account_id=account_id,
        category=category,
        normalized_value=normalized_value,
        source_feedback_id=source_feedback_id,
        enabled=True,
    )
    db.add(sig)
    db.commit()
    db.refresh(sig)
    return sig


def find_duplicate(db, *, category: str, normalized_value: str):
    """Return the Signal row matching (category, normalized_value) in the current scope, or None (AC-07).

    The account scope is applied automatically by the ORM scoping middleware.

    Args:
        db: SQLAlchemy session.
        category: Signal category to match.
        normalized_value: Signal value to match.

    Returns:
        Signal row or None.
    """
    return (
        db.query(Signal)
        .filter(
            Signal.category == category,
            Signal.normalized_value == normalized_value,
        )
        .first()
    )


def count_active_signals(db) -> int:
    """Return the count of enabled signals in the current account scope.

    The account scope is applied automatically by the ORM scoping middleware.

    Args:
        db: SQLAlchemy session.

    Returns:
        Integer count.
    """
    return (
        db.query(Signal)
        .filter(Signal.enabled.is_(True))
        .count()
    )


def get_signal(db, *, signal_id):
    """Return one Signal row by primary key in the current account scope, or None.

    Args:
        db: SQLAlchemy session.
        signal_id: UUID of the signal.

    Returns:
        Signal row or None.
    """
    return db.query(Signal).filter_by(id=signal_id).first()


def get_signals_for_account(db, *, enabled=None, after=None, before=None,
                             limit: int = 20) -> list:
    """Return signals in the current account scope with optional filtering and cursor pagination.

    The account scope is applied automatically by the ORM scoping middleware.

    Args:
        db: SQLAlchemy session.
        enabled: When given, filter to only enabled or only disabled signals.
        after: Cursor — return signals created after this signal_id.
        before: Cursor — return signals created before this signal_id.
        limit: Maximum number of rows to return.

    Returns:
        List of Signal rows ordered by created_at ascending.
    """
    query = db.query(Signal)
    if enabled is not None:
        query = query.filter(Signal.enabled.is_(enabled))
    if after is not None:
        anchor = db.query(Signal).filter_by(id=after).first()
        if anchor is not None:
            query = query.filter(Signal.created_at > anchor.created_at)
    if before is not None:
        anchor = db.query(Signal).filter_by(id=before).first()
        if anchor is not None:
            query = query.filter(Signal.created_at < anchor.created_at)
    return query.order_by(Signal.created_at).limit(limit).all()


def update_signal(db, *, signal_id, **fields) -> Signal:
    """Update editable fields on a Signal row (category, normalized_value, enabled).

    Args:
        db: SQLAlchemy session.
        signal_id: UUID of the signal to update.
        **fields: Keyword arguments with the fields to update.

    Returns:
        The updated Signal row.

    Raises:
        ValueError: When the signal does not exist in the current account scope.
    """
    sig = db.query(Signal).filter_by(id=signal_id).first()
    if sig is None:
        raise ValueError(f"Signal not found: {signal_id}")
    allowed = {"category", "normalized_value", "enabled"}
    for key, value in fields.items():
        if key in allowed:
            setattr(sig, key, value)
    sig.updated_at = utcnow()
    db.commit()
    db.refresh(sig)
    return sig


def delete_signal(db, *, signal_id) -> None:
    """Remove a Signal row (and all job_signals via cascade) from the database.

    Args:
        db: SQLAlchemy session.
        signal_id: UUID of the signal to delete.

    Raises:
        ValueError: When the signal does not exist in the current account scope.
    """
    sig = db.query(Signal).filter_by(id=signal_id).first()
    if sig is None:
        raise ValueError(f"Signal not found: {signal_id}")
    db.delete(sig)
    db.commit()


def upsert_job_signal(db, *, job_id, signal_id) -> None:
    """Write a JobSignal row; silently do nothing when it already exists (AC-08 idempotency).

    Args:
        db: SQLAlchemy session.
        job_id: UUID of the job.
        signal_id: UUID of the signal.
    """
    existing = (
        db.query(JobSignal)
        .filter_by(job_id=job_id, signal_id=signal_id)
        .first()
    )
    if existing is not None:
        return
    js = JobSignal(
        id=uuid.uuid4(),
        job_id=job_id,
        signal_id=signal_id,
    )
    db.add(js)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def get_job_signals(db, *, job_id) -> list:
    """Return triggered signal info for a job in the current account scope (AC-10, AC-11).

    The account scope is applied automatically via the Signal join (account_id on signals).

    Args:
        db: SQLAlchemy session.
        job_id: UUID of the job.

    Returns:
        List of dicts with keys signal_id, category, normalized_value.
    """
    rows = (
        db.query(JobSignal, Signal)
        .join(Signal, JobSignal.signal_id == Signal.id)
        .filter(JobSignal.job_id == job_id)
        .all()
    )
    return [
        {
            "signal_id": js.signal_id,
            "category": sig.category,
            "normalized_value": sig.normalized_value,
        }
        for js, sig in rows
    ]


def delete_job_signals_for_job(db, *, job_id) -> None:
    """Remove all JobSignal rows for a job. Called before a re-score pass.

    Args:
        db: SQLAlchemy session.
        job_id: UUID of the job.
    """
    db.query(JobSignal).filter_by(job_id=job_id).delete()
    db.commit()
