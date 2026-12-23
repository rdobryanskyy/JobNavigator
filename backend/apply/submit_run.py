"""The send of one Submission by the worker (ADR-0002, sad.md Critical flows 1 and 2).

Each row runs in the account of its owner. The attempt number is in the database before the form
opens, and `clicking` before the click. After the click there is no retry. No transaction stays
open during a network or browser call. Logs have ids and codes only.
"""
import asyncio
import logging
import socket

from sqlalchemy import select, update

from backend.accounts.context import unscoped, use_account
from backend.apply import browser, repo, repo_settings, sending, snapshots
from backend.apply.adapters.base import AdapterError
from backend.apply.domain.companies import match_company
from backend.apply.domain.conditions import three_failures_in_a_row
from backend.apply.domain.shapes import DOCUMENT_COLUMNS
from backend.apply.domain.text import normalize_text
from backend.apply.domain.timing import (
    _utc,
    approval_expired,
    berlin_day_bounds,
    next_submission_not_before,
)
from backend.models import db as models
from backend.scraper._shared.url_safety import UnsafeURLError, assert_public_http_url_async

logger = logging.getLogger("jobnavigator.apply.submit_run")

MAX_ATTEMPTS = 2   # one retry before the click (AC-30)
_CONTENT = ("answers", "consents", "job_text", "form_url", "cv_pdf", "cover_letter_pdf")
# An adapter gives these codes only while it knows that the employer got nothing: it did not click
# yet, or the form marks a field
_NOTHING_SENT = ("value_rejected", "captcha_required", "login_required", "form_structure_unknown")


def url_reason(error: UnsafeURLError) -> str:
    """A DNS error can go away the next time. A URL that is not public cannot."""
    no_dns = isinstance(error.__cause__, socket.gaierror)
    return "technical_failure" if no_dns else "channel_unsupported"


class _Cancel(Exception):
    """A check refuses the Submission before the click."""

    def __init__(self, reason_code: str):
        super().__init__(reason_code)
        self.reason_code = reason_code


