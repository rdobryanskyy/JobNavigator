"""Stop, resume and the decisions of the Job Seeker about a Submission (SAD §6 Flow 5, 8, 9).

Each function takes the session first and commits its change. Errors are `repo.NotFound` and
`repo.InvalidState`. Logs have ids and codes only.

Order of the locks: account, Submissions in id order, package, job. The account lock makes a
stop and the start of a Submission run one after the other. SQLite ignores the locks.
"""
import logging

from sqlalchemy import and_, or_

from backend.apply import answers, repo, repo_settings
from backend.apply.domain.states import can_transition_application, can_transition_submission
from backend.apply.domain.timing import approval_expired
# A Handoff that the Job Seeker sent (AC-26). The repo has the full rule.
from backend.apply.repo import mark_submitted_manually  # noqa: F401
from backend.models.db import ApplicationPackage, ApplySettings, Submission, utcnow

logger = logging.getLogger("jobnavigator.apply.sending")

# A Submission with one of these states has a sending result, thus it can have an error mark
_RESULT_STATUSES = ("confirmed", "unconfirmed", "failed")


def _locked_settings(db):
    """Lock the account. Gives its settings as they are after the lock, or None."""
    repo_settings._lock_account(db)
    db.flush()   # `populate_existing` must not drop a change of the caller
    return db.query(ApplySettings).populate_existing().first()


def _cancel_unattended(db, reason_code, now) -> None:
    """Cancel the queued Submissions without Approval. Commits the changes of the caller too."""
    ids = [row.id for row in db.query(Submission.id).filter(
        Submission.status == "queued", Submission.mode == "unattended")]
    repo.cancel_queued(db, ids, reason_code=reason_code, now=now)


def _lock_with_unattended(db, submission_id) -> None:
    """Lock this Submission and those that `_cancel_unattended` cancels, in id order."""
    (db.query(Submission.id)
     .filter(or_(Submission.id == submission_id,
                 and_(Submission.status == "queued", Submission.mode == "unattended")))
     .order_by(Submission.id).with_for_update(key_share=True).all())


def _mode_off(settings, off_reason) -> dict:
    """The changes that turn Unattended Mode off. A mode that is off keeps its reason."""
    if settings is None or settings.unattended_enabled_at is None:
        return {}
    return {"unattended_enabled_at": None, "unattended_off_reason": off_reason}


# ── Stop, resume and Unattended Mode off ─────────────────────────────────────

def stop_sending(db, *, now=None) -> None:
    """Start no new Submission (AC-15). A second call changes nothing."""
    now = now or utcnow()
    settings = _locked_settings(db)
    if settings is not None and settings.sending_stopped_at is not None:
        db.rollback()
        return
    repo_settings.save_settings(db, sending_stopped_at=now,
                                **_mode_off(settings, "sending_stopped"))
    _cancel_unattended(db, "sending_stopped", now)
    logger.info("sending stopped")


def resume_sending(db, *, now=None) -> None:
    """Let the queue continue. Unattended Mode stays off.

    `start_submission` cancels an expired Approval, thus this function does not use `now`.
    """
    settings = _locked_settings(db)
    if settings is None or settings.sending_stopped_at is None:
        db.rollback()
        return
    repo_settings.save_settings(db, sending_stopped_at=None)
    db.commit()
    logger.info("sending resumed")


def disable_unattended(db, *, now=None) -> None:
    """Turn off only Unattended Mode. The approved Submissions continue (AC-38)."""
    changes = _mode_off(_locked_settings(db), "turned_off")
    if not changes:
        db.rollback()
        return
    repo_settings.save_settings(db, **changes)
    _cancel_unattended(db, "unattended_off", now)
    logger.info("unattended mode turned off")


# ── Submissions ──────────────────────────────────────────────────────────────

def start_submission(db, submission_id, *, now=None) -> Submission | None:
    """The gate of the worker: the Submission in `running`, or None if it must not start."""
    now = now or utcnow()
    settings = _locked_settings(db)
    submission = repo._require(db, Submission, submission_id, lock=True)
    stopped = settings is not None and settings.sending_stopped_at is not None
    mode_off = settings is None or settings.unattended_enabled_at is None
    if (stopped or submission.status != "queued"
            or (submission.mode == "unattended" and mode_off)):
        db.rollback()
        return None
    if submission.mode == "approval" and approval_expired(submission.approved_at, now):
        repo.cancel_queued(db, [submission.id], reason_code="approval_expired", now=now)
        return None
    return repo.advance_submission(db, submission.id, "running", now=now)


def remove_from_queue(db, submission_id, *, now=None) -> Submission:
    return repo.cancel_submission(db, submission_id, now=now)


def _live_submission(db, package_id) -> Submission | None:
    """The Submission of the package that does not permit a new one, locked."""
    return (db.query(Submission)
            .filter(Submission.package_id == package_id,
                    Submission.status.in_(repo._LIVE_STATUSES))
            .with_for_update(key_share=True).populate_existing().first())


def withdraw(db, package_id, *, now=None) -> ApplicationPackage:
    """Refuse an Application. Not possible after the click (AC-38)."""
    repo_settings._lock_account(db)
    _live_submission(db, package_id)   # its lock comes before the lock of the package
    package = repo._require(db, ApplicationPackage, package_id, lock=True)
    if not can_transition_application(package.status, "withdrawn"):
        raise repo._reject(db, repo.InvalidState(
            f"Package in status {package.status} cannot be withdrawn"))
    # Read again: an Approval can end while this call waits for the package
    submission = _live_submission(db, package_id)
    if submission is not None:
        if not can_transition_submission(submission.status, "cancelled"):
            raise repo._reject(db, repo.InvalidState("The application is already sent"))
        repo._change(db, submission, "cancelled", "removed_from_queue", None, now)
    package.status = "withdrawn"
    repo._set_reason(package, None)
    db.commit()
    logger.info("package %s withdrawn", package.id)
    return package


def resolve_result(db, submission_id, *, received, now=None) -> Submission:
    """The actual result of an unconfirmed Submission, from the Job Seeker (AC-21)."""
    repo_settings._lock_account(db)
    submission = repo._require(db, Submission, submission_id, lock=True)
    if submission.status != "unconfirmed":
        raise repo._reject(db, repo.InvalidState("Only an unconfirmed Submission gets a result"))
    if received:
        return repo.advance_submission(db, submission.id, "confirmed", now=now)
    repo._change(db, submission, "failed", "not_received", None, now)
    # An answer can change after the click: then the draft is not `ready` (AC-40)
    package = repo.get_package(db, submission.package_id)
    answers.ask_again_if_outdated(db, package)
    db.commit()
    logger.info("submission %s is failed", submission.id)
    return submission


def mark_error(db, submission_id, *, now=None) -> Submission:
    """The Job Seeker says that a Submission was wrong (AC-16). A new Trial Run starts.

    A second call changes nothing.
    """
    now = now or utcnow()
    settings = _locked_settings(db)
    _lock_with_unattended(db, submission_id)
    submission = repo._require(db, Submission, submission_id, lock=True)
    if submission.status not in _RESULT_STATUSES:
        raise repo._reject(db, repo.InvalidState("The Submission has no sending result"))
    if submission.marked_error_at is not None:
        db.rollback()
        return submission
    submission.marked_error_at = now
    repo_settings.save_settings(db, trial_run_since=now,
                                **_mode_off(settings, "marked_error"))
    _cancel_unattended(db, "unattended_off", now)
    logger.info("submission %s marked as an error", submission.id)
    return submission
