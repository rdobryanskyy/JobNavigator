"""automatic-application routes: Applications, their review, Approval and Handoff.

A human-only route uses `backend.api.apply_guard.require_human` (ADR-0006).
Contract: docs/features/automatic-application/contracts/openapi.yaml
"""
import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy.orm import Session

from backend.accounts.context import use_account
from backend.api.apply_common import (
    Cursor, Limit, Text, _Body, _invalid, _no_nul, _row_id, human_only,
)
from backend.api.apply_idempotency import find_reply, one_at_a_time, save_reply
from backend.api.apply_views import detail, summary, without_private_reasons
from backend.api.errors import APIError
from backend.apply import approval, documents, draft_edit, preparation, repo, sources
from backend.apply.domain.states import APPLICATION_STATUSES
from backend.models import db as models
from backend.models.db import Job, get_db

logger = logging.getLogger("jobnavigator.apply.routes")

router = APIRouter(prefix="/apply", tags=["applications"])

IdempotencyKey = Annotated[uuid.UUID, Header(alias="Idempotency-Key")]
_MISSING = ("apply.application_not_found", "The Application does not exist.")
_NO_JOB = ("job.not_found", "The vacancy does not exist.")


class _FormBody(_Body):
    form_url: Text | None = None
    company: Text | None = None


class ApplicationCreate(_FormBody):
    job_id: uuid.UUID


_DraftText = Annotated[str, Field(max_length=20_000), AfterValidator(_no_nul)]


class OpenAnswer(_Body):
    question_id: str
    value: _DraftText


class ConsentChoice(_Body):
    consent_id: str
    accepted: bool


class FactEdit(_Body):
    fact_id: str
    new_text: _DraftText | None


class ApplicationDraftUpdate(_Body):
    open_answers: list[OpenAnswer] = Field(default_factory=list)
    consents: list[ConsentChoice] = Field(default_factory=list)
    fact_edits: list[FactEdit] = Field(default_factory=list)


def _reply(package, request: Request, db) -> dict:
    return without_private_reasons([summary(package)], request, db)[0]


def _package(db, package_id):
    package = repo.get_package(db, _row_id(package_id, *_MISSING))
    if package is None:
        raise APIError(404, *_MISSING)
    return package


def _check_form(body: _FormBody) -> None:
    if body.form_url and not body.company:
        raise _invalid("company")


def _request_of(operation: str, body: BaseModel, target=None) -> tuple:
    """What an `Idempotency-Key` stands for."""
    return operation, str(target), body.model_dump_json()


def _replayed(key, asked, response: Response, request: Request, db) -> dict | None:
    found = find_reply(key, asked)
    if found is None:
        return None
    response.status_code, body = found
    return without_private_reasons([body], request, db)[0]


def _form_error(error: sources.FormUrlNotAllowed) -> APIError:
    message = ("The site of the link does not answer. Try again later."
               if isinstance(error, sources.FormSiteUnavailable)
               else "The link must go to a public Employer Form, not to a job board.")
    return APIError(422, "apply.form_url_not_allowed", message)


def _no_master_cv() -> APIError:
    return APIError(409, "apply.master_cv_not_confirmed", "Confirm a Master CV.")


def _invalid_state(status: str) -> APIError:
    return APIError(409, "apply.invalid_state", "The state does not allow this action.",
                    {"status": status})


async def _continue_in_background(package_id, account_id) -> None:
    """The local AI takes minutes. After a restart, `continue_waiting` finishes the work."""
    with use_account(account_id), models.SessionLocal() as db:
        try:
            await preparation.continue_preparation(db, package_id)
        except Exception as error:
            logger.warning("package %s: preparation error %s", package_id, type(error).__name__)


def _start(background: BackgroundTasks, package) -> None:
    background.add_task(_continue_in_background, package.id, package.account_id)


# ── List and detail (AC-01, AC-14) ───────────────────────────────────────────

def _statuses(text: str | None) -> list | None:
    if text is None:
        return None
    found = text.split(",")
    if not set(found) <= set(APPLICATION_STATUSES):
        raise _invalid("status")
    return found


@router.get("/applications")
def list_applications(request: Request, status: str | None = None, after: Cursor = None,
                      before: Cursor = None, limit: Limit = 20, db: Session = Depends(get_db)):
    """The Applications, the newest change first. It has no content, thus it needs no PIN."""
    if after and before:
        raise _invalid("before")
    try:
        page = repo.list_packages(db, statuses=_statuses(status), after=after, before=before,
                                  limit=limit)
    except ValueError:   # a bad cursor
        raise _invalid("before" if before else "after") from None
    items = without_private_reasons([summary(p) for p in page.items], request, db)
    return {"items": items, "has_next": page.has_next, "has_prev": page.has_prev,
            "next_cursor": page.next_cursor}


