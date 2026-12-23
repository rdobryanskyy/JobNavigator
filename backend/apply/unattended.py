"""Unattended Mode: turn it on, select new vacancies and queue them (SAD §6 Flow 6, 7).

The backend runs this, because a preparation needs the local AI. The worker sends the queue and
checks the mode, the daily limit and the failure series again before each start.
Logs have ids and codes only.
"""
import logging
from datetime import timedelta

from sqlalchemy import func, or_

from backend.accounts.context import unscoped, use_account
from backend.apply import (
    adapters, approval, notifications, preparation, repo, repo_settings, sending, sources,
    submit_run, vacancy,
)
from backend.apply.domain.companies import match_company
from backend.apply.domain.conditions import (
    DAILY_LIMIT_RANGE, DEFAULT_DAILY_LIMIT, DEFAULT_MIN_SCORE, MIN_SCORE_RANGE, UnattendedCheck,
    trial_run, unmet_conditions,
)
from backend.apply.domain.consents import is_data_processing_consent
from backend.apply.domain.shapes import DOCUMENT_COLUMNS
from backend.apply.domain.text import normalize_text
from backend.apply.domain.timing import _utc, answer_expires_at
from backend.apply.preparation_draft import draft_status
from backend.models import db as models

logger = logging.getLogger("jobnavigator.apply.unattended")

# A vacancy that gets no package is tried again later: the site can be down for a short time
FIRST_RETRY = timedelta(hours=1)
LAST_RETRY = timedelta(hours=24)
_WAITING = ("ready", "needs_input")
_IN_PREPARATION = ("preparing", "paused")
_OUT_OF_FEED = ("skip", "ignored", "applied", "duplicate")
# These conditions decide the state of the Application, thus their reason goes first
_FIRST = ("blocklist_match", "vacancy_closed")
# Findings without a reason code in the contract. The Job Seeker sees the text.
_DETAILS = {
    "apply.current_employer_missing":
        "Give your current employer, or confirm that you have none.",
    "apply.already_applied": "You have an application for this vacancy.",
}
_NOT_CHECKED = "The system could not read the vacancy. It tries again."
_retries: dict = {}   # job id -> (time of the next try, delay after it)


class EnableError(Exception):
    """The mode stays off. The codes are those of `enableUnattended`."""

    def __init__(self, code: str, details: dict | None = None):
        super().__init__(code)
        self.code = code
        self.details = details or {}


# ── Turn on (AC-12, AC-25) ───────────────────────────────────────────────────

def _require_trial_run(db, settings) -> None:
    since = settings and settings.trial_run_since
    result = trial_run(repo.submission_records(db, "approval"), since and _utc(since))
    if result.remaining:
        raise EnableError("apply.trial_run_incomplete", {
            "confirmed": result.confirmed, "required": result.required,
            "remaining": result.remaining})


def _require_values(allowed_ats, min_score, daily_limit) -> None:
    if not allowed_ats:
        raise EnableError("apply.no_allowed_ats")
    unsupported = sorted(set(allowed_ats) - set(adapters.CONFIRMED_SYSTEMS))
    if unsupported:
        raise EnableError("apply.ats_not_supported", {"ats": unsupported})
    for field, value, (minimum, maximum) in (
            ("min_score", min_score, MIN_SCORE_RANGE),
            ("daily_limit", daily_limit, DAILY_LIMIT_RANGE)):
        if not minimum <= value <= maximum:
            raise EnableError("apply.out_of_range", {
                "field": field, "minimum": minimum, "maximum": maximum})


def enable_unattended(db, *, allowed_ats, min_score=DEFAULT_MIN_SCORE,
                      daily_limit=DEFAULT_DAILY_LIMIT, now=None):
    """The settings with the mode on. A mode that is on keeps the time of its start.

    EnableError: nothing is saved.
    """
    try:
        settings = sending._locked_settings(db)
        _require_trial_run(db, settings)
        if settings is not None and settings.sending_stopped_at is not None:
            raise EnableError("apply.sending_stopped")
        _require_values(allowed_ats, min_score, daily_limit)
        if sources.master_cv(db) is None:
            raise EnableError("apply.master_cv_not_confirmed")
        enabled_at = settings and settings.unattended_enabled_at
        settings = repo_settings.save_settings(
            db, allowed_ats=list(allowed_ats), min_score=min_score, daily_limit=daily_limit,
            unattended_enabled_at=enabled_at or now or models.utcnow(),
            unattended_off_reason=None)
        if not enabled_at:
            db.add(notifications.mode_row("on"))
        db.commit()
    except Exception:
        db.rollback()
        raise
    logger.info("unattended mode is on")
    return settings


# ── What the mode can take ───────────────────────────────────────────────────

def _score():
    return models.Job.best_cv_score - func.coalesce(models.Job.signal_penalty, 0)


