"""T3: Integration tests for feedback_repo.py — SQLite :memory:."""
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


def test_create_feedback(test_db):
    """create_feedback returns a JobFeedback row with the correct fields."""
    from backend.analyzer.feedback_repo import create_feedback
    job = _make_job(test_db)
    fb = create_feedback(test_db, job_id=job.id, text="Requires C1 German.")
    assert fb.id is not None
    assert fb.job_id == job.id
    assert fb.text == "Requires C1 German."
    assert fb.note_only is False


def test_create_feedback_empty_text_raises(test_db):
    """create_feedback raises ValueError when text is blank."""
    from backend.analyzer.feedback_repo import create_feedback
    job = _make_job(test_db)
    with pytest.raises(ValueError, match="text"):
        create_feedback(test_db, job_id=job.id, text="   ")


def test_mark_feedback_as_note(test_db):
    """mark_feedback_as_note sets note_only=True on the feedback row."""
    from backend.analyzer.feedback_repo import create_feedback, mark_feedback_as_note
    job = _make_job(test_db)
    fb = create_feedback(test_db, job_id=job.id, text="Vague reason.")
    assert fb.note_only is False
    updated = mark_feedback_as_note(test_db, feedback_id=fb.id)
    assert updated.note_only is True


def test_get_feedback_for_job(test_db):
    """get_feedback_for_job returns all feedback rows for a job in the current scope."""
    from backend.analyzer.feedback_repo import create_feedback, get_feedback_for_job
    job = _make_job(test_db)
    create_feedback(test_db, job_id=job.id, text="Too senior.")
    create_feedback(test_db, job_id=job.id, text="Wrong domain.")
    rows = get_feedback_for_job(test_db, job_id=job.id)
    assert len(rows) == 2


def test_feedback_text_stripped(test_db):
    """create_feedback strips whitespace from the feedback text."""
    from backend.analyzer.feedback_repo import create_feedback
    job = _make_job(test_db)
    fb = create_feedback(test_db, job_id=job.id, text="  Needs C1.  ")
    assert fb.text == "Needs C1."