@router.get("/applications/{package_id}", dependencies=human_only)
def get_application(package_id: str, db: Session = Depends(get_db)):
    """One Application with its answers, sources, consents and copy."""
    return detail(db, _package(db, package_id))


# ── Request and new preparation (AC-11, AC-27, AC-37) ────────────────────────

def _require_vacancy(db, job_id) -> None:
    """404 for no vacancy, 409 for a new Application for a vacancy that has one (AC-23)."""
    if db.query(Job.id).filter(Job.id == job_id).first() is None:
        raise APIError(404, *_NO_JOB)
    if repo._package_of_job(db, job_id) is None and approval.already_applied(db, job_id):
        raise APIError(409, "apply.already_applied",
                       "You have an application for this vacancy.")


@router.post("/applications", status_code=202)
async def create_application(body: ApplicationCreate, key: IdempotencyKey, request: Request,
                             response: Response, background: BackgroundTasks,
                             db: Session = Depends(get_db)):
    """Prepare an Application for a vacancy. 200 with the existing one, if the vacancy has one."""
    _check_form(body)
    asked = _request_of("create", body)
    async with one_at_a_time(key):
        if replay := _replayed(key, asked, response, request, db):
            return replay
        _require_vacancy(db, body.job_id)
        try:
            package, created = await preparation.request_preparation(
                db, body.job_id, form_url=body.form_url, company=body.company)
        except documents.NoMasterCV:
            raise _no_master_cv() from None
        except sources.FormUrlNotAllowed as error:
            raise _form_error(error) from None
        except repo.NotFound:
            raise APIError(404, *_NO_JOB) from None
        response.status_code = 202 if created else 200
        save_reply(key, asked, response.status_code, summary(package))
    if created:
        _start(background, package)
    reply = _reply(package, request, db)
    db.commit()   # the session holds no connection during the background work
    return reply


@router.post("/applications/{package_id}/prepare", status_code=202)
async def prepare_application_again(package_id: str, body: _FormBody, key: IdempotencyKey,
                                    request: Request, response: Response,
                                    background: BackgroundTasks, db: Session = Depends(get_db)):
    """Prepare again, also with a pasted form link. The old copy is not approvable."""
    _check_form(body)
    asked = _request_of("prepare", body, package_id)
    async with one_at_a_time(key):
        if replay := _replayed(key, asked, response, request, db):
            return replay
        row_id = _package(db, package_id).id
        try:
            package = await preparation.prepare_again(
                db, row_id, form_url=body.form_url, company=body.company)
        except documents.NoMasterCV:
            raise _no_master_cv() from None
        except sources.FormUrlNotAllowed as error:
            raise _form_error(error) from None
        except (repo.InvalidState, repo.NotFound):   # NotFound: also a deleted vacancy
            raise _invalid_state(_package(db, package_id).status) from None
        save_reply(key, asked, 202, summary(package))
    _start(background, package)
    reply = _reply(package, request, db)
    db.commit()
    return reply


# ── The draft (AC-02, AC-08, AC-24) ──────────────────────────────────────────

@router.patch("/applications/{package_id}")
async def update_application_draft(package_id: str, body: ApplicationDraftUpdate,
                                   request: Request, db: Session = Depends(get_db)):
    """Change drafts, consents or facts of this Application only. It needs no PIN and gives no content."""
    if not body.model_fields_set:
        raise _invalid(None)
    row_id = _row_id(package_id, *_MISSING)
    try:
        await draft_edit.update_draft(db, row_id, draft_edit.Edits(
            open_answers={a.question_id: a.value for a in body.open_answers},
            consents={c.consent_id: c.accepted for c in body.consents},
            fact_edits={f.fact_id: f.new_text for f in body.fact_edits}))
    except repo.NotFound:
        raise APIError(404, *_MISSING) from None
    except draft_edit.NotEditable as error:
        raise _invalid_state(error.status) from None
    except repo.InvalidState:   # for example, the CV of the Application was deleted
        raise _invalid_state(_package(db, package_id).status) from None
    except draft_edit.CopyFailed:
        raise APIError(503, "apply.copy_failed",
                       "The system could not make the PDF files. Nothing was saved. "
                       "Try again.") from None
    except draft_edit.UnknownItem as error:
        raise _invalid(error.field) from None
    except draft_edit.VerifiedAnswerRequired as error:
        raise APIError(422, "apply.verified_answer_required",
                       "This answer must be a Verified Answer.",
                       {"question_id": error.question_id}) from None
    return _reply(_package(db, package_id), request, db)
