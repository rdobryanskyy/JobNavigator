"""Guard of the human-only commands of automatic-application (ADR-0006, AC-33).

Add `dependencies=[Depends(require_human)]` to each route with `x-requires-pin-unlock`.
The command runs only for a browser whose `jn_account` cookie holds a live apply unlock.
A valid cookie is necessary: an install without a password lets a request with no
credential reach the route.

The same rule applies to a document of an application package (AC-34): a Tailored CV or a
Cover Letter that a package refers to. Add the `guard_*` dependency to each route that
gives, changes, deletes, or copies such a document.
"""
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from backend.accounts import auth as acct_auth
from backend.accounts.context import current_account
from backend.accounts.owned import parse_uuid
from backend.api.errors import APIError
from backend.models.db import ApplicationPackage, Resume, get_db

_PROGRAM_HEADERS = ("X-API-Key", acct_auth.TOKEN_HEADER, acct_auth.MCP_HEADER)


_TAILORED = "Tailored"   # the key of the Tailored CV in the scores of a job


def refuse_api_clients(request: Request) -> None:
    """403 for a request of a program: an API credential, also a correct one, or an MCP tool."""
    if any(name in request.headers for name in _PROGRAM_HEADERS):
        raise APIError(403, "apply.human_only", "Only a person in the dashboard can do this.")


def acting_account(db: Session) -> tuple:
    """(every account, the account of this request or None)."""
    accounts = acct_auth.load_accounts(db)
    return accounts, acct_auth._find(accounts, current_account.get())


def require_pin_set(account) -> None:
    if account is None or not account["pin_hash"]:
        raise APIError(403, "apply.pin_not_set", "Set an account PIN first.")


def browser_unlock(db: Session, request: Request, accounts: list, account) -> tuple:
    """The live (expiry, unlock id) of this browser for `account`, else NO_UNLOCK."""
    if account is None:
        return acct_auth.NO_UNLOCK
    return acct_auth.cookie_apply_unlock(
        db, accounts, request.cookies.get(acct_auth.COOKIE_NAME), account["id"])


def require_human(request: Request, db: Session = Depends(get_db)) -> None:
    refuse_api_clients(request)
    accounts, account = acting_account(db)
    require_pin_set(account)
    if browser_unlock(db, request, accounts, account) == acct_auth.NO_UNLOCK:
        raise APIError(403, "apply.pin_required", "Enter your PIN.")


def is_unlocked(request: Request, db: Session) -> bool:
    """True if `require_human` lets this request pass."""
    try:
        require_human(request, db)
    except APIError:
        return False
    return True


# ── documents of an application package ──────────────────────────────────────

def _uuids(values) -> list:
    """The values that are ids. The route itself gives the reply for each other value."""
    return [found for found in map(parse_uuid, values) if found is not None]


def package_resume_ids(db: Session, ids=None, account_id=None) -> set:
    """The ids (text) of the Tailored CVs that a package refers to, from `ids` or from all.
    A Master CV is not in the set. `account_id` is for an unscoped caller."""
    query = (db.query(ApplicationPackage.resume_id)
             .join(Resume, Resume.id == ApplicationPackage.resume_id)
             .filter(Resume.is_base.isnot(True)))
    return _package_ids(query, ApplicationPackage.resume_id, ids, account_id)


def package_letter_ids(db: Session, ids=None, account_id=None) -> set:
    """The ids (text) of the Cover Letters that a package refers to, from `ids` or from all."""
    query = (db.query(ApplicationPackage.cover_letter_id)
             .filter(ApplicationPackage.cover_letter_id.isnot(None)))
    return _package_ids(query, ApplicationPackage.cover_letter_id, ids, account_id)


def _package_ids(query, column, ids, account_id) -> set:
    if ids is not None:
        wanted = _uuids(ids)
        if not wanted:
            return set()
        query = query.filter(column.in_(wanted))
    if account_id is not None:
        query = query.filter(ApplicationPackage.account_id == account_id)
    return {str(row_id) for (row_id,) in query.all()}


def package_cv_job_ids(db: Session, ids=None, account_id=None) -> set:
    """The ids (text) of the jobs whose Tailored CV is in a package, from `ids` or from all."""
    query = (db.query(ApplicationPackage.job_id)
             .join(Resume, Resume.id == ApplicationPackage.resume_id)
             .filter(Resume.is_base.isnot(True)))
    return _package_ids(query, ApplicationPackage.job_id, ids, account_id)


def without_tailored_report(report, best_cv):
    """The stored scoring report without its part about the Tailored CV: it quotes the CV."""
    if not isinstance(report, dict):
        return report
    if "summary" in report:   # the report of one CV
        return None if report.get("scored_with", best_cv) == _TAILORED else report
    return {name: part for name, part in report.items() if name != _TAILORED} or None


def require_document_access(request: Request, db: Session, resume_ids=(), letter_ids=()) -> None:
    """403 if one of these documents is in a package and `require_human` refuses the request."""
    if package_resume_ids(db, resume_ids) or package_letter_ids(db, letter_ids):
        require_human(request, db)


def guard_resume(resume_id: str, request: Request, db: Session = Depends(get_db)) -> None:
    require_document_access(request, db, resume_ids=[resume_id])


def guard_resume_delete(resume_id: str, request: Request, db: Session = Depends(get_db)) -> None:
    """The delete of a résumé also deletes its copies."""
    copies = db.query(Resume.id).filter(Resume.parent_id.in_(_uuids([resume_id]))).all()
    require_document_access(request, db, resume_ids=[resume_id, *(row.id for row in copies)])


def guard_cover_letter(cl_id: str, request: Request, db: Session = Depends(get_db)) -> None:
    require_document_access(request, db, letter_ids=[cl_id])


def guard_body_documents(body: dict, request: Request, db: Session = Depends(get_db)) -> None:
    """For a route that takes the document ids in its body."""
    given = body or {}
    require_document_access(
        request, db,
        resume_ids=[given.get("resume_id"), given.get("base_resume_id")],
        letter_ids=[given.get("cover_letter_id")])
