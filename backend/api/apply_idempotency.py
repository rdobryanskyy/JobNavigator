"""`Idempotency-Key` of openapi.yaml: a repeated request gets the first reply for 24 hours.

The backend is one process, thus the keys are in memory. After a restart the unique index of
the package of a job stops a second package.
"""
import asyncio
import time
from contextlib import asynccontextmanager

from backend.accounts.context import current_account
from backend.api.apply_common import _invalid

_LIFETIME_SECONDS = 24 * 60 * 60
_replies: dict = {}   # (account, key) -> (end, request, status, body)
_locks: dict = {}     # (account, key) -> [lock, requests that use it]


@asynccontextmanager
async def one_at_a_time(key):
    """A repeated request waits for the reply of the first one, which can ask a site."""
    name = (current_account.get(), key)
    entry = _locks.setdefault(name, [asyncio.Lock(), 0])
    entry[1] += 1
    try:
        async with entry[0]:
            yield
    finally:
        entry[1] -= 1
        if not entry[1]:
            _locks.pop(name, None)


def find_reply(key, request: tuple) -> tuple | None:
    """(status, body) of the first request. 422 if the key was used for another request."""
    found = _replies.get((current_account.get(), key))
    if found is None or found[0] < time.monotonic():
        return None
    _end, first_request, status, body = found
    if first_request != request:
        raise _invalid("Idempotency-Key")
    return status, body


def save_reply(key, request: tuple, status: int, body: dict) -> None:
    now = time.monotonic()
    for old in [name for name, reply in _replies.items() if reply[0] < now]:
        _replies.pop(old, None)
    _replies[(current_account.get(), key)] = (now + _LIFETIME_SECONDS, request, status, body)
