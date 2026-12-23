"""PIN unlock of the human-only commands: GET and POST /apply/unlock (ADR-0006).

Contract: docs/features/automatic-application/contracts/openapi.yaml
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.accounts import auth as acct_auth
from backend.api.apply_guard import (
    acting_account, browser_unlock, refuse_api_clients, require_pin_set)
from backend.api.errors import APIError
from backend.models.db import get_db

router = APIRouter(prefix="/apply", tags=["unlock"])


class UnlockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pin: str = Field(..., pattern="^[0-9]{4}$")


def _unlock_state(account, until) -> dict:
    return {"has_pin": bool(account and account["pin_hash"]),
            "unlocked_until": datetime.fromtimestamp(until, timezone.utc).isoformat()
            if until else None}


@router.get("/unlock")
def get_unlock(request: Request, db: Session = Depends(get_db)):
    """`{has_pin, unlocked_until}` of this browser; null means that the commands are locked."""
    accounts, account = acting_account(db)
    until, _ = browser_unlock(db, request, accounts, account)
    return _unlock_state(account, until)


@router.post("/unlock", dependencies=[Depends(refuse_api_clients)])
def unlock_with_pin(body: UnlockRequest, request: Request, response: Response,
                    db: Session = Depends(get_db)):
    """Open the human-only commands for 15 minutes in this browser, with the PIN of the current account only. 403 `apply.pin_not_set` / `apply.human_only`, 401 `apply.wrong_pin` (+ `details.tries_left`), 429 `apply.pin_cooldown` (+ Retry-After), with the same counters as /api/auth/switch."""
    from backend.main import _auth_client_ip  # at call time: backend.main imports this module

    accounts, account = acting_account(db)
    require_pin_set(account)
    try:
        acct_auth.check_pin(account, body.pin, client=_auth_client_ip(request))
    except acct_auth.SwitchDenied as e:
        if e.status == 429:
            return JSONResponse(
                status_code=429, headers={"Retry-After": str(e.retry_after)},
                content={"code": "apply.pin_cooldown",
                         "message": "Too many attempts. Try again later.", "details": None})
        raise APIError(401, "apply.wrong_pin", "Wrong PIN.", {"tries_left": e.tries_left})

    # A new unlock replaces the previous one of this browser. The owner unlock stays.
    acct_auth.revoke_unlock(browser_unlock(db, request, accounts, account)[1])
    until = int(acct_auth._now() + acct_auth.APPLY_UNLOCK_SECONDS)
    acct_auth.set_account_cookie(
        response, db, account,
        unlocked_until=request.state.owner_unlocked_until,
        unlock_id=request.state.owner_unlock_id,
        apply_unlock=(until, acct_auth.grant_unlock(until)))
    return _unlock_state(account, until)
