"""automatic-application routes: Blocklist, Verified Answers and trusted sources.

A human-only route uses `backend.api.apply_guard.require_human` (ADR-0006).
Contract: docs/features/automatic-application/contracts/openapi.yaml
"""
import base64
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from backend.accounts.owned import parse_uuid
from backend.api.apply_guard import require_human
from backend.api.errors import APIError
from backend.apply import answers, repo_settings, sources
from backend.apply.domain.companies import company_key
from backend.apply.domain.timing import _utc
from backend.models.db import BlocklistEntry, Company, Resume, VerifiedAnswer, get_db

router = APIRouter(prefix="/apply", tags=["apply-settings"])
human_only = [Depends(require_human)]


# ── Values of the requests ───────────────────────────────────────────────────

def _no_nul(text: str) -> str:
    if "\x00" in text:   # PostgreSQL has no such text
        raise ValueError("The text has a NUL character")
    return text


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_no_nul)]
Country = Annotated[str, StringConstraints(pattern="^[A-Z]{2}$")]
Sha256 = Annotated[str, StringConstraints(pattern="^[0-9a-f]{64}$")]
Cursor = Annotated[str | None, Query(max_length=200)]
Limit = Annotated[int, Query(ge=1, le=100)]
AnswerKind = Literal[
    "work_permit", "work_permit_type", "visa_sponsorship_now", "visa_sponsorship_future",
    "salary", "notice_period", "start_date", "language_level", "fact", "other"]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BlocklistEntryCreate(_Body):
    name: Text
    kind: Literal["related", "other"]


class CurrentEmployer(_Body):
    """A name, or the statement that there is no current employer."""
    name: Text | None = None
    related: list[Text] = Field(default_factory=list)
    no_current_employer: Literal[True] | None = None


class VerifiedAnswerCreate(_Body):
    kind: AnswerKind
    country: Country | None = None
    value: Text


class VerifiedAnswerUpdate(_Body):
    value: Text


class ContentConfirmation(_Body):
    content_hash: Sha256


def _invalid(field: str) -> APIError:
    return APIError(422, "apply.invalid_value", "A value is missing or not valid.",
                    {"field": field})


def _row_id(value: str, code: str, message: str) -> uuid.UUID:
    """An id with a wrong form is the id of no row."""
    row_id = parse_uuid(value)
    if row_id is None:
        raise APIError(404, code, message)
    return row_id


# ── Pages ────────────────────────────────────────────────────────────────────

def _by_time(model) -> tuple:
    return model.created_at, lambda text: _utc(datetime.fromisoformat(text))


def _by_name(model) -> tuple:
    """The start of the name is enough for the order, and it keeps the cursor short."""
    return func.substr(model.name, 1, 20), str


def _encode_cursor(row_id, key) -> str:
    text = _utc(key).isoformat() if isinstance(key, datetime) else key
    return base64.urlsafe_b64encode(f"{row_id}|{text}".encode()).decode()


def _decode_cursor(cursor: str, parse, field: str) -> tuple:
    try:
        row_id, text = base64.urlsafe_b64decode(cursor.encode()).decode().split("|", 1)
        return parse(_no_nul(text)), uuid.UUID(row_id)
    except (ValueError, OverflowError):
        raise _invalid(field) from None


def _page(query, model, order, view, *, after, before, limit) -> dict:
    """One page in the order of `order`, then of the id."""
    if after and before:
        raise _invalid("before")
    (key, parse), row_id = order(model), model.id
    if before:
        value, last_id = _decode_cursor(before, parse, "before")
        query = (query.filter(or_(key < value, and_(key == value, row_id < last_id)))
                 .order_by(key.desc(), row_id.desc()))
    else:
        if after:
            value, last_id = _decode_cursor(after, parse, "after")
            query = query.filter(or_(key > value, and_(key == value, row_id > last_id)))
        query = query.order_by(key, row_id)
    rows = query.add_columns(key).limit(limit + 1).all()
    more, rows = len(rows) > limit, rows[:limit]
    rows = rows[::-1] if before else rows
    has_next = bool(before) or more
    return {"items": [view(row) for row, _ in rows], "has_next": has_next,
            "has_prev": more if before else bool(after),
            "next_cursor": _encode_cursor(rows[-1][0].id, rows[-1][1])
            if has_next and rows else None}


