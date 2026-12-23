"""The claim of a package, so that two callers do not prepare it at the same time.

PostgreSQL holds the claim as an advisory lock on its own connection, with no open transaction.
A process that stops loses its claim.
"""
import threading
from contextlib import contextmanager

from sqlalchemy import text

_CLAIM_CLASS = 0x6A6E   # the first key of the advisory locks of the preparations
_claimed: set = set()   # SQLite: one process
_claim_guard = threading.Lock()


@contextmanager
def claim_package(db, package_id):
    """True for one caller of a package at a time."""
    engine = db.get_bind()
    if engine.dialect.name != "postgresql":
        with _claim_guard:
            taken = package_id in _claimed
            _claimed.add(package_id)
        try:
            yield not taken
        finally:
            if not taken:
                _claimed.discard(package_id)
        return
    keys = {"class": _CLAIM_CLASS, "id": str(package_id)}
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        held = conn.scalar(text("SELECT pg_try_advisory_lock(:class, hashtext(:id))"), keys)
        try:
            yield held
        finally:
            if held:
                conn.scalar(text("SELECT pg_advisory_unlock(:class, hashtext(:id))"), keys)
