"""automatic-application routes: the decisions of the Job Seeker about an Application.

All routes are human-only (ADR-0006). The other Application routes are in routes_apply.py.
Contract: docs/features/automatic-application/contracts/openapi.yaml
"""
import logging
import uuid
from datetime import timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AfterValidator, AwareDatetime, Field, model_validator
from sqlalchemy.orm import Session

from backend.api.apply_common import Text, _Body, _invalid, _no_nul, _row_id, human_only
from backend.api.apply_idempotency import one_at_a_time, save_reply
from backend.api.apply_views import _submission, detail
from backend.api.errors import APIError
from backend.api.routes_apply import (
    _MISSING, IdempotencyKey, _invalid_state, _package, _replayed, _reply, _request_of,
)
from backend.api.routes_apply_settings import AnswerKind, Country, Sha256
from backend.apply import approval, draft_decisions, draft_edit, repo, sending, snapshots
from backend.models.db import ApplicationPackage, PackageSnapshot, get_db

logger = logging.getLogger("jobnavigator.apply.routes")

router = APIRouter(prefix="/apply", tags=["applications"], dependencies=human_only)

_APPROVAL_MESSAGES = {
    "apply.submission_exists": "This Application has a Submission.",
    "apply.invalid_state": "The state does not allow this action.",
    "apply.already_applied": "You have an application for this vacancy.",
    "apply.snapshot_outdated": "The content changed. Examine it again.",
    "apply.vacancy_closed": "The employer closed the vacancy.",
    "apply.blocklist_match": "The company is on the Blocklist.",
    "apply.company_similar": "The name is similar to a Blocklist entry. Is it another company?",
    "apply.role_similar": "You applied for a similar role at this company. Is it another role?",
    "apply.incomplete": "The Application is not complete.",
    "apply.fact_without_source": "A fact has no source.",
    "apply.current_employer_missing": "Give your current employer, or confirm that you have none.",
}
_UNPROCESSABLE = ("apply.incomplete", "apply.fact_without_source",
                  "apply.current_employer_missing")
_DOCUMENTS = {"cv": "cv_pdf", "cover-letter": "cover_letter_pdf"}   # path value -> column
_NO_DOCUMENT = ("apply.document_not_found", "The document does not exist.")


class PreviousRef(_Body):
    package_id: uuid.UUID | None = None
    application_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one_of_two(self):
        if (self.package_id is None) == (self.application_id is None):
            raise ValueError("Give one of the two ids")
        return self


class ApprovalRequest(_Body):
    snapshot_sha256: Sha256
    different_company_entry_ids: list[uuid.UUID] = Field(default_factory=list)
    different_role_from: list[PreviousRef] = Field(default_factory=list)


class NewAnswerBody(_Body):
    kind: AnswerKind
    country: Country | None = None
    value: Text


class ConfirmExisting(_Body):
    verified_answer_id: uuid.UUID


class FactConfirmation(_Body):
    text: Annotated[str, Field(min_length=1, max_length=20_000), AfterValidator(_no_nul)]


class ManualSubmission(_Body):
    submitted_at: AwareDatetime | None = None


def _missing() -> APIError:
    return APIError(404, *_MISSING)


# ── Approval (AC-03, AC-05) ──────────────────────────────────────────────────

async def _approve(db, package_id, body: ApprovalRequest) -> dict:
    """The `SubmissionSummary` of the new Submission."""
    try:
        submission = await approval.approve(
            db, package_id, snapshot_sha256=body.snapshot_sha256,
            different_company_entry_ids=body.different_company_entry_ids,
            different_role_from=[ref.model_dump(exclude_none=True)
                                 for ref in body.different_role_from])
    except approval.ApprovalError as error:
        raise APIError(422 if error.code in _UNPROCESSABLE else 409, error.code,
                       _APPROVAL_MESSAGES[error.code], error.details or None) from None
    except repo.NotFound:
        raise _missing() from None
    return _submission(submission, _package(db, package_id))


@router.post("/applications/{package_id}/approval", status_code=202)
async def approve_application(package_id: str, body: ApprovalRequest, key: IdempotencyKey,
                              request: Request, response: Response,
                              db: Session = Depends(get_db)):
    """Approve the copy that the Job Seeker saw and put its Submission in the queue."""
    asked = _request_of("approve", body, package_id)
    async with one_at_a_time(key):
        if replay := _replayed(key, asked, response, request, db):
            return replay
        reply = await _approve(db, _package(db, package_id).id, body)
        save_reply(key, asked, 202, reply)
    return reply


# ── Answers and facts (AC-02, AC-07) ─────────────────────────────────────────

