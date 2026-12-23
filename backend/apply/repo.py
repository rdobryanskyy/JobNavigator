"""Data access for packages, the Submission queue and the tracker row.

Each function takes the session first and commits its change. The ORM adds the account scope, thus
a row of another account looks absent. A function that raises rolls the session back.
Logs have ids and states only, never a company or a title.
"""
import base64
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, null, or_
from sqlalchemy.exc import IntegrityError

from backend.apply.domain.companies import company_key, match_company
from backend.apply.domain.conditions import SubmissionRecord
from backend.apply.domain.roles import similar_titles
from backend.apply.domain.states import (
    REASON_CODES,
    application_status_after,
    can_transition_application,
    can_transition_submission,
)
from backend.apply.domain.timing import _utc
from backend.models.db import (
    Application,
    ApplicationPackage,
    Job,
    PackageSnapshot,
    Submission,
    utcnow,
)

logger = logging.getLogger("jobnavigator.apply.repo")

SAME_ROLE_WINDOW = timedelta(days=180)   # AC-23
# The same states as the index `uq_submissions_package_live`
_LIVE_STATUSES = ("queued", "running", "clicking", "unconfirmed", "confirmed")
_UNFINISHED_STATUSES = ("queued", "running", "clicking")
# Only a Submission or a manual sending moves a package into or out of these states
_SENDING_STATUSES = ("approved", "unconfirmed")
_REASON_IS_NECESSARY = ("failed", "handoff", "cancelled")   # events.md
_MODES = ("approval", "unattended")
_ORIGINS = ("manual", "unattended")


class NotFound(Exception):
    """The row does not exist for this account."""


class InvalidState(Exception):
    """The state of the row does not allow this action."""


class SubmissionExists(Exception):
    """The package has a live Submission."""

    def __init__(self, submission_id):
        super().__init__("The package has a Submission")
        self.submission_id = submission_id


@dataclass(frozen=True)
class PackagePage:
    items: list
    has_next: bool
    has_prev: bool
    next_cursor: str | None


@dataclass(frozen=True)
class RoleMatch:
    """An earlier application for the same role: a package or an old tracker row."""

    package_id: uuid.UUID | None
    application_id: uuid.UUID | None
    title: str
    submitted_at: datetime | None   # None: the application waits in the queue


def _reject(db, error: Exception) -> Exception:
    """Release the row locks before the caller gets the error."""
    db.rollback()
    return error


def _check_code(value, allowed) -> None:
    """The database has no list of codes. This error is a defect of the caller."""
    if value not in allowed:
        raise ValueError(f"Unknown code: {value!r}")


def _set_reason(row, reason_code, reason_detail=None) -> None:
    """The two together, so that an old detail does not stay with a new reason."""
    row.reason_code = reason_code
    row.reason_detail = reason_detail


def _require(db, model, row_id, *, lock=False):
    query = db.query(model).filter(model.id == row_id)
    if lock:
        db.flush()   # `populate_existing` must not drop a change of the caller
        query = query.with_for_update(key_share=True).populate_existing()
    row = query.first()
    if row is None:
        raise _reject(db, NotFound(f"{model.__name__} does not exist"))
    return row


# ── Packages ─────────────────────────────────────────────────────────────────

def get_package(db, package_id) -> ApplicationPackage | None:
    return db.query(ApplicationPackage).filter(ApplicationPackage.id == package_id).first()


def _package_of_job(db, job_id) -> ApplicationPackage | None:
    return db.query(ApplicationPackage).filter(ApplicationPackage.job_id == job_id).first()


def create_package(db, *, job_id, company, title, origin="manual", values=None):
    """(package, created). A job has one package: a second call returns the first one.

    `values`: more columns of the new package, for the same commit.
    """
    _check_code(origin, _ORIGINS)
    _require(db, Job, job_id)
    existing = _package_of_job(db, job_id)
    if existing:
        return existing, False
    package = ApplicationPackage(
        job_id=job_id, company=company, company_key=company_key(company) if company else None,
        title=title, origin=origin, status="preparing", **(values or {}))
    db.add(package)
    try:
        db.commit()
    except IntegrityError:   # another caller made the package first
        db.rollback()
        existing = _package_of_job(db, job_id)
        if existing is None:
            raise
        return existing, False
    logger.info("package %s created", package.id)
    return package, True


