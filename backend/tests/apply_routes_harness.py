"""Shared parts of the T27 route tests. The preparation fakes are in apply_preparation_harness.py.

The routes call the preparation without `read_vacancy` and `render`, thus both defaults are fakes.
`started` records the background runs of the routes and starts none. A call of the test itself
passes the fakes, thus it runs.
"""
import uuid

import pytest

from backend.apply import snapshots, vacancy
from backend.tests.apply_preparation_harness import Setup, preparation
from backend.tests.r4_support import API_KEY, account_token, client  # noqa: F401 (fixture)
from backend.tests.test_apply_routes_settings import PIN, person  # noqa: F401 (fixture)
from backend.tests.test_apply_unlock import browser  # noqa: F401 (fixture)
from backend.tests.test_mt_auth import owner  # noqa: F401 (fixture)

APPS = "/api/apply/applications"
NOBODY = str(uuid.uuid4())
SUMMARY_FIELDS = {"id", "job_id", "company", "title", "origin", "status", "reason_code", "ats",
                  "submitted_at", "submitted_via", "copies_purged_at", "created_at", "updated_at"}


class HtmlRender:
    """A "PDF" that holds its HTML, so that a test can read the text of a copy."""

    async def __call__(self, html, **_options):
        return b"%PDF-1.4 " + html.encode()


@pytest.fixture
def setup(test_db, monkeypatch):
    made = Setup(test_db, monkeypatch)
    made.render = HtmlRender()
    monkeypatch.setattr(snapshots, "_render_offline", made.render)
    monkeypatch.setattr(vacancy, "read_vacancy", made.vacancy)
    return made


@pytest.fixture
def started(monkeypatch):
    module = preparation()
    real, calls = module.continue_preparation, []

    async def record(db, package_id, *, read_vacancy=None, render=None):
        if read_vacancy is None and render is None:
            calls.append(str(package_id))
            return
        await real(db, package_id, read_vacancy=read_vacancy, render=render)

    monkeypatch.setattr(module, "continue_preparation", record)
    return calls


def key(value=None) -> dict:
    return {"Idempotency-Key": value or str(uuid.uuid4())}


def program(account_id) -> dict:
    return {"X-API-Key": API_KEY, "X-Account-Token": account_token(account_id)}


def ok(r, status=200):
    assert r.status_code == status, f"expected {status}, got {r.status_code}: {r.text[:400]}"
    return r.json()


def error(r, status, code, details=None):
    body = ok(r, status)
    assert set(body) == {"code", "message", "details"}, body
    assert body["code"] == code and body["message"], body
    if details is not None:
        assert body["details"] == details, body
    return body
