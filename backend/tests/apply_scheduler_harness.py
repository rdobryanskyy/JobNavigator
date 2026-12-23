"""Harness of the T26 tests: the scheduled jobs, a fake Telegram and finished Submissions.

Contract of backend.scheduler that the T26 tests fix (no arguments, async, job ids in brackets):
  run_apply_unattended()     [apply_unattended]    resume_paused, then run_unattended one time
  run_apply_notifications()  [apply_notifications] per account: one notification for each result
                             and for each automatic stop of Unattended Mode
  run_apply_reconcile()      [apply_reconcile]     per account, daily: JobRun `apply_reconcile`,
                             `failed` if a finished Submission has no correct copy
The fake replaces `notifier.telegram._send_message`, thus the notifier must send through it.
"""
import importlib
import sys
from datetime import timedelta

import httpx

from backend.accounts import context as mt
from backend.accounts.settings import put_setting
from backend.tests.apply_fixtures import (
    make_job,
    make_package,
    make_snapshot,
    make_submission,
)
from backend.tests.apply_preparation_harness import models

OWNER_CHAT, MEMBER_CHAT = "111", "222"
COMPANY, TITLE = "Nordlicht Robotics GmbH", "Senior Backend Engineer"
FORM_URL = "https://boards.greenhouse.io/nordlichtrobotics/jobs/5550123"
ANSWER, CONFIRMATION = "65000 EUR", "Thank you for your application to Nordlicht Robotics."
DETAIL = "Nordlicht Robotics shows a CAPTCHA on the Greenhouse form."
# No text, log or summary can have these: company, title, link, answer, document, system
SECRETS = ("nordlicht", "robotics", "backend engineer", "senior", "65000", "salary",
           "greenhouse", "personio", "captcha", "http", "://", "www.", "thank you for your")
FINISHED = ("confirmed", "unconfirmed", "failed", "handoff")
_REASONS = {"failed": "technical_failure", "handoff": "captcha_or_login",
            "cancelled": "content_changed"}
_PACKAGE = {"confirmed": "submitted", "unconfirmed": "unconfirmed", "failed": "handoff",
            "handoff": "handoff", "cancelled": "preparing", "queued": "approved",
            "running": "approved", "clicking": "approved"}


def clear_running():
    """No run of an earlier test stays open. Use it as an autouse fixture."""
    running = importlib.import_module("backend.job_monitor")._running
    running.clear()
    yield
    running.clear()


async def job(name):
    """One firing of a scheduled job, with no account context, as APScheduler does it."""
    function = getattr(importlib.import_module("backend.scheduler"), name)
    with mt.no_account_context():
        await function()


def restart(monkeypatch):
    """New modules of the scheduler and the notifications: all their memory is gone."""
    import backend
    import backend.apply
    for parent, name in ((backend, "scheduler"), (backend.apply, "notifications")):
        full = f"{parent.__name__}.{name}"
        if full in sys.modules:
            monkeypatch.setattr(parent, name, sys.modules[full], raising=False)
            monkeypatch.delitem(sys.modules, full)
    importlib.import_module("backend.job_monitor")._running.clear()


class Telegram:
    """Records each message. `mode`: ok, refuses (returns False) or raises."""

    def __init__(self, monkeypatch):
        self.sent, self.mode, self.broken_chats = [], "ok", set()
        telegram = importlib.import_module("backend.notifier.telegram")

        async def send(chat_id, text, reply_markup=None, parse_mode="HTML", token=None):
            if self.mode == "raises" or chat_id in self.broken_chats:
                raise httpx.ConnectError("Telegram is down")
            self.sent.append((chat_id, text, reply_markup))
            return self.mode == "ok"

        async def no_network(_transport, request):
            raise AssertionError("a test must not send a request")

        monkeypatch.setattr(telegram, "_send_message", send)
        monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", no_network)

    def texts(self, chat=None):
        return [text for chat_id, text, _ in self.sent if chat in (None, chat_id)]


def chat(db, account_id, chat_id):
    put_setting(db, "telegram_chat_id", chat_id, account_id=account_id)
    put_setting(db, "telegram_enabled", "true", account_id=account_id)
    db.commit()


def accounts(db):
    """(owner id, member id), each with its own chat."""
    account = models().Account
    owner = db.query(account).filter(account.role == "owner").one()
    member = account(name="Partner", role="member")
    db.add(member)
    db.commit()
    chat(db, None, OWNER_CHAT)
    chat(db, member.id, MEMBER_CHAT)
    return owner.id, member.id


def submission(db, status, *, mode="approval", company=COMPANY, title=TITLE, copy=True, **kw):
    """A Submission in `status` with its package and its copy, finished one hour ago."""
    moment = models().utcnow() - timedelta(hours=1)
    finished = status not in ("queued", "running", "clicking")
    answers = [{"question_id": "salary", "text": "What is your salary expectation?",
                "value": ANSWER}]
    job_row = make_job(db, company=company, title=title, url=FORM_URL if company == COMPANY
                       else f"https://jobs.example.test/{company[:3]}")
    package = make_package(db, job_row, company=company, company_key=company.lower(),
                           title=title, status=_PACKAGE[status], form_url=FORM_URL,
                           answers=answers, reason_code=_REASONS.get(status))
    snapshot = make_snapshot(db, package, answers=answers, form_url=FORM_URL) if copy else None
    values = {"mode": mode, "status": status, "attempt": 1, "reason_code": _REASONS.get(status),
                  "reason_detail": DETAIL if status in _REASONS else None,
                  "confirmation_text": CONFIRMATION if status == "confirmed" else None,
                  "approved_at": moment if mode == "approval" else None, "started_at": moment,
                  "finished_at": moment if finished else None}
    return make_submission(db, package, snapshot, **{**values, **kw})


def state(db):
    """All the values that a notification or a reconcile must not change."""
    db.expire_all()
    with mt.unscoped():
        rows = db.query(models().Submission).all()
        packages = db.query(models().ApplicationPackage).all()
        return (sorted((str(r.id), r.status, r.reason_code, str(r.finished_at),
                        str(r.snapshot_id), r.snapshot_sha256) for r in rows),
                sorted((str(p.id), p.status, p.reason_code, str(p.copies_purged_at))
                       for p in packages))


def runs(db, job_type):
    """{account id: [JobRun]} across the accounts."""
    db.expire_all()
    run = models().JobRun
    with mt.unscoped():
        rows = db.query(run).filter(run.job_type == job_type).all()
    found = {}
    for row in rows:
        found.setdefault(row.account_id, []).append(row)
    return found


def assert_neutral(*texts):
    for text in texts:
        for secret in SECRETS:
            assert secret not in (text or "").lower(), f"{secret!r} in {text!r}"