def _iso(moment) -> str | None:
    return _utc(moment).isoformat() if moment else None


# ── Blocklist (AC-17, AC-18) ─────────────────────────────────────────────────

def _entry_view(entry) -> dict:
    return {"id": str(entry.id), "name": entry.name, "kind": entry.kind,
            "created_at": _iso(entry.created_at)}


def _no_employer_since(db) -> str | None:
    settings = repo_settings.get_settings(db)
    return _iso(settings.no_current_employer_confirmed_at) if settings else None


@router.get("/blocklist", dependencies=human_only)
def list_blocklist(after: Cursor = None, before: Cursor = None, limit: Limit = 20,
                   db: Session = Depends(get_db)):
    """The companies that get no application. The list has the name of the current employer, thus it needs the PIN."""
    page = _page(db.query(BlocklistEntry), BlocklistEntry, _by_time, _entry_view,
                 after=after, before=before, limit=limit)
    return {**page, "no_current_employer_confirmed_at": _no_employer_since(db)}


@router.post("/blocklist", status_code=201, dependencies=human_only)
def create_blocklist_entry(body: BlocklistEntryCreate, db: Session = Depends(get_db)):
    """Add a company. 409 `apply.blocklist_duplicate` for the same normalized name, 422 for a name that has only a legal form."""
    if not company_key(body.name):
        raise _invalid("name")
    try:
        entry = repo_settings.add_blocklist_entry(db, name=body.name, kind=body.kind)
    except repo_settings.BlocklistDuplicate:
        raise APIError(409, "apply.blocklist_duplicate",
                       "This company is on the Blocklist.") from None
    db.commit()
    return _entry_view(entry)


@router.delete("/blocklist/{entry_id}", status_code=204, dependencies=human_only)
def delete_blocklist_entry(entry_id: str, db: Session = Depends(get_db)):
    """Delete a company and its "this is a different company" confirmations."""
    missing = ("apply.blocklist_entry_not_found", "The entry does not exist.")
    if not repo_settings.delete_blocklist_entry(db, _row_id(entry_id, *missing)):
        raise APIError(404, *missing)
    db.commit()


@router.put("/current-employer", dependencies=human_only)
def set_current_employer(body: CurrentEmployer, db: Session = Depends(get_db)):
    """Name the current employer with its related companies, or confirm that there is none."""
    if body.no_current_employer:
        if body.name is not None or body.related:
            raise _invalid("no_current_employer")
        repo_settings.set_no_current_employer(db)
    else:
        if not company_key(body.name):
            raise _invalid("name")
        if not all(map(company_key, body.related)):
            raise _invalid("related")
        repo_settings.set_current_employer(db, body.name, body.related)
    db.commit()
    entries = repo_settings.list_blocklist(db)
    employer = next((e for e in entries if e.kind == "current_employer"), None)
    return {"current_employer": _entry_view(employer) if employer else None,
            "related": [_entry_view(e) for e in entries if e.kind == "related"],
            "no_current_employer_confirmed_at": _no_employer_since(db)}


# ── Verified Answers (AC-02, AC-07, AC-09, AC-32, AC-40) ─────────────────────

_ANSWER_MISSING = ("apply.answer_not_found", "The Verified Answer does not exist.")


def _change_view(db, change) -> dict:
    if change is None:
        raise APIError(404, *_ANSWER_MISSING)
    return {"answer": answers._view(db, change.answer) if change.answer else None,
            "cancelled_submission_ids": [str(i) for i in change.cancelled_submission_ids]}


@router.get("/verified-answers", dependencies=human_only)
def list_verified_answers(kind: AnswerKind | None = None,
                          country: Annotated[Country | None, Query()] = None,
                          after: Cursor = None, before: Cursor = None, limit: Limit = 20,
                          db: Session = Depends(get_db)):
    """The answers that the Job Seeker confirmed, with their wordings."""
    query = db.query(VerifiedAnswer)
    if kind is not None:
        query = query.filter(VerifiedAnswer.kind == kind)
    if country is not None:
        query = query.filter(VerifiedAnswer.country == country)
    return _page(query, VerifiedAnswer, _by_time, lambda row: answers._view(db, row),
                 after=after, before=before, limit=limit)


