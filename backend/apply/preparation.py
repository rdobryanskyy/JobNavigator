"""The preparation of an Application, from the request to the copy (SAD §6 Flow 1 and Flow 3).

`request_preparation` saves the package and the request to read the form. The worker reads the
form. `continue_preparation` then makes the documents, the answers and the copy, or a Handoff.
The package row holds all the progress, thus a stopped preparation can start again.
No transaction stays open during a model, network or render call. The order of the locks is:
account, Submissions, package, job. Logs have ids and codes only.
"""
import logging
from types import SimpleNamespace

from backend.accounts.context import unscoped, use_account
from backend.analyzer import llm_client
from backend.analyzer.model_json import ModelReplyError
from backend.apply import documents, repo, repo_settings, snapshots, sources, vacancy
from backend.apply.adapters import get_adapter
from backend.apply.adapters.base import CONFIRMED_SYSTEMS
from backend.apply.domain.companies import company_key
from backend.apply.domain.text import normalize_text
from backend.apply.preparation_claim import claim_package
from backend.apply.preparation_draft import (
    draft_content, draft_status, form_text, open_questions,
)
from backend.models import db as models
from backend.scraper._shared.link_kinds import apply_target

logger = logging.getLogger("jobnavigator.apply.preparation")

MAX_AUTOMATIC_PREPARATIONS = 3   # after `content_changed`; then a Handoff
_VACANCY_TRIES = 2
_AGAIN_STATUSES = ("needs_input", "ready", "handoff", "withdrawn")   # AC-37
_NO_FORM = "The vacancy has no Employer Form that the system can use."
_UNUSABLE_FORM = "The system cannot use this Employer Form."
_NO_TERMS = "The terms of use of this recruitment system are not confirmed."
_NO_VACANCY_TEXT = "The vacancy page could not be read."
_NO_COPY = "The system could not make the PDF files."
_NO_MASTER_CV = "Confirm a Master CV to continue the preparation."


# ── Request (AC-01, AC-37) ───────────────────────────────────────────────────

def _job_values(db, job_id) -> SimpleNamespace:
    """The fields of the vacancy, without a row, so that no transaction stays open."""
    job = db.query(models.Job).filter(models.Job.id == job_id).first() if job_id else None
    if job is None:
        raise repo._reject(db, repo.NotFound("Job does not exist"))
    names = ("id", "source", "url", "apply_url", "company", "title", "description")
    return SimpleNamespace(**{name: getattr(job, name) for name in names})


def _require_master_cv(db) -> None:
    if sources.master_cv(db) is None:
        db.rollback()
        raise documents.NoMasterCV("Confirm a Master CV first")


def _system_of(url: str) -> str | None:
    link = SimpleNamespace(url=url, apply_url=None, link_kind=None, apply_ats=None)
    return apply_target(link)["apply_ats"]


def _read_values(url) -> dict:
    """An empty draft and, if there is a form, its read in the queue of the worker."""
    return {"answers": [], "consents": [], "facts": [], "open_items": [], "form_structure": None,
            "form_read_attempts": 0, "form_read_status": "requested" if url else None,
            "form_requested_at": models.utcnow() if url else None}


def _form_values(form) -> dict:
    url = form.form_url
    return {"company_id": form.company_id, "form_url": url,
            "form_source": form.form_source if url else None,
            "ats": _system_of(url) if url else None, **_read_values(url)}


def _set(package, values: dict) -> None:
    for name, value in values.items():
        setattr(package, name, value)


async def request_preparation(db, job_id, *, form_url=None, company=None, origin="manual"):
    """(package, created). A vacancy with a package gets no second one and no new start.

    documents.NoMasterCV, sources.FormUrlNotAllowed, repo.NotFound: no package.
    """
    job = _job_values(db, job_id)
    existing = db.query(models.ApplicationPackage).filter(
        models.ApplicationPackage.job_id == job_id).first()
    if existing:
        return existing, False
    _require_master_cv(db)
    db.commit()   # no open transaction during the requests to the site
    form = await sources.employer_form(db, job, form_url=form_url, company=company)
    employer = sources.check_source(db, job, form).company
    return repo.create_package(db, job_id=job_id, company=employer, title=job.title or "",
                               origin=origin, values=_form_values(form))


def _require_again(db, package) -> None:
    if package.status not in _AGAIN_STATUSES:
        raise repo._reject(db, repo.InvalidState(
            f"Package in status {package.status} cannot be prepared again"))