def _encode_cursor(package: ApplicationPackage) -> str:
    key = f"{package.updated_at.isoformat()}|{package.id}"
    return base64.urlsafe_b64encode(key.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    """A bad cursor raises ValueError."""
    moment, package_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
    return datetime.fromisoformat(moment), uuid.UUID(package_id)


def list_packages(db, *, statuses=None, after=None, before=None, limit=20) -> PackagePage:
    """Newest change first. `after` and `before` are cursors; do not use the two together."""
    updated, row_id = ApplicationPackage.updated_at, ApplicationPackage.id
    query = db.query(ApplicationPackage)
    if statuses:
        query = query.filter(ApplicationPackage.status.in_(statuses))
    if before:
        moment, last_id = _decode_cursor(before)
        query = query.filter(or_(updated > moment, and_(updated == moment, row_id > last_id)))
        query = query.order_by(updated.asc(), row_id.asc())
    else:
        if after:
            moment, last_id = _decode_cursor(after)
            query = query.filter(or_(updated < moment, and_(updated == moment, row_id < last_id)))
        query = query.order_by(updated.desc(), row_id.desc())
    rows = query.limit(limit + 1).all()
    more, items = len(rows) > limit, rows[:limit]
    if before:
        items = items[::-1]
    has_next, has_prev = (True, more) if before else (more, bool(after))
    cursor = _encode_cursor(items[-1]) if has_next and items else None
    return PackagePage(items, has_next, has_prev, cursor)


def set_package_status(db, package_id, status, *, reason_code=None,
                       reason_detail=None) -> ApplicationPackage:
    """A change of the preparation. The sending functions set the states of the sending."""
    _check_code(reason_code, (None, *REASON_CODES))
    package = _require(db, ApplicationPackage, package_id, lock=True)
    sending = (package.status in _SENDING_STATUSES or status in _SENDING_STATUSES
               or status == "submitted")
    if sending or not can_transition_application(package.status, status):
        raise _reject(db, InvalidState(f"Package cannot go from {package.status} to {status}"))
    package.status = status
    _set_reason(package, reason_code, reason_detail)
    db.commit()
    logger.info("package %s is %s", package.id, status)
    return package


# ── Submission queue ─────────────────────────────────────────────────────────

def get_submission(db, submission_id) -> Submission | None:
    return db.query(Submission).filter(Submission.id == submission_id).first()


def _live_submission_id(db, package_id):
    row = db.query(Submission.id).filter(
        Submission.package_id == package_id, Submission.status.in_(_LIVE_STATUSES)).first()
    return row.id if row else None


def enqueue_submission(db, package_id, snapshot_id, *, mode="approval", rows=(),
                       now=None) -> Submission:
    """Queue the newest copy. In the mode `approval` this call is also the Approval.

    `rows` are new rows for the same transaction, for example role confirmations. Do not add
    them to the session: they must come after the lock of the package.
    """
    _check_code(mode, _MODES)
    package = _require(db, ApplicationPackage, package_id, lock=True)
    if not can_transition_application(package.status, "approved"):
        live_id = _live_submission_id(db, package_id)
        error = (SubmissionExists(live_id) if live_id
                 else InvalidState(f"Package in status {package.status} cannot be sent"))
        raise _reject(db, error)
    copies = db.query(PackageSnapshot.id, PackageSnapshot.sha256).filter(
        PackageSnapshot.package_id == package_id).order_by(PackageSnapshot.version.desc()).all()
    snapshot = next((copy for copy in copies if copy.id == snapshot_id), None)
    if snapshot is None:
        raise _reject(db, NotFound("PackageSnapshot does not exist"))
    if snapshot is not copies[0]:
        raise _reject(db, InvalidState("A newer copy of the package exists"))
    submission = Submission(
        package_id=package_id, snapshot_id=snapshot_id, snapshot_sha256=snapshot.sha256,
        mode=mode, approved_at=(now or utcnow()) if mode == "approval" else None,
        status="queued")
    db.add_all([submission, *rows])
    try:
        db.flush()
        package.status = "approved"
        _set_reason(package, None)
        db.commit()
    except IntegrityError:   # another caller queued the package first
        db.rollback()
        live_id = _live_submission_id(db, package_id)
        if live_id is None:
            raise
        raise SubmissionExists(live_id) from None
    logger.info("submission %s queued", submission.id)
    return submission


def cancel_submission(db, submission_id, *, reason_code="removed_from_queue",
                      now=None) -> Submission:
    """Remove a queued Submission from the queue."""
    if not cancel_queued(db, [submission_id], reason_code=reason_code, now=now):
        _require(db, Submission, submission_id)
        raise _reject(db, InvalidState("Only a queued Submission can be removed"))
    return get_submission(db, submission_id)


def cancel_queued(db, submission_ids, *, reason_code, now=None, commit=True) -> list:
    """Cancel the queued ones of these Submissions. A running Submission finishes.

    Returns the ids of the cancelled ones. All changes are one transaction, together with the
    changes that the caller has in the session, for example a removed answer.
    With `commit=False` the caller commits.
    """
    _check_code(reason_code, REASON_CODES)
    db.flush()
    rows = (db.query(Submission)
            .filter(Submission.id.in_(list(submission_ids)), Submission.status == "queued")
            .order_by(Submission.id)   # one order of the locks for all callers
            .with_for_update(key_share=True).populate_existing().all())
    for submission in rows:
        _change(db, submission, "cancelled", reason_code, None, now)
    cancelled = [submission.id for submission in rows]
    if commit:
        db.commit()
        logger.info("submissions cancelled: %s", cancelled)
    else:
        db.flush()
    return cancelled


def _stamp_times(submission: Submission, status: str, now: datetime) -> None:
    if status == "running":
        submission.started_at = submission.started_at or now
    elif status == "clicking":
        submission.clicked_at = now
    elif submission.status == "unconfirmed":   # the actual result from the Job Seeker (AC-21)
        submission.resolved_at = now
    else:
        submission.finished_at = now


def _change(db, submission, status, reason_code, reason_detail, now) -> None:
    """The next state of a locked Submission. A result also changes the package."""
    _stamp_times(submission, status, now or utcnow())
    submission.status = status
    _set_reason(submission, reason_code, reason_detail)
    if status not in _UNFINISHED_STATUSES:
        _apply_result(db, submission)


def advance_submission(db, submission_id, status, *, reason_code=None, reason_detail=None,
                       confirmation_text=None, now=None) -> Submission:
    """Save the next state. A result also changes the package and, if confirmed, the tracker."""
    _check_code(reason_code, REASON_CODES if status in _REASON_IS_NECESSARY
                else (None, *REASON_CODES))
    submission = _require(db, Submission, submission_id, lock=True)
    if not can_transition_submission(submission.status, status):
        raise _reject(db, InvalidState(
            f"Submission cannot go from {submission.status} to {status}"))
    if confirmation_text is not None:
        submission.confirmation_text = confirmation_text
    _change(db, submission, status, reason_code, reason_detail, now)
    if status == "confirmed":
        db.flush()
        create_tracker_row(db, submission.package_id)   # commits all the changes together
    else:
        db.commit()
    logger.info("submission %s is %s", submission.id, status)
    return submission


def _apply_result(db, submission: Submission) -> None:
    package = _require(db, ApplicationPackage, submission.package_id, lock=True)
    status = application_status_after(submission.status, submission.reason_code)
    if not can_transition_application(package.status, status):
        raise _reject(db, InvalidState(f"Package cannot go from {package.status} to {status}"))
    package.status = status
    _set_reason(package, submission.reason_code, submission.reason_detail)
    if status == "submitted":
        package.submitted_at = submission.finished_at
        package.submitted_via = submission.mode


def submission_records(db, mode) -> list[SubmissionRecord]:
    """The finished Submissions of a mode, for the Trial Run and the failure series."""
    rows = db.query(Submission.status, Submission.finished_at, Submission.marked_error_at).filter(
        Submission.mode == mode, Submission.finished_at.isnot(None)).all()
    return [SubmissionRecord(mode, row.status, _utc(row.finished_at),
                             _utc(row.marked_error_at) if row.marked_error_at else None)
            for row in rows]


# ── Manual sending and the tracker row ───────────────────────────────────────

def mark_submitted_manually(db, package_id, *, submitted_at=None, now=None) -> ApplicationPackage:
    """The Job Seeker sent the application after a Handoff (AC-26)."""
    now = now or utcnow()
    if submitted_at and _utc(submitted_at) > _utc(now):
        raise ValueError("The time of the application is in the future")
    package = _require(db, ApplicationPackage, package_id, lock=True)
    if package.status != "handoff":
        raise _reject(db, InvalidState("Only a Handoff can be marked as sent"))
    package.status = "submitted"
    _set_reason(package, None)
    package.submitted_via = "manual"
    package.submitted_at = submitted_at or now
    db.flush()
    create_tracker_row(db, package_id)
    logger.info("package %s sent manually", package_id)
    return package


def create_tracker_row(db, package_id) -> Application | None:
    """The only place that makes the `applications` row of a sent package.

    A second call returns the same row. None: the job is deleted, and a row must have a job.
    """
    package = _require(db, ApplicationPackage, package_id, lock=True)
    if package.status != "submitted":
        raise _reject(db, InvalidState("Only a sent package gets a tracker row"))
    row = None
    job = None
    if package.job_id:   # the lock stops a second row for the job, because no index does
        job = db.query(Job).filter(Job.id == package.job_id).with_for_update(key_share=True).first()
    if job:
        row = db.query(Application).filter(Application.job_id == package.job_id).first()
        if row is None:
            sent_at = package.submitted_at
            row = Application(
                job_id=package.job_id, status="applied", applied_at=sent_at,
                status_transitions=[{"from": None, "to": "applied",
                                     "at": _utc(sent_at).isoformat(), "source": "apply"}])
            db.add(row)
            job.status = "applied"   # as in the other places that make this row
            db.flush()
        package.application_id = row.id
    db.commit()
    return row


# ── The same role (AC-23) ────────────────────────────────────────────────────

def _sent_packages(db, since: datetime, excluded_id):
    """(package, time) of each sent or unconfirmed package since `since`, and of the queue."""
    columns = (ApplicationPackage.id, ApplicationPackage.job_id, ApplicationPackage.application_id,
               ApplicationPackage.company, ApplicationPackage.title)
    sent = db.query(*columns, ApplicationPackage.submitted_at.label("sent_at")).filter(
        ApplicationPackage.status == "submitted", ApplicationPackage.submitted_at >= since)
    unconfirmed = (
        db.query(*columns, Submission.finished_at.label("sent_at"))
        .join(Submission, Submission.package_id == ApplicationPackage.id)
        .filter(ApplicationPackage.status == "unconfirmed", Submission.status == "unconfirmed",
                Submission.finished_at >= since))
    queued = db.query(*columns, null().label("sent_at")).filter(
        ApplicationPackage.status == "approved")
    return [row for query in (sent, unconfirmed, queued)
            for row in query.filter(ApplicationPackage.id != excluded_id).all()]


def find_same_role(db, package_id, *, now=None) -> list[RoleMatch]:
    """Earlier applications for a similar title at the same or a similar company.

    A tracker row of the same job is not here: that is `apply.already_applied`.
    """
    package = _require(db, ApplicationPackage, package_id)
    since = _utc(now or utcnow()) - SAME_ROLE_WINDOW

    def same_role(company, title):
        return bool(match_company(package.company, company)) and similar_titles(package.title, title)

    packages = [p for p in _sent_packages(db, since, package.id) if same_role(p.company, p.title)]
    matches = [RoleMatch(p.id, p.application_id, p.title, p.sent_at and _utc(p.sent_at))
               for p in packages]
    listed_jobs = {p.job_id for p in packages}
    rows = (db.query(Application.id, Application.job_id, Application.applied_at,
                     Job.company, Job.title)
            .join(Job, Job.id == Application.job_id)
            .filter(Application.applied_at >= since).all())
    matches += [RoleMatch(None, row.id, row.title, _utc(row.applied_at)) for row in rows
                if row.job_id not in listed_jobs and row.job_id != package.job_id
                and same_role(row.company, row.title)]
    return matches