class Sender:
    """The queue of Submissions for one worker.

    `await read_vacancy(form_url)` gives the vacancy now: ("open", text), ("closed", None) or
    ("unknown", None). No source of this text exists yet (T16 makes `job_text` from it). Without
    it no Submission starts, and the queue stays as it is.
    """

    def __init__(self, lock, *, clock, get_adapter, read_vacancy, job_timeout, supervise):
        self._lock = lock
        self._clock = clock
        self._get_adapter = get_adapter
        self._read_vacancy = read_vacancy
        self._job_timeout = job_timeout
        self._supervise = supervise

    async def run_next(self, stop) -> None:
        """One Submission at most. First the one that a stopped worker did not finish."""
        row = _unfinished()
        if row and row.status == "clicking":   # the click can have occurred (AC-21)
            with use_account(row.account_id):
                self._finish(row.id, "unconfirmed")
            return
        if self._read_vacancy is None:
            return
        if row and self._stopped_meanwhile(row):
            return
        row = row or self._start_next()
        if row:
            submission_id, account_id, _ = row
            with use_account(account_id):
                await self._send(submission_id, stop)

    def _stopped_meanwhile(self, row) -> bool:
        """Cancel the row of a dead worker if the Job Seeker stopped the sending since then.

        A Submission that this worker runs finishes, also after a stop (AC-15, ADR-0002).
        """
        with use_account(row.account_id):
            with models.SessionLocal() as db:
                settings = repo_settings.get_settings(db)
                stopped = settings is not None and settings.sending_stopped_at is not None
            if stopped:
                self._finish(row.id, "cancelled", reason_code="sending_stopped")
        return stopped

    def _start_next(self):
        """(id, account, "running") of the oldest row that can start, or None."""
        now = self._clock()
        with unscoped(), models.SessionLocal() as db:
            state = db.get(models.ApplyWorkerState, 1)
            not_before = next_submission_not_before(state and state.last_submission_finished_at)
            if not_before and _utc(now) < not_before:
                return None
            queued = db.execute(
                select(models.Submission.id, models.Submission.account_id, models.Submission.mode)
                .where(models.Submission.status == "queued")
                .order_by(models.Submission.created_at, models.Submission.id)).all()
        for submission_id, account_id, mode in queued:
            with use_account(account_id), models.SessionLocal() as db:
                if mode == "unattended":   # the worker can have died after the third result
                    _stop_after_three_failures(db, now)
                if sending.start_submission(db, submission_id, now=now):
                    return submission_id, account_id, "running"
        return None

    async def _send(self, submission_id, stop) -> None:
        """Try until there is a result. A lost lock or a stop of the worker leaves the row."""
        while not stop.is_set() and self._lock.check():
            status = _next_attempt(submission_id)
            if status == "spent":
                self._finish(submission_id, "failed", reason_code="technical_failure")
                return
            if status != "running":   # for example, the Job Seeker removed it
                return
            job = asyncio.create_task(self._attempt(submission_id))
            if not await self._supervise(job, stop) or not self._lock.check():
                return
            result = job.result()
            if result:
                self._finish(submission_id, **result)
                return

    async def _attempt(self, submission_id) -> dict | None:
        """The result of one try, as arguments of `_finish`. None: no result."""
        try:
            async with asyncio.timeout(self._job_timeout):
                return await self._steps(submission_id)
        except _Cancel as refusal:
            return {"status": "cancelled", "reason_code": refusal.reason_code}
        except UnsafeURLError as error:
            reason = url_reason(error)
        except AdapterError as error:
            reason = error.reason_code
        except Exception as error:
            logger.warning("submission %s: error %s", submission_id, type(error).__name__)
            reason = "technical_failure"
        return _after_error(submission_id, reason)

    async def _steps(self, submission_id) -> dict | None:
        """Checks, the vacancy and the form now, fill, `clicking`, one click, the confirmation."""
        package_id, ats, content = self._load(submission_id)
        url = content["form_url"]
        await assert_public_http_url_async(url)
        state, vacancy = await self._read_vacancy(url)
        if state == "closed":
            raise _Cancel("vacancy_closed")
        adapter = self._get_adapter(ats)
        form = await adapter.read_form(url)
        if state != "open":
            raise AdapterError("technical_failure", "the state of the vacancy is not known")
        if (normalize_text(vacancy) != content["job_text"]
                or _form_of(form["questions"], form["consents"])
                != _form_of(content["answers"], content["consents"])):
            raise _Cancel("content_changed")

        async def send(page):
            try:
                response = await browser.open_page(page, url)
            except browser.OriginChanged as error:   # the copy goes to its own host only
                raise AdapterError("channel_unsupported", str(error)) from None
            if response and (response.status == 429 or response.status >= 500):
                raise AdapterError("technical_failure", f"HTTP {response.status}")
            await adapter.fill(page, _fill_content(content))
            if not self._save_clicking(submission_id, package_id):
                return None
            await adapter.submit(page)
            text = await adapter.recognize_confirmation(page)
            if text is None:
                return {"status": "unconfirmed"}
            return {"status": "confirmed", "confirmation_text": text}

        return await browser.run_job(send, timeout=self._job_timeout)

    def _load(self, submission_id) -> tuple:
        """(package id, system, content of the copy) of a Submission that can still go out."""
        with models.SessionLocal() as db:
            submission = repo.get_submission(db, submission_id)
            package = repo.get_package(db, submission.package_id)
            snapshot = (db.get(models.PackageSnapshot, submission.snapshot_id)
                        if submission.snapshot_id else None)
            reason = self._refusal(db, submission, package, snapshot)
            if reason:
                raise _Cancel(reason)
            return package.id, package.ats, {name: getattr(snapshot, name) for name in _CONTENT}

    def _refusal(self, db, submission, package, snapshot) -> str | None:
        """The reason code of a check before the form opens, or None."""
        now = self._clock()
        if submission.mode == "approval" and approval_expired(submission.approved_at, now):
            return "approval_expired"
        reason = _blocklist_reason(db, package.company)
        if reason:
            return reason
        if submission.mode == "unattended":
            settings = repo_settings.get_settings(db)
            if settings is None or settings.unattended_enabled_at is None:
                return "unattended_off"
            if _limit_reached(db, submission.id, settings.daily_limit, now):
                return "daily_limit_reached"
        if (snapshot is None or snapshot.sha256 != submission.snapshot_sha256
                or not snapshots.verify_snapshot(snapshot)):
            return "content_changed"
        return None

    def _save_clicking(self, submission_id, package_id) -> bool:
        """The last checks, then `clicking` through the connection of the lock. False: no click."""
        with models.SessionLocal() as db:
            company = repo.get_package(db, package_id).company
            reason = _blocklist_reason(db, company)
        if reason:
            raise _Cancel(reason)
        if not self._lock.check():
            return False
        saved = self._lock.execute(
            update(models.Submission)
            .where(models.Submission.id == submission_id, models.Submission.status == "running")
            .values(status="clicking", clicked_at=self._clock()))
        return saved.rowcount == 1

    def _finish(self, submission_id, status, *, reason_code=None, confirmation_text=None) -> None:
        """Save the result and the start of the pause together."""
        now = self._clock()
        with models.SessionLocal() as db:
            state = db.get(models.ApplyWorkerState, 1) or models.ApplyWorkerState(id=1)
            state.last_submission_finished_at = now
            db.add(state)
            submission = repo.advance_submission(   # it commits
                db, submission_id, status, reason_code=reason_code,
                confirmation_text=confirmation_text, now=now)
            if submission.mode == "unattended" and status in ("failed", "unconfirmed"):
                _stop_after_three_failures(db, now)


