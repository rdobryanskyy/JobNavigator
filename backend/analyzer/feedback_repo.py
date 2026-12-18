"""Data access for the job_feedback table.

All functions take an open SQLAlchemy session and return ORM objects.
Account scoping is handled by the ORM middleware (install_scoping). Do not add
explicit account_id filters to queries — the middleware adds them automatically.
No business-rule enforcement lives here — see signal_domain.py for invariants.
"""
import uuid
import logging
from backend.models.db import JobFeedback

logger = logging.getLogger("jobnavigator.feedback_repo")


def create_feedback(db, *, job_id, text: str, account_id=None) -> JobFeedback:
    """Create and persist a new JobFeedback row.

    account_id is optional: when None, the ORM before_flush listener stamps the
    current account onto the row (AccountScoped / MT-2).

    Args:
        db: SQLAlchemy session.
        job_id: UUID of the job this feedback belongs to.
        text: Free-text feedback written by the Job Seeker.
        account_id: UUID of the owning account (None → stamped by scoping).

    Returns:
        The new JobFeedback row.

    Raises:
        ValueError: When text is blank (AC-02).
    """
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Feedback text must not be empty.")
    fb = JobFeedback(
        id=uuid.uuid4(),
        job_id=job_id,
        account_id=account_id,
        text=cleaned,
        note_only=False,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


def mark_feedback_as_note(db, *, feedback_id) -> JobFeedback:
    """Set note_only=True on an existing feedback row (AC-09, AC-15).

    Args:
        db: SQLAlchemy session.
        feedback_id: UUID of the feedback row to update.

    Returns:
        The updated JobFeedback row.
    """
    fb = db.query(JobFeedback).filter_by(id=feedback_id).first()
    if fb is None:
        raise ValueError(f"JobFeedback not found: {feedback_id}")
    fb.note_only = True
    db.commit()
    db.refresh(fb)
    return fb


def get_feedback_for_job(db, *, job_id) -> list:
    """Return all feedback rows for a job in the current account scope (AC-11).

    The account filter is applied automatically by the ORM scoping middleware.

    Args:
        db: SQLAlchemy session.
        job_id: UUID of the job.

    Returns:
        List of JobFeedback rows ordered by created_at ascending.
    """
    return (
        db.query(JobFeedback)
        .filter(JobFeedback.job_id == job_id)
        .order_by(JobFeedback.created_at)
        .all()
    )