async def prepare_again(db, package_id, *, form_url=None, company=None):
    """A new preparation, also with a pasted form link (AC-37). The old copy is not approvable."""
    package = repo._require(db, models.ApplicationPackage, package_id)
    _require_again(db, package)
    job = _job_values(db, package.job_id)
    _require_master_cv(db)
    keep = form_url is None and package.form_url is not None
    old = SimpleNamespace(form_url=package.form_url, form_source=package.form_source,
                          company_id=package.company_id)
    db.commit()
    form = old if keep else await sources.employer_form(
        db, job, form_url=form_url, company=company)
    employer = None
    if company:
        employer = sources.check_source(
            db, job, sources.EmployerForm(form.form_url, form.form_source, None, company)).company

    repo_settings._lock_account(db)
    package = repo._require(db, models.ApplicationPackage, package_id, lock=True)
    _require_again(db, package)   # it can change during the requests
    package.status = "preparing"
    package.origin = "manual"   # AC-37: it needs an Approval from now on
    repo._set_reason(package, None)
    if company:
        package.company = employer
        package.company_key = company_key(employer) if employer else None
    _set(package, _form_values(form))
    db.commit()
    logger.info("package %s is prepared again", package_id)
    return package


# ── Changes of the package ───────────────────────────────────────────────────

def _inputs(package) -> tuple:
    """What a preparation starts from. A withdrawal or a new form link changes it."""
    return (package.status, package.form_url, package.form_read_status, package.form_requested_at)


def _locked_if_same(db, package_id, seen):
    """The locked package, or None if another request changed it: that request wins."""
    repo_settings._lock_account(db)   # also stops a change of a Verified Answer
    package = repo._require(db, models.ApplicationPackage, package_id, lock=True)
    if _inputs(package) != seen:
        db.rollback()
        return None
    return package


def _move(db, package_id, seen, status, reason_code=None, detail=None) -> None:
    package = _locked_if_same(db, package_id, seen)
    if package is None:
        return
    package.status = status
    repo._set_reason(package, reason_code, detail)
    db.commit()
    logger.info("package %s is %s, %s", package_id, status, reason_code)


def _note(db, package_id, seen, detail) -> None:
    """A text for the Job Seeker. The reason code of the form read stays."""
    package = _locked_if_same(db, package_id, seen)
    if package is not None:
        package.reason_detail = detail
        db.commit()


def _discard(db, package_id, job_id, made) -> None:
    """Delete new documents that the package did not take."""
    holder = SimpleNamespace(id=package_id, job_id=job_id, resume_id=made.resume_id,
                             cover_letter_id=made.cover_letter_id)
    snapshots._delete_documents(db, holder)
    db.commit()


def _save_draft(db, package_id, seen, made, form, handoff) -> bool:
    """Save the draft and, for a Handoff, its reason. It replaces the earlier documents."""
    package = _locked_if_same(db, package_id, seen)
    if package is None:
        return False
    content = draft_content(db, form, made)
    snapshots._delete_documents(db, package)
    package.resume_id, package.cover_letter_id = made.resume_id, made.cover_letter_id
    _set(package, content)
    if handoff:
        package.status = "handoff"
        repo._set_reason(package, *handoff)
    db.commit()
    logger.info("package %s: draft saved, %s", package_id, handoff[0] if handoff else "no handoff")
    return True


# ── Continue ─────────────────────────────────────────────────────────────────

def _handoff_reason(package) -> tuple | None:
    """(reason code, detail) if the system cannot send this application (AC-11, AC-39)."""
    if not package.form_url:
        return "channel_unsupported", _NO_FORM
    failed = package.form_read_status == "failed"
    code = (package.reason_code or "technical_failure") if failed else "channel_unsupported"
    if not failed and package.ats in CONFIRMED_SYSTEMS:
        return None
    if code != "channel_unsupported":
        return code, None
    has_adapter = get_adapter(package.ats).system != ""
    unconfirmed = has_adapter and package.ats not in CONFIRMED_SYSTEMS
    return code, _NO_TERMS if unconfirmed else _UNUSABLE_FORM


def _start_after_change(db, package_id, seen) -> None:
    """Read the form again after `content_changed`, or give a Handoff at the limit (AC-05)."""
    submission = models.Submission
    changes = db.query(submission.id).filter(
        submission.package_id == package_id, submission.status == "cancelled",
        submission.reason_code == "content_changed").count()
    if changes > MAX_AUTOMATIC_PREPARATIONS:
        _move(db, package_id, seen, "handoff", "content_changed")
        return
    package = _locked_if_same(db, package_id, seen)
    if package is None:
        return
    repo._set_reason(package, None)
    _set(package, _read_values(package.form_url))
    db.commit()
    logger.info("package %s: preparation %s after a change", package_id, changes)


async def _vacancy_now(read_vacancy, url) -> tuple:
    for _ in range(_VACANCY_TRIES):
        state, content = await read_vacancy(url)
        if state != "unknown":
            break
    return state, content