def _in_feed(settings) -> tuple:
    """A vacancy that the mode found after its start and that is still in the feed (AC-29)."""
    job = models.Job
    return (job.discovered_at >= settings.unattended_enabled_at, job.duplicate_of.is_(None),
            job.status.notin_(_OUT_OF_FEED))


def _waiting_ids(db, settings) -> list:
    """The unattended Applications that can still go out, the highest score first."""
    package, submission = models.ApplicationPackage, models.Submission
    # A Submission that the Job Seeker decided about, or that could reach the employer
    held = db.query(submission.package_id).filter(or_(
        submission.mode != "unattended", submission.status != "cancelled",
        submission.reason_code == "removed_from_queue"))
    rows = (db.query(package.id).join(models.Job, models.Job.id == package.job_id)
            .filter(package.origin == "unattended", package.status.in_(_WAITING),
                    package.id.notin_(held), *_in_feed(settings))
            .order_by(_score().desc(), package.created_at))
    return [row.id for row in rows]


def _used_today(db, now) -> int:
    """The started Submissions of this German day, and those that wait in the queue."""
    queued = db.query(models.Submission.id).filter(
        models.Submission.mode == "unattended", models.Submission.status == "queued").count()
    return submit_run.unattended_used(db, now) + queued


# ── Check one Application (AC-13, AC-14) ─────────────────────────────────────

def _questions(content, snapshot) -> list:
    """The questions that need an answer. The PDF of the copy answers an upload question."""
    def has_pdf(question):
        column = DOCUMENT_COLUMNS.get(question["question_id"])
        return bool(column and snapshot and getattr(snapshot, column))

    return [question for question in content.answers if not has_pdf(question)]


def _check(db, package, snapshot, settings, codes, state, text, now) -> UnattendedCheck:
    content = snapshot or package
    job = db.query(models.Job).filter(models.Job.id == package.job_id).one()
    form = sources.EmployerForm(
        package.form_url, package.form_source, package.company_id, package.company)
    changed = (state == "open" and snapshot is not None
               and normalize_text(text) != snapshot.job_text)
    score = None if job.best_cv_score is None else job.best_cv_score - (job.signal_penalty or 0)
    return UnattendedCheck(
        unattended_enabled=True, used_today=_used_today(db, now),
        daily_limit=settings.daily_limit, score=score, min_score=settings.min_score,
        open_items=package.open_items, questions=_questions(content, snapshot),
        answers_valid_until={
            str(row.id): answer_expires_at(row.kind, row.confirmed_at)
            for row in repo_settings.list_answers(db)},
        now=_utc(now), facts=content.facts,
        vacancy_closed="apply.vacancy_closed" in codes or state == "closed",
        content_changed="apply.snapshot_outdated" in codes or changed,
        company=package.company, blocklist_match="apply.blocklist_match" in codes,
        company_similar="apply.company_similar" in codes,
        role_similar="apply.role_similar" in codes,
        ats=package.ats, allowed_ats=settings.allowed_ats, consents=content.consents,
        data_processing_consent_ids={
            c["consent_id"] for c in content.consents if is_data_processing_consent(c["text"])},
        source_trusted=sources.check_source(db, job, form).trusted)


def _save_reason(db, package, code, reasons) -> None:
    """The Application waits for Approval, or it is closed."""
    detail = None
    if code == "vacancy_closed":
        package.status = "closed"
    elif code == "blocklist_match":
        detail = ", ".join(entry["name"] for reason in reasons
                           if reason.code == "apply.blocklist_match"
                           for entry in reason.details["entries"])
    elif package.status == "needs_input":   # the draft names what the Job Seeker must do
        _status, of_draft, of_draft_detail = draft_status(package.open_items, package.consents)
        if of_draft:
            code, detail = of_draft, of_draft_detail
        elif package.reason_code == "answer_removed":
            code, detail = package.reason_code, package.reason_detail
    repo._set_reason(package, code, detail)
    db.commit()
    logger.info("package %s waits, %s", package.id, code)


def _save_detail(db, package, reasons) -> None:
    """It waits for a cause that has no reason code. An older reason is not true now."""
    texts = [_DETAILS[reason.code] for reason in reasons if reason.code in _DETAILS]
    repo._set_reason(package, None, " ".join(texts) or _NOT_CHECKED)
    db.commit()
    logger.info("package %s waits, %s", package.id,
                ", ".join(reason.code for reason in reasons) or "vacancy not read")


def _decide(db, package_id, closed, state, text, now) -> None:
    """All checks again with the account lock, thus a change during the requests wins."""
    settings = sending._locked_settings(db)
    if (settings is None or settings.unattended_enabled_at is None
            or settings.sending_stopped_at is not None):
        db.rollback()
        return
    package = repo._require(db, models.ApplicationPackage, package_id, lock=True)
    if package.status not in _WAITING or package.origin != "unattended":
        db.rollback()
        return
    found = approval._findings(db, package_id, closed, now)
    snapshot = (db.get(models.PackageSnapshot, found.snapshot_id)
                if found.snapshot_id else None)
    codes = {reason.code for reason in found.reasons}
    unmet = unmet_conditions(
        _check(db, package, snapshot, settings, codes, state, text, now))
    if unmet:
        code = sorted(unmet, key=lambda c: (c not in _FIRST, c == "daily_limit_reached"))[0]
        _save_reason(db, package, code, found.reasons)
    elif found.reasons or state != "open" or package.status != "ready":
        _save_detail(db, package, found.reasons)
    else:
        repo.enqueue_submission(db, package_id, found.snapshot_id, mode="unattended", now=now)


