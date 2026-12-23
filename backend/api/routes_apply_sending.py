"""automatic-application routes: the queue, the Submissions, the stop of sending and
Unattended Mode.

A human-only route uses `backend.api.apply_guard.require_human` (ADR-0006).
`Stop all` needs no PIN (AC-33).
Contract: docs/features/automatic-application/contracts/openapi.yaml
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import AfterValidator, Field, StrictBool, StrictInt
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from backend.api.apply_common import (
    Cursor, Limit, _Body, _invalid, _iso, _row_id, human_only,
)
from backend.api.apply_views import (
    _newest_snapshot, _questions, _submission, without_private_reasons,
)
from backend.api.errors import APIError
from backend.api.routes_apply_settings import _by_time, _decode_cursor, _encode_cursor
from backend.apply import adapters, repo, repo_settings, sending, submit_run, unattended
from backend.apply.domain.conditions import (
    DAILY_LIMIT_RANGE, DEFAULT_DAILY_LIMIT, DEFAULT_MIN_SCORE, MIN_SCORE_RANGE, trial_run,
)
from backend.apply.domain.states import SUBMISSION_STATUSES
from backend.apply.domain.timing import _utc, next_submission_not_before
from backend.models.db import (
    ApplicationPackage, ApplyWorkerState, PackageSnapshot, Submission, get_db, utcnow,
)

router = APIRouter(prefix="/apply")

_MISSING = ("apply.submission_not_found", "The Submission does not exist.")
# The other codes of `EnableError` are wrong values (422).
# The contract does not list the Master CV code here. It is 409, as in createApplication.
_CONFLICTS = {
    "apply.trial_run_incomplete": "The Trial Run is not complete.",
    "apply.sending_stopped": "Resume sending first.",
    "apply.master_cv_not_confirmed": "Confirm a Master CV.",
}
_WRONG_VALUES = {
    "apply.out_of_range": "The value is out of range.",
    "apply.no_allowed_ats": "Allow one or more recruitment systems.",
    "apply.ats_not_supported": "This system is not supported.",
}

_Systems = Annotated[list[str], AfterValidator(lambda names: list(dict.fromkeys(names)))]


class SubmissionResult(_Body):
    received: StrictBool


class UnattendedEnable(_Body):
    """`enable_unattended` checks the ranges, thus the reply has the limits."""
    allowed_ats: _Systems
    min_score: StrictInt
    daily_limit: StrictInt


class SendLimitsUpdate(_Body):
    # A value can be absent. An explicit null is not valid.
    allowed_ats: _Systems = Field(default=None)
    min_score: StrictInt = Field(default=None)
    daily_limit: StrictInt = Field(default=None)


# ── Submissions (AC-15, AC-20, AC-21, AC-16) ─────────────────────────────────

def _view(db, submission) -> dict:
    return _submission(submission, repo.get_package(db, submission.package_id))


def _require_submission(db, submission_id) -> Submission:
    submission = repo.get_submission(db, _row_id(submission_id, *_MISSING))
    if submission is None:
        raise APIError(404, *_MISSING)
    return submission


def _decide(db, submission_id, action, **values) -> dict:
    """Run a decision of the Job Seeker: 404 for no row, 409 for a wrong state."""
    row_id = _require_submission(db, submission_id).id
    try:
        submission = action(db, row_id, **values)
    except repo.NotFound:
        raise APIError(404, *_MISSING) from None
    except repo.InvalidState:
        status = _require_submission(db, submission_id).status
        raise APIError(409, "apply.invalid_state", "The state does not allow this action.",
                       {"status": status}) from None
    return _view(db, submission)


def _statuses(text: str | None) -> list | None:
    if text is None:
        return None
    found = text.split(",")
    if not set(found) <= set(SUBMISSION_STATUSES):
        raise _invalid("status")
    return found


def _page(query, *, after, before, limit) -> dict:
    """One page, the newest Submission first. A row of `query` is (Submission, package)."""
    if after and before:
        raise _invalid("before")
    (key, parse), row_id = _by_time(Submission), Submission.id
    if before:
        value, last_id = _decode_cursor(before, parse, "before")
        query = (query.filter(or_(key > value, and_(key == value, row_id > last_id)))
                 .order_by(key, row_id))
    else:
        if after:
            value, last_id = _decode_cursor(after, parse, "after")
            query = query.filter(or_(key < value, and_(key == value, row_id < last_id)))
        query = query.order_by(key.desc(), row_id.desc())
    rows = query.limit(limit + 1).all()
    more, rows = len(rows) > limit, rows[:limit]
    rows = rows[::-1] if before else rows
    has_next = bool(before) or more
    last = rows[-1][0] if has_next and rows else None
    return {"items": [_submission(*row) for row in rows], "has_next": has_next,
            "has_prev": more if before else bool(after),
            "next_cursor": _encode_cursor(last.id, last.created_at) if last else None}


def _with_package(db):
    return db.query(Submission, ApplicationPackage).join(
        ApplicationPackage, ApplicationPackage.id == Submission.package_id)


@router.get("/submissions", tags=["submissions"])
def list_submissions(request: Request, status: str | None = None, after: Cursor = None,
                     before: Cursor = None, limit: Limit = 20, db: Session = Depends(get_db)):
    """The queue and the history. It has no content, thus it needs no PIN."""
    query = _with_package(db)
    if (statuses := _statuses(status)) is not None:
        query = query.filter(Submission.status.in_(statuses))
    page = _page(query, after=after, before=before, limit=limit)
    return {**page, "items": without_private_reasons(page["items"], request, db)}


def _content(db, submission) -> dict | None:
    """What the copy of this Submission holds. None: the copies are deleted (AC-31)."""
    if submission.snapshot_id is None:
        return None
    copy = db.query(PackageSnapshot).filter(PackageSnapshot.id == submission.snapshot_id).one()
    return {"snapshot": _newest_snapshot(db, PackageSnapshot.id == copy.id),
            "form_url": copy.form_url, "questions": _questions(copy.answers),
            "consents": copy.consents, "facts": copy.facts}


@router.get("/submissions/{submission_id}", tags=["submissions"], dependencies=human_only)
def get_submission(submission_id: str, db: Session = Depends(get_db)):
    """The exact record of what goes out or went out."""
    submission = _require_submission(db, submission_id)
    return {**_view(db, submission), "reason_detail": submission.reason_detail,
            "confirmation_text": submission.confirmation_text,
            "content": _content(db, submission)}


@router.post("/submissions/{submission_id}/cancel", tags=["submissions"],
             dependencies=human_only)
def cancel_submission(submission_id: str, db: Session = Depends(get_db)):
    """Remove a queued Submission. The Application is `ready` again."""
    return _decide(db, submission_id, sending.remove_from_queue)


@router.post("/submissions/{submission_id}/result", tags=["submissions"],
             dependencies=human_only)
def resolve_submission(submission_id: str, body: SubmissionResult,
                       db: Session = Depends(get_db)):
    """Give the actual result of an unconfirmed Submission."""
    return _decide(db, submission_id, sending.resolve_result, received=body.received)


@router.post("/submissions/{submission_id}/error-mark", tags=["submissions"],
             dependencies=human_only)
def mark_submission_error(submission_id: str, db: Session = Depends(get_db)):
    """Mark a Submission as wrong. Unattended Mode goes off and a new Trial Run starts."""
    return _decide(db, submission_id, sending.mark_error)


# ── Sending control (AC-15) ──────────────────────────────────────────────────

def _sending_state(request: Request, db) -> dict:
    settings = repo_settings.get_settings(db)
    worker = db.get(ApplyWorkerState, 1)   # one row for the install
    running = _with_package(db).filter(
        Submission.status.in_(("running", "clicking"))).first()
    return {
        "stopped_at": _iso(settings and settings.sending_stopped_at),
        "unattended_enabled": bool(settings and settings.unattended_enabled_at),
        "queued_count": db.query(Submission.id).filter(Submission.status == "queued").count(),
        "running": without_private_reasons(
            [_submission(*running)], request, db)[0] if running else None,
        "worker_last_seen_at": _iso(worker and worker.last_seen_at),
        "next_submission_not_before": _iso(
            worker and next_submission_not_before(worker.last_submission_finished_at))}


@router.get("/sending", tags=["sending"])
def get_sending(request: Request, db: Session = Depends(get_db)):
    """The stop, the running Submission, the queue and the activity of the worker."""
    return _sending_state(request, db)


@router.post("/sending/stop", tags=["sending"])
def stop_sending(request: Request, db: Session = Depends(get_db)):
    """Start no new Submission of this account. It needs no PIN."""
    sending.stop_sending(db)
    return _sending_state(request, db)


@router.post("/sending/resume", tags=["sending"], dependencies=human_only)
def resume_sending(request: Request, db: Session = Depends(get_db)):
    """Let the approved Submissions continue. Unattended Mode stays off."""
    sending.resume_sending(db)
    return _sending_state(request, db)


# ── Unattended Mode (AC-12, AC-25, AC-38) ────────────────────────────────────

def _unattended_state(db) -> dict:
    settings = repo_settings.get_settings(db)
    since = settings and settings.trial_run_since
    run = trial_run(repo.submission_records(db, "approval"), since and _utc(since))
    return {
        "enabled_at": _iso(settings and settings.unattended_enabled_at),
        "off_reason": settings.unattended_off_reason if settings else None,
        "min_score": settings.min_score if settings else DEFAULT_MIN_SCORE,
        "daily_limit": settings.daily_limit if settings else DEFAULT_DAILY_LIMIT,
        "used_today": submit_run.unattended_used(db, utcnow()),
        "allowed_ats": list(settings.allowed_ats) if settings else [],
        "supported_ats": sorted(adapters.CONFIRMED_SYSTEMS),
        "trial_run": {"confirmed": run.confirmed, "required": run.required,
                      "remaining": run.remaining, "since": _iso(run.since)}}


def _refused(error: unattended.EnableError) -> APIError:
    status = 409 if error.code in _CONFLICTS else 422
    message = {**_CONFLICTS, **_WRONG_VALUES}[error.code]
    return APIError(status, error.code, message, error.details or None)


def _check_update(changes: dict, mode_on: bool) -> None:
    """The rules of `enable_unattended` for the given values only."""
    systems = changes.get("allowed_ats")
    if systems == [] and mode_on:
        raise unattended.EnableError("apply.no_allowed_ats")
    unsupported = sorted(set(systems or ()) - set(adapters.CONFIRMED_SYSTEMS))
    if unsupported:
        raise unattended.EnableError("apply.ats_not_supported", {"ats": unsupported})
    for field, (minimum, maximum) in (
            ("min_score", MIN_SCORE_RANGE), ("daily_limit", DAILY_LIMIT_RANGE)):
        if field in changes and not minimum <= changes[field] <= maximum:
            raise unattended.EnableError("apply.out_of_range", {
                "field": field, "minimum": minimum, "maximum": maximum})


@router.get("/unattended", tags=["unattended"])
def get_unattended(db: Session = Depends(get_db)):
    """The mode, the Send Limits and the Trial Run."""
    return _unattended_state(db)


@router.put("/unattended", tags=["unattended"], dependencies=human_only)
def enable_unattended(body: UnattendedEnable, db: Session = Depends(get_db)):
    """Turn the mode on. A mode that is on only gets the new limits."""
    try:
        unattended.enable_unattended(db, **body.model_dump())
    except unattended.EnableError as error:
        raise _refused(error) from None
    return _unattended_state(db)


@router.patch("/unattended", tags=["unattended"], dependencies=human_only)
def update_send_limits(body: SendLimitsUpdate, db: Session = Depends(get_db)):
    """Change the Send Limits or the allowed systems. It does not turn the mode on."""
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise _invalid(None)
    settings = sending._locked_settings(db)   # an enable or a stop waits
    try:
        _check_update(changes, bool(settings and settings.unattended_enabled_at))
    except unattended.EnableError as error:
        db.rollback()
        raise _refused(error) from None
    repo_settings.save_settings(db, **changes)
    db.commit()
    return _unattended_state(db)


@router.delete("/unattended", tags=["unattended"], dependencies=human_only)
def disable_unattended(db: Session = Depends(get_db)):
    """Turn off only Unattended Mode. The approved Submissions continue."""
    sending.disable_unattended(db)
    return _unattended_state(db)