async def _make_documents(db, package_id, seen, job_id, form, posting):
    """The new documents, or None after the package got the state of the failure."""
    questions = open_questions(db, form) if form else []
    db.commit()
    try:
        return await documents.create_documents(db, job_id, questions, posting=posting)
    except documents.NoMasterCV:
        db.rollback()
        _note(db, package_id, seen, _NO_MASTER_CV)
    except llm_client.LocalAIUnavailable:   # AC-27
        db.rollback()
        _move(db, package_id, seen, "paused", "ai_unavailable")
    except (llm_client.NonRetryableLLMError, ModelReplyError, LookupError) as error:
        db.rollback()
        logger.warning("package %s: no documents, %s", package_id, type(error).__name__)
        _move(db, package_id, seen, "handoff", "technical_failure")
    return None


def _reopen(db, package_id) -> None:
    """A removed answer stopped the copy (AC-40). The next run makes a new draft."""
    repo_settings._lock_account(db)
    package = repo._require(db, models.ApplicationPackage, package_id, lock=True)
    if (package.status, package.reason_code) == ("needs_input", "answer_removed"):
        package.status = "preparing"
        repo._set_reason(package, None)
    db.commit()


async def _save_copy(db, package_id, seen, job_text, form, render) -> None:
    db.commit()
    try:
        await snapshots.create_snapshot(
            db, package_id, job_text=normalize_text(job_text), form_text=form_text(form),
            render=render)
    except repo.InvalidState:   # the package changed during the render
        db.rollback()
        _reopen(db, package_id)
        return
    except Exception as error:   # no browser: a new try would make all the documents again
        db.rollback()
        logger.warning("package %s: no copy, %s", package_id, type(error).__name__)
        _move(db, package_id, seen, "handoff", "technical_failure", _NO_COPY)
        return
    package = repo._require(db, models.ApplicationPackage, package_id)
    result = draft_status(package.open_items, package.consents)
    db.commit()
    _move(db, package_id, seen, *result)


async def _prepare(db, package_id, read_vacancy, render) -> None:
    db.rollback()   # read the row as it is after the claim
    package = repo._require(db, models.ApplicationPackage, package_id)
    if package.status != "preparing":
        return
    seen = _inputs(package)
    if package.reason_code == "content_changed":
        _start_after_change(db, package_id, seen)
        return
    if package.form_url and package.form_read_status not in ("done", "failed"):
        return   # the worker reads the form
    job_id, url = package.job_id, package.form_url
    form = package.form_structure if package.form_read_status == "done" else None
    handoff, job_text = _handoff_reason(package), None
    db.commit()

    if handoff is None:
        state, job_text = await _vacancy_now(read_vacancy, url)
        if state == "closed":
            _move(db, package_id, seen, "handoff", "vacancy_closed")
            return
        if state != "open":
            handoff = "technical_failure", _NO_VACANCY_TEXT

    made = await _make_documents(db, package_id, seen, job_id, form, job_text)
    if made is None:
        return
    saved = False
    try:
        saved = _save_draft(db, package_id, seen, made, form, handoff)
    finally:
        if not saved:
            db.rollback()
            _discard(db, package_id, job_id, made)
    if saved and handoff is None:
        await _save_copy(db, package_id, seen, job_text, form, render)


async def continue_preparation(db, package_id, *, read_vacancy=None, render=None) -> None:
    """One step of a `preparing` package. It does nothing while the worker reads the form.

    repo.NotFound: the account has no such package.
    """
    repo._require(db, models.ApplicationPackage, package_id)
    db.commit()
    with claim_package(db, package_id) as claimed:
        if claimed:
            await _prepare(db, package_id, read_vacancy or vacancy.read_vacancy, render)


# ── All accounts ─────────────────────────────────────────────────────────────

def _packages_in(status: str) -> list:
    """(id, account) of each package with this status, the oldest first."""
    package = models.ApplicationPackage
    with unscoped(), models.SessionLocal() as db:
        return db.query(package.id, package.account_id).filter(package.status == status).order_by(
            package.created_at, package.id).all()


def _unpause(db, package_id) -> None:
    repo_settings._lock_account(db)
    package = repo._require(db, models.ApplicationPackage, package_id, lock=True)
    if package.status == "paused":
        package.status = "preparing"
        repo._set_reason(package, None)
        if package.form_read_status == "failed":   # the pause replaced the reason of the read
            _set(package, _read_values(package.form_url))
    db.commit()


async def _for_each(status, read_vacancy, render, before=None) -> None:
    for package_id, account_id in _packages_in(status):
        try:
            with use_account(account_id), models.SessionLocal() as db:
                if before:
                    before(db, package_id)
                await continue_preparation(
                    db, package_id, read_vacancy=read_vacancy, render=render)
        except Exception as error:   # one package must not stop the others
            logger.warning("package %s: preparation error %s", package_id, type(error).__name__)


async def continue_waiting(*, read_vacancy=None, render=None) -> None:
    """All `preparing` packages, for example after a restart or `content_changed`."""
    await _for_each("preparing", read_vacancy, render)


async def resume_paused(*, read_vacancy=None, render=None) -> None:
    """All `paused` packages (AC-27). A package pauses again if the local AI is not back."""
    await _for_each("paused", read_vacancy, render, before=_unpause)