def _unfinished():
    """(id, account, status) of a row that a stopped worker left, or None."""
    submission = models.Submission
    with unscoped(), models.SessionLocal() as db:
        return db.execute(
            select(submission.id, submission.account_id, submission.status)
            .where(submission.status.in_(("running", "clicking")))
            .order_by(submission.created_at, submission.id).limit(1)).first()


def _next_attempt(submission_id) -> str:
    """Save the next try before the form opens. "spent": no try is left. Else the status."""
    with models.SessionLocal() as db:
        submission = repo.get_submission(db, submission_id)
        status = submission.status
        if status == "running":
            if submission.attempt >= MAX_ATTEMPTS:
                return "spent"
            submission.attempt += 1
            db.commit()
        return status


def _after_error(submission_id, reason_code) -> dict | None:
    """The result of a try with an error. None: try again, or the row is not ours."""
    with models.SessionLocal() as db:
        status = repo.get_submission(db, submission_id).status
    logger.info("submission %s: %s at %s", submission_id, reason_code, status)
    if status == "clicking":
        if reason_code in _NOTHING_SENT:
            return {"status": "handoff", "reason_code": reason_code}
        return {"status": "unconfirmed"}
    if status != "running" or reason_code == "technical_failure":
        return None
    return {"status": "handoff", "reason_code": reason_code}


def _blocklist_reason(db, company) -> str | None:
    """This check runs again directly before the click."""
    reason = None
    for entry in repo_settings.list_blocklist(db):
        match = match_company(company, entry.name)
        if match == "exact":
            return "blocklist_match"
        if match and not repo_settings.is_different_company_confirmed(db, entry.id, company):
            reason = "company_similar"
    return reason


def _limit_reached(db, submission_id, limit, now) -> bool:
    """The Unattended Submissions that started on this German day, with any result (AC-13)."""
    submission = models.Submission
    start, end = berlin_day_bounds(now)
    used = db.query(submission.id).filter(
        submission.mode == "unattended", submission.id != submission_id,
        submission.reason_code.is_distinct_from("daily_limit_reached"),   # it did not go out
        submission.started_at >= start, submission.started_at < end).count()
    return used >= limit


def _form_of(questions, consents) -> tuple:
    """What a form asks, without the answers and the layout of the text (AC-05)."""
    return (
        {q["question_id"]: (normalize_text(q["text"]), q["required"],
                            sorted(map(normalize_text, q["options"]))) for q in questions},
        {c["consent_id"]: (normalize_text(c["text"]), c["required"]) for c in consents})


def _fill_content(content) -> dict:
    """The content of the copy in the shape of `Adapter.fill`."""
    asked = {question["question_id"] for question in content["answers"]}
    files = {question_id: content[column] for question_id, column in DOCUMENT_COLUMNS.items()
             if question_id in asked and content[column]}
    return {"questions": content["answers"], "consents": content["consents"], "files": files}


def _stop_after_three_failures(db, now) -> None:
    """Turn off Unattended Mode and cancel its queue (AC-16)."""
    settings = sending._locked_settings(db)
    enabled_at = settings and settings.unattended_enabled_at
    records = repo.submission_records(db, "unattended")
    if not enabled_at or not three_failures_in_a_row(records, _utc(enabled_at)):
        db.rollback()
        return
    repo_settings.save_settings(db, **sending._mode_off(settings, "three_failures"))
    sending._cancel_unattended(db, "unattended_off", now)
    logger.info("unattended mode turned off after three failures")
