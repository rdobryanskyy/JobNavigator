"""Neutral Telegram notifications: results and automatic stops (SAD §7, events.md).

No table keeps "notification sent". The ActivityLog of the account does, thus a restart sends
nothing again. The row is saved before the send: events.md gives no delivery guarantee, and a
Telegram error gets no second try. The dashboard always shows the full state.
Logs have ids and codes only.
"""
import logging

from backend.models import db as models
from backend.notifier import telegram

logger = logging.getLogger("jobnavigator.apply.notifications")

_KINDS = {"confirmed": "application_sent", "unconfirmed": "result_unconfirmed",
          "failed": "handoff_created", "handoff": "handoff_created"}
_AUTOMATIC_STOPS = ("three_failures", "marked_error")
# ActivityLog types: one row for each handled result, one for each change of the mode
_RESULT_LOG, _MODE_LOG = "apply_notification", "apply_mode"


def mode_row(state: str):
    """The state of Unattended Mode. `enable_unattended` saves "on" in its own transaction,
    so a later stop is always a new state."""
    on = "on" if state == "on" else "off"
    return models.ActivityLog(
        type=_MODE_LOG, message=f"Unattended Mode is {on}", details={"state": state})


def _record(db, log_type, message, details) -> None:
    db.add(models.ActivityLog(type=log_type, message=message, details=details))
    db.commit()


async def _send(kind) -> None:
    try:
        await telegram.send_apply_notice(kind)
    except Exception as error:   # Telegram must not stop the job
        logger.warning("notification %s: send error %s", kind, type(error).__name__)


def _new_results(db) -> list:
    """(id, status) of the finished Submissions without a notification, the oldest first."""
    log, submission = models.ActivityLog, models.Submission
    handled = {row.details["submission_id"]
               for row in db.query(log.details).filter(log.type == _RESULT_LOG)}
    rows = (db.query(submission.id, submission.status)
            .filter(submission.status.in_(tuple(_KINDS)),
                    submission.resolved_at.is_(None))   # the Job Seeker gave this result
            .order_by(submission.finished_at, submission.id))
    return [(str(row.id), row.status) for row in rows if str(row.id) not in handled]


def _new_stop(db) -> bool:
    """Saves a change of the mode. True if the change is an automatic stop."""
    settings = db.query(models.ApplySettings).first()
    if settings is None:
        return False
    on = settings.unattended_enabled_at is not None
    state = "on" if on else f"off:{settings.unattended_off_reason}"
    log = models.ActivityLog
    last = db.query(log.details).filter(log.type == _MODE_LOG).order_by(
        log.created_at.desc()).first()
    if last and last.details["state"] == state:
        return False
    db.add(mode_row(state))
    db.commit()
    return not on and settings.unattended_off_reason in _AUTOMATIC_STOPS


async def notify_account() -> None:
    """Send the new notifications of the current account to its own chat."""
    with models.SessionLocal() as db:
        if _new_stop(db):
            await _send("unattended_stopped")
        for submission_id, status in _new_results(db):
            kind = _KINDS[status]
            _record(db, _RESULT_LOG, telegram.APPLY_NOTICES[kind],
                    {"submission_id": submission_id, "kind": kind})
            await _send(kind)