@router.post("/verified-answers", status_code=201, dependencies=human_only)
def create_verified_answer(body: VerifiedAnswerCreate, db: Session = Depends(get_db)):
    """Add an answer without a wording. 409 `apply.answer_exists` (+ `details.verified_answer_id`), 422 without the country for a work permit or a visa."""
    if body.kind in answers._COUNTRY_KINDS and body.country is None:
        raise _invalid("country")
    country = None if body.kind == "language_level" else body.country
    try:
        row = repo_settings.create_answer(db, kind=body.kind, country=country, value=body.value)
    except repo_settings.AnswerExists as error:
        raise APIError(409, "apply.answer_exists", "This answer exists already.",
                       {"verified_answer_id": str(error.answer_id)}) from None
    db.commit()
    return answers._view(db, row)


@router.patch("/verified-answers/{answer_id}", dependencies=human_only)
def update_verified_answer(answer_id: str, body: VerifiedAnswerUpdate,
                           db: Session = Depends(get_db)):
    """Change or confirm again. A new value cancels the queued Submissions that use the answer."""
    row_id = _row_id(answer_id, *_ANSWER_MISSING)
    return _change_view(db, answers.change_answer(db, row_id, body.value))


@router.delete("/verified-answers/{answer_id}", dependencies=human_only)
def delete_verified_answer(answer_id: str, db: Session = Depends(get_db)):
    """Delete the answer and its wordings, and cancel the queued Submissions that use it."""
    row_id = _row_id(answer_id, *_ANSWER_MISSING)
    return _change_view(db, answers.remove_answer(db, row_id))


# ── Trusted sources (AC-35, AC-36) ───────────────────────────────────────────

def _cv_view(resume) -> dict:
    digest = sources.cv_hash(resume)
    return {"resume_id": str(resume.id), "name": resume.name, "content_hash": digest,
            "confirmed": resume.master_confirmed_hash == digest,
            "confirmed_at": _iso(resume.master_confirmed_at)}


def _company_view(company) -> dict:
    return {"company_id": str(company.id), "name": company.name,
            "scrape_urls": company.scrape_urls or [],
            "content_hash": sources.company_hash(company),
            "confirmed": sources.is_company_confirmed(company),
            "confirmed_at": _iso(company.apply_confirmed_at)}


def _confirm(db, confirm, row_id, content_hash, view) -> dict | None:
    try:
        row = confirm(db, row_id, content_hash)
    except sources.ContentChanged:
        raise APIError(409, "apply.content_changed",
                       "The data changed. Examine it again.") from None
    if row is None:
        return None
    db.commit()
    return view(row)


@router.get("/master-cvs")
def list_master_cvs(after: Cursor = None, before: Cursor = None, limit: Limit = 20,
                    db: Session = Depends(get_db)):
    """The base CVs. `confirmed` is true only while the content is what the Job Seeker confirmed."""
    return _page(db.query(Resume).filter(Resume.is_base.is_(True)), Resume, _by_name, _cv_view,
                 after=after, before=before, limit=limit)


@router.post("/master-cvs/{resume_id}/confirmation", dependencies=human_only)
def confirm_master_cv(resume_id: str, body: ContentConfirmation, db: Session = Depends(get_db)):
    """Make this base CV the one Master CV. 409 `apply.content_changed` if `content_hash` is old."""
    missing = ("apply.master_cv_not_found", "The CV does not exist.")
    view = _confirm(db, sources.confirm_master_cv, _row_id(resume_id, *missing),
                    body.content_hash, _cv_view)
    if view is None:
        raise APIError(404, *missing)
    return view


@router.get("/companies")
def list_apply_companies(after: Cursor = None, before: Cursor = None, limit: Limit = 20,
                         db: Session = Depends(get_db)):
    """The companies. Unattended Mode takes vacancies only from the confirmed ones."""
    return _page(db.query(Company), Company, _by_name, _company_view,
                 after=after, before=before, limit=limit)


@router.post("/companies/{company_id}/confirmation", dependencies=human_only)
def confirm_apply_company(company_id: str, body: ContentConfirmation,
                          db: Session = Depends(get_db)):
    """Confirm the name and the links of a company. 409 `apply.content_changed` if `content_hash` is old."""
    missing = ("apply.company_not_found", "The company does not exist.")
    view = _confirm(db, sources.confirm_company, _row_id(company_id, *missing),
                    body.content_hash, _company_view)
    if view is None:
        raise APIError(404, *missing)
    return view
