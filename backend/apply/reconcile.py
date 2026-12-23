"""Daily check of the records of the Submissions (spec §6, data-model.md). It changes no row.

A finished Submission must have its copy, and the copy must agree with the approved hash. The
copies that the Job Seeker deleted (AC-31) are no error. Logs have ids only.
"""
import logging

from backend.apply import snapshots
from backend.models import db as models

logger = logging.getLogger("jobnavigator.apply.reconcile")

_FINISHED = ("confirmed", "unconfirmed", "failed", "handoff")


def _is_complete(db, row) -> bool:
    if row.snapshot_id is None:
        # A deletion also removes the hash. A later Submission has a hash and needs its copy.
        return row.copies_purged_at is not None and row.snapshot_sha256 is None
    copy = db.get(models.PackageSnapshot, row.snapshot_id)
    if copy is None:
        return False
    correct = copy.sha256 == row.snapshot_sha256 and snapshots.verify_snapshot(copy)
    db.expunge(copy)   # the PDFs must not stay in memory for all rows
    return correct


def reconcile_account(db) -> tuple[int, int]:
    """(checked, errors) for the finished Submissions of the current account."""
    submission, package = models.Submission, models.ApplicationPackage
    rows = (db.query(submission.id, submission.snapshot_id, submission.snapshot_sha256,
                     package.copies_purged_at)
            .join(package, package.id == submission.package_id)
            .filter(submission.status.in_(_FINISHED)).all())
    errors = 0
    for row in rows:
        try:
            complete = _is_complete(db, row)
        except Exception as error:   # one record must not stop the others
            logger.error("submission %s: check error %s", row.id, type(error).__name__)
            complete = False
        if not complete:
            errors += 1
            logger.error("submission %s: the record is not complete or not correct", row.id)
    return len(rows), errors
