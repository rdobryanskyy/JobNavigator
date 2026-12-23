"""Guard of the human-only commands of automatic-application (ADR-0006, AC-33).

Add `dependencies=[Depends(require_human)]` to each route with `x-requires-pin-unlock`.
The command runs only for a browser whose `jn_account` cookie holds a live apply unlock.
A valid cookie is necessary: an install without a password lets a request with no
credential reach the route.
"""
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from backend.accounts import auth as acct_auth
from backend.accounts.context import current_account
from backend.api.errors import APIError
from backend.models.db import get_db

_PROGRAM_HEADERS = ("X-API-Key", acct_auth.TOKEN_HEADER, acct_auth.MCP_HEADER)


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