async def _consider(db, package_id, read_vacancy, check_link, now) -> None:
    package = repo._require(db, models.ApplicationPackage, package_id)
    url = package.form_url if package.status == "ready" else None
    closed = await approval._vacancy_closed(db, package_id, check_link)   # it commits
    state, text = "unknown", None
    if url and not closed:
        state, text = await read_vacancy(url)
    try:
        _decide(db, package_id, closed, state, text, now)
    except Exception:
        db.rollback()
        raise


# ── Select new vacancies (AC-29) ─────────────────────────────────────────────

def _candidates(db, settings) -> list:
    """New vacancies without an Application, the highest score first."""
    job, package, tracked = models.Job, models.ApplicationPackage, models.Application
    return (db.query(job.id, job.source, job.url, job.apply_url, job.company)
            .filter(*_in_feed(settings), _score() >= settings.min_score,
                    job.id.notin_(db.query(package.job_id).filter(package.job_id.isnot(None))),
                    job.id.notin_(db.query(tracked.job_id).filter(tracked.job_id.isnot(None))))
            .order_by(_score().desc(), job.discovered_at).all())


def _free_places(db, settings, now) -> int:
    """How many preparations can still lead to a Submission today."""
    package = models.ApplicationPackage
    in_work = db.query(package.id).filter(
        package.origin == "unattended", package.status.in_(_IN_PREPARATION)).count()
    return settings.daily_limit - _used_today(db, now) - in_work


def _retry_later(job_id, now) -> None:
    """Each try without a package doubles the delay, thus no vacancy fills each run."""
    _next_try, delay = _retries.get(job_id, (now, FIRST_RETRY))
    _retries[job_id] = (now + delay, min(delay * 2, LAST_RETRY))


async def _request(db, job, now) -> bool:
    """True if the vacancy has an Employer Form and its preparation is requested."""
    try:
        form = await sources.employer_form(db, job)
        if form.form_url:
            await preparation.request_preparation(db, job.id, origin="unattended")
            return True
    except Exception as error:   # for example, the site of the form does not answer
        db.rollback()
        logger.warning("job %s: no preparation, %s", job.id, type(error).__name__)
    _retry_later(job.id, now)
    return False


async def _select(db, settings, now) -> None:
    free = _free_places(db, settings, now)
    if free <= 0 or sources.master_cv(db) is None:
        return
    blocked = [entry.name for entry in repo_settings.list_blocklist(db)]
    jobs = [job for job in _candidates(db, settings)
            if (job.id not in _retries or _retries[job.id][0] <= now)
            and not any(match_company(name, job.company) == "exact" for name in blocked)]
    db.commit()   # no open transaction during the requests to the sites
    for job in jobs:
        if free <= 0:
            return
        free -= await _request(db, job, now)


# ── All accounts ─────────────────────────────────────────────────────────────

def _accounts() -> list:
    """The accounts with the mode on."""
    settings = models.ApplySettings
    with unscoped(), models.SessionLocal() as db:
        rows = db.query(settings.account_id).filter(
            settings.unattended_enabled_at.isnot(None)).all()
    return [row.account_id for row in rows]


async def _run_account(db, read_vacancy, check_link, now) -> None:
    submit_run.stop_after_three_failures(db, now)   # the worker can have died before this
    settings = repo_settings.get_settings(db)
    if settings is None or settings.unattended_enabled_at is None:
        return
    for package_id in _waiting_ids(db, settings):
        try:
            await _consider(db, package_id, read_vacancy, check_link, now)
        except Exception as error:   # one package must not stop the others
            db.rollback()
            logger.warning("package %s: check error %s", package_id, type(error).__name__)
    settings = repo_settings.get_settings(db)   # it can change during the checks
    if settings is not None and settings.unattended_enabled_at is not None:
        await _select(db, settings, now)


async def run_unattended(*, read_vacancy=None, render=None, check_link=None, now=None) -> None:
    """The one call of the scheduler, for all accounts.

    It finishes the preparations, queues what meets AC-13 and requests new preparations.
    """
    await preparation.continue_waiting(read_vacancy=read_vacancy, render=render)
    for account_id in _accounts():
        try:
            with use_account(account_id), models.SessionLocal() as db:
                await _run_account(
                    db, read_vacancy or vacancy.read_vacancy, check_link, now or models.utcnow())
        except Exception as error:   # one account must not stop the others
            logger.warning("account %s: unattended error %s", account_id, type(error).__name__)