async def _decide(db, package_id, decision, *args) -> dict:
    """Run a decision of `draft_decisions` and give the `ApplicationDetail`."""
    row_id = _row_id(package_id, *_MISSING)
    try:
        await decision(db, row_id, *args)
    except repo.NotFound:
        raise _missing() from None
    except draft_edit.NotEditable as error:
        raise _invalid_state(error.status) from None
    except repo.InvalidState:   # for example, the CV of the Application was deleted
        raise _invalid_state(_package(db, row_id.hex).status) from None
    except draft_edit.CopyFailed:
        raise APIError(503, "apply.copy_failed",
                       "The system could not make the PDF files. Nothing was saved. "
                       "Try again.") from None
    except draft_edit.UnknownItem as error:
        raise _invalid(error.field) from None
    except draft_decisions.QuestionNotFound:
        raise APIError(404, "apply.question_not_found", "The question does not exist.") from None
    except draft_decisions.AnswerNotFound:
        raise APIError(404, "apply.answer_not_found",
                       "The Verified Answer does not exist.") from None
    except draft_decisions.CountryMismatch as error:
        raise APIError(422, "apply.country_mismatch", "The answer is for another country.",
                       error.details) from None
    except draft_decisions.FactNotFound:
        raise APIError(404, "apply.fact_not_found", "The fact does not exist.") from None
    except draft_decisions.FactChanged:
        raise APIError(409, "apply.fact_changed",
                       "The text of the fact changed. Examine it again.") from None
    return detail(db, _package(db, row_id.hex))


@router.post("/applications/{package_id}/questions/{question_id}/answer")
async def answer_question(package_id: str, question_id: str,
                          body: NewAnswerBody | ConfirmExisting,
                          db: Session = Depends(get_db)):
    """Save a new Verified Answer, or confirm one, and use it for the question."""
    answer = (body.verified_answer_id if isinstance(body, ConfirmExisting)
              else draft_decisions.NewAnswer(body.kind, body.value, body.country))
    return await _decide(db, package_id, draft_decisions.answer_question, question_id, answer)


@router.post("/applications/{package_id}/facts/{fact_id}/confirmation")
async def confirm_fact(package_id: str, fact_id: str, body: FactConfirmation,
                       db: Session = Depends(get_db)):
    """Confirm a fact without a source. It becomes a Verified Answer."""
    return await _decide(db, package_id, draft_decisions.confirm_fact, fact_id, body.text)


# ── Withdrawal, manual sending and copies (AC-26, AC-31, AC-38) ──────────────

def _change(db, package_id, change, refused, **values):
    """Run `change` for the package. `refused()` gives the error for a wrong state."""
    row_id = _package(db, package_id).id
    try:
        return change(db, row_id, **values)
    except repo.NotFound:
        raise _missing() from None
    except repo.InvalidState:
        raise refused(db, package_id) from None


def _wrong_state(db, package_id) -> APIError:
    return _invalid_state(_package(db, package_id).status)


@router.post("/applications/{package_id}/withdraw")
def withdraw_application(package_id: str, request: Request, db: Session = Depends(get_db)):
    """Refuse the Application. It is not possible after the click."""
    package = _change(db, package_id, sending.withdraw, _wrong_state)
    return _reply(package, request, db)


@router.post("/applications/{package_id}/manual-submission")
def mark_submitted_manually(package_id: str, body: ManualSubmission, request: Request,
                            db: Session = Depends(get_db)):
    """Mark a Handoff as sent by the Job Seeker."""
    try:
        sent_at = body.submitted_at and body.submitted_at.astimezone(timezone.utc)
        _change(db, package_id, sending.mark_submitted_manually, _wrong_state,
                submitted_at=sent_at)
    except (ValueError, OverflowError):   # a time in the future, or before year 1
        raise _invalid("submitted_at") from None
    return _reply(_package(db, package_id), request, db)


@router.delete("/applications/{package_id}/copies")
def delete_application_copies(package_id: str, request: Request, db: Session = Depends(get_db)):
    """Delete the copies, the answers and the consents. It cannot be undone."""
    def active(_db, _package_id):
        return APIError(409, "apply.submission_active", "Wait for the end of the Submission.")

    package = _change(db, package_id, snapshots.delete_copies, active)
    return _reply(package, request, db)


@router.get("/snapshots/{snapshot_id}/documents/{document}")
def get_snapshot_document(snapshot_id: str, document: str, db: Session = Depends(get_db)):
    """The stored PDF of a copy, never a new render (ADR-0003)."""
    row_id = _row_id(snapshot_id, *_NO_DOCUMENT)
    snapshot = (db.query(PackageSnapshot)
                .join(ApplicationPackage, ApplicationPackage.id == PackageSnapshot.package_id)
                .filter(PackageSnapshot.id == row_id).first())
    column = _DOCUMENTS.get(document)
    pdf = getattr(snapshot, column) if snapshot and column else None
    if pdf is None:
        raise APIError(404, *_NO_DOCUMENT)
    if not snapshots.verify_snapshot(snapshot):
        logger.warning("copy %s does not agree with its hash", row_id)
        raise APIError(404, *_NO_DOCUMENT)
    return Response(content=pdf, media_type="application/pdf", headers={
        "Cache-Control": "no-store",
        "Content-Disposition": f'attachment; filename="{document}.pdf"'})
