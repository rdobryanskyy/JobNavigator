"""automatic-application T22: the worker loop, the lock, the heartbeat, form reading, the browser.

Sources: ADR-0001, ADR-0002, sad.md Flow 3 and §7, events.md `form_read_requested`, AC-30.

Contract that these tests fix:
  worker.Worker(lock, *, clock=utcnow, sleep=asyncio.sleep, get_adapter=..., job_timeout=...)
      lock: acquire() -> bool (does not wait), check() -> bool (still held), release()
  await worker.run(stop)          returns when `stop` is set or the lock is lost
  await worker_module.serve(worker)   `run` with SIGTERM as the stop signal
  worker.AdvisoryLock(engine)     the lock of PostgreSQL, on its own connection
  await browser.run_job(job, *, timeout)   -> `await job(page)` in a new Chromium
      browser.py has the module name `async_playwright`.

No test waits for the poll interval: the clock and the sleep are injected. No request leaves the
machine. The PostgreSQL tests run only when TEST_PG_URL names a temporary PostgreSQL 16.
"""
import asyncio
import gc
import importlib
import logging
import os
import signal
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, text

from backend.accounts import context as mt
from backend.tests.apply_fixtures import (
    make_job,
    make_package,
    make_snapshot,
    make_submission,
)
from backend.tests.apply_form_server import FormServer

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
PG_URL = os.getenv("TEST_PG_URL")
STRUCTURE = {"questions": [{"question_id": "first_name", "text": "SecretQuestion",
                            "required": True, "options": []}], "consents": []}
_PUBLIC_IP = "93.184.216.34"


def _worker_module():
    return importlib.import_module("backend.apply.worker")


def _browser_module():
    return importlib.import_module("backend.apply.browser")


def _models():
    return importlib.import_module("backend.models.db")


def _adapter_error(reason):
    from backend.apply.adapters.base import AdapterError

    return AdapterError(reason)


def _utc(moment):
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


@pytest.fixture(autouse=True)
def _no_dns(monkeypatch):
    """The names of the invented employer hosts have a public address. No DNS request."""
    real = socket.getaddrinfo

    def fake(host, port, *args, **kwargs):
        if str(host).endswith((".example.test", "greenhouse.io")):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (_PUBLIC_IP, port or 0))]
        return real(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake)


class FakeLock:
    """The test lock. A loop that never sleeps reaches the limit of `check`."""

    def __init__(self, free=True):
        self.free, self.held = free, False
        self.acquired = self.released = self.checks = 0

    def acquire(self):
        self.acquired += 1
        self.held = self.free
        return self.held

    def check(self):
        self.checks += 1
        assert self.checks < 2000, "the loop does not sleep"
        return self.held

    def release(self):
        self.released += 1
        self.held = False


class Loop:
    """The injected clock and sleep. The stop signal comes after `rounds` sleeps."""

    def __init__(self, rounds=10, on_sleep=None):
        self.now, self.rounds, self.on_sleep = NOW, rounds, on_sleep
        self.delays = []
        self.stop = asyncio.Event()

    def clock(self):
        return self.now

    async def sleep(self, seconds):
        self.delays.append(seconds)
        self.now += timedelta(seconds=seconds)
        if self.on_sleep:
            self.on_sleep(len(self.delays))
        if len(self.delays) >= self.rounds:
            self.stop.set()
        await asyncio.sleep(0)


class Reader:
    """A fake adapter. `answer` is the result of each read, or a function of the URL."""

    def __init__(self, answer=STRUCTURE):
        self.answer = answer
        self.calls = []      # URLs, in the order of the reads
        self.accounts = {}   # URL -> account of the context at the time of the read
        self.systems = []

    def __call__(self, ats):
        self.systems.append(ats)
        return self

    async def read_form(self, url):
        self.calls.append(url)
        self.accounts[url] = mt.current_account.get()
        result = self.answer(url) if callable(self.answer) else self.answer
        if asyncio.iscoroutine(result):
            result = await result
        if isinstance(result, BaseException):
            raise result
        return result


def _worker(loop, lock=None, reader=None, **kw):
    if reader is not None:
        kw["get_adapter"] = reader
    return _worker_module().Worker(lock or FakeLock(), clock=loop.clock, sleep=loop.sleep, **kw)


async def _run(worker, loop):
    """The worker process has no account context of its own."""
    with mt.no_account_context():
        await asyncio.wait_for(worker.run(loop.stop), 5)


def _request(db, name="acme", minutes=0, **kw):
    """The id and URL of a package that asks for a form reading."""
    url = kw.pop("form_url", f"https://{name}.example.test/jobs/1")
    values = {"status": "preparing", "form_url": url, "form_source": "pasted", "ats": "greenhouse",
              "form_read_status": "requested",
              "form_requested_at": NOW - timedelta(hours=1) + timedelta(minutes=minutes)}
    package = make_package(db, make_job(db), **{**values, **kw})
    return package.id, url


def _package(package_id):
    m = _models()
    with mt.unscoped(), m.SessionLocal() as session:
        return session.get(m.ApplicationPackage, package_id)


def _state():
    m = _models()
    with m.SessionLocal() as session:
        return session.get(m.ApplyWorkerState, 1)


def _other_account(db):
    m = _models()
    other = m.Account(name="Other", role="member", color=m.ACCOUNT_COLORS[1])
    db.add(other)
    db.commit()
    return other.id


# ── The lock ─────────────────────────────────────────────────────────────────

async def test_worker_without_the_lock_changes_no_row(test_db):
    first, _ = _request(test_db)
    stale, _ = _request(test_db, "stale", form_read_status="reading", form_read_attempts=2)
    test_db.close()
    loop, lock, reader = Loop(), FakeLock(free=False), Reader()

    await _run(_worker(loop, lock, reader), loop)

    assert reader.calls == []
    assert (_package(first).form_read_status, _package(first).form_read_attempts) == ("requested", 0)
    assert _package(stale).form_read_status == "reading"
    assert _state() is None   # no heartbeat of a worker that does not work
    assert lock.acquired > 1 and len(loop.delays) == loop.rounds   # it waits, with a sleep


async def test_waiting_worker_starts_when_the_lock_is_free(test_db):
    package_id, _ = _request(test_db)
    test_db.close()
    lock = FakeLock(free=False)
    loop = Loop(on_sleep=lambda n: setattr(lock, "free", n >= 3))

    await _run(_worker(loop, lock, Reader()), loop)

    assert _package(package_id).form_read_status == "done"
    assert lock.released == 1


async def test_lost_lock_stops_the_worker_without_a_new_lock(test_db):
    _request(test_db, "first")
    second, second_url = _request(test_db, "second", minutes=1)
    test_db.close()
    loop, lock = Loop(rounds=50), FakeLock()

    def lose(url):
        lock.held = False
        return STRUCTURE

    reader = Reader(lose)

    await _run(_worker(loop, lock, reader), loop)

    assert second_url not in reader.calls
    assert _package(second).form_read_status == "requested"
    assert lock.acquired == 1
    assert not loop.stop.is_set()   # the worker stopped because of the lock


async def test_worker_waits_for_the_tables(test_db):
    engine = _models().engine
    tables = [_models().ApplyWorkerState.__table__, _models().ApplicationPackage.__table__]
    test_db.close()
    for table in tables:
        table.drop(engine)

    def migrate(n):
        if n == 3:   # the backend makes the tables
            for table in reversed(tables):
                table.create(engine)

    loop = Loop(on_sleep=migrate)

    await _run(_worker(loop, reader=Reader()), loop)

    assert len(loop.delays) == loop.rounds
    assert _state() is not None


# ── Heartbeat and poll ───────────────────────────────────────────────────────

async def test_idle_worker_polls_each_one_to_two_seconds_and_writes_the_heartbeat(test_db):
    m = _models()
    finished = NOW - timedelta(minutes=5)
    test_db.add(m.ApplyWorkerState(id=1, last_submission_finished_at=finished))
    test_db.commit()
    test_db.close()
    seen, ages = set(), []

    def look(n):
        last_seen = _state().last_seen_at
        assert last_seen is not None, "no heartbeat"
        seen.add(_utc(last_seen))
        ages.append(loop.now - _utc(last_seen))

    loop = Loop(rounds=120, on_sleep=look)

    await _run(_worker(loop, reader=Reader()), loop)

    assert all(1 <= delay <= 2 for delay in loop.delays)
    assert max(ages) <= timedelta(seconds=60)   # the dashboard warns after 60 s
    assert 2 <= len(seen) <= loop.rounds // 2   # not a write in each round
    assert _utc(_state().last_submission_finished_at) == finished


# ── Form reading ─────────────────────────────────────────────────────────────

async def test_form_reading_saves_the_structure_one_time_oldest_first(test_db):
    newer, newer_url = _request(test_db, "newer", minutes=5)
    older, older_url = _request(test_db, "older")
    test_db.close()
    loop, reader = Loop(), Reader()

    await _run(_worker(loop, reader=reader), loop)

    assert reader.calls == [older_url, newer_url]
    assert set(reader.systems) == {"greenhouse"}
    for package_id in (older, newer):
        row = _package(package_id)
        assert (row.form_read_status, row.form_read_attempts) == ("done", 1)
        assert (row.form_structure, row.reason_code) == (STRUCTURE, None)
        assert row.status == "preparing"   # the backend decides the next state


async def test_each_row_is_read_in_the_account_of_its_owner(test_db):
    owner_id = mt.current_account.get()
    other_id = _other_account(test_db)
    mine, my_url = _request(test_db, "mine")
    with mt.use_account(other_id):
        theirs, their_url = _request(test_db, "theirs", minutes=1)
    test_db.close()
    loop, reader = Loop(), Reader()

    await _run(_worker(loop, reader=reader), loop)

    assert reader.accounts == {my_url: owner_id, their_url: other_id}
    assert [_package(i).form_read_status for i in (mine, theirs)] == ["done", "done"]
    assert _package(theirs).account_id == other_id


@pytest.mark.parametrize("failure,reasons", [
    (lambda url: _adapter_error("technical_failure"), {"technical_failure"}),
    (lambda url: RuntimeError("boom"), {"technical_failure", "form_unreadable"}),
], ids=["adapter-error", "unexpected-error"])
async def test_form_that_fails_two_times_is_failed_with_a_reason(test_db, failure, reasons):
    package_id, _ = _request(test_db)
    test_db.close()
    loop, reader = Loop(), Reader(failure)

    await _run(_worker(loop, reader=reader), loop)

    row = _package(package_id)
    assert len(reader.calls) == 2
    assert (row.form_read_status, row.form_read_attempts) == ("failed", 2)
    assert row.reason_code in reasons
    assert row.form_structure is None


@pytest.mark.parametrize("reason", ["captcha_required", "login_required",
                                    "form_structure_unknown", "channel_unsupported"])
async def test_form_that_cannot_be_read_keeps_the_reason_of_the_adapter(test_db, reason):
    package_id, _ = _request(test_db)
    test_db.close()
    loop, reader = Loop(), Reader(lambda url: _adapter_error(reason))

    await _run(_worker(loop, reader=reader), loop)

    row = _package(package_id)
    assert (row.form_read_status, row.reason_code) == ("failed", reason)
    assert 1 <= len(reader.calls) <= 2


@pytest.mark.parametrize("ats", ["greenhouse", "workday", None])
async def test_system_without_a_confirmed_adapter_gives_a_reason(test_db, ats):
    """The real registry: CONFIRMED_SYSTEMS is empty."""
    package_id, _ = _request(test_db, ats=ats,
                             form_url="https://boards.greenhouse.io/acme-test/jobs/1234567")
    test_db.close()
    loop = Loop()

    await _run(_worker(loop), loop)

    row = _package(package_id)
    assert (row.form_read_status, row.reason_code) == ("failed", "channel_unsupported")


@pytest.mark.parametrize("url", ["http://127.0.0.1:8000/api/settings", "file:///etc/passwd",
                                 "http://169.254.169.254/latest", None])
async def test_unsafe_form_url_is_never_read(test_db, url):
    package_id, _ = _request(test_db, form_url=url)
    test_db.close()
    loop, reader = Loop(), Reader()

    await _run(_worker(loop, reader=reader), loop)

    row = _package(package_id)
    assert reader.calls == []
    assert row.form_read_status == "failed"
    assert row.reason_code in ("channel_unsupported", "form_unreadable")


@pytest.mark.parametrize("answer", [
    lambda url: ValueError("bad row"),
    lambda url: {"questions": [object()], "consents": []},   # the database cannot save it
], ids=["read-raises", "save-raises"])
async def test_error_of_one_row_does_not_stop_the_other_accounts(test_db, answer):
    other_id = _other_account(test_db)
    bad, bad_url = _request(test_db, "bad")
    with mt.use_account(other_id):
        good, _ = _request(test_db, "good", minutes=1)
    test_db.close()
    loop = Loop()
    reader = Reader(lambda url: answer(url) if url == bad_url else STRUCTURE)

    await _run(_worker(loop, reader=reader), loop)

    assert _package(good).form_read_status == "done"
    assert _package(bad).form_read_status == "failed"
    assert _package(bad).reason_code is not None
    assert reader.calls.count(bad_url) <= 2
    assert len(loop.delays) == loop.rounds   # the loop continues, with its sleeps


async def test_a_temporary_dns_failure_gets_the_second_try(test_db, monkeypatch):
    package_id, _ = _request(test_db)
    test_db.close()
    answers, resolve = [socket.gaierror(socket.EAI_AGAIN, "try again")], socket.getaddrinfo

    def flaky(*args, **kwargs):
        if answers:
            raise answers.pop()
        return resolve(*args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", flaky)
    loop, reader = Loop(), Reader()

    await _run(_worker(loop, reader=reader), loop)

    row = _package(package_id)
    assert (row.form_read_status, row.form_read_attempts, row.reason_code) == ("done", 2, None)


async def test_a_dns_failure_that_stays_is_a_technical_failure(test_db, monkeypatch):
    package_id, _ = _request(test_db)
    test_db.close()

    def fail(*args, **kwargs):
        raise socket.gaierror(socket.EAI_AGAIN, "try again")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    loop = Loop()

    await _run(_worker(loop, reader=Reader()), loop)

    row = _package(package_id)
    assert (row.form_read_status, row.reason_code) == ("failed", "technical_failure")


async def test_a_new_link_during_the_start_of_a_try_is_not_lost(test_db, monkeypatch):
    """The backend saves a new link between the look at the row and the start of the try."""
    package_id, old_url = _request(test_db, "old")
    test_db.close()
    module, m = _worker_module(), _models()
    new_url, changed = "https://new.example.test/jobs/1", []

    def change(conn, cursor, statement, *args):
        if statement.startswith("UPDATE application_packages") and not changed:
            changed.append(True)
            conn.exec_driver_sql("UPDATE application_packages SET form_url = ?", (new_url,))

    event.listen(m.engine, "before_cursor_execute", change)
    try:
        started = module._start_attempt(package_id)
    finally:
        event.remove(m.engine, "before_cursor_execute", change)

    assert changed
    assert started is None or started[0] == new_url
    assert _package(package_id).form_url == new_url


async def test_read_that_does_not_end_has_a_maximum_time(test_db):
    package_id, _ = _request(test_db)
    test_db.close()
    loop, reader = Loop(), Reader(lambda url: asyncio.Event().wait())

    await _run(_worker(loop, reader=reader, job_timeout=0.05), loop)

    row = _package(package_id)
    assert (row.form_read_status, row.reason_code) == ("failed", "technical_failure")
    assert len(reader.calls) == 2


@pytest.mark.parametrize("attempts,calls,result", [(1, 1, "done"), (2, 0, "failed")])
async def test_reading_that_a_restart_stopped_has_two_tries_in_total(test_db, attempts, calls,
                                                                     result):
    package_id, _ = _request(test_db, form_read_status="reading", form_read_attempts=attempts)
    test_db.close()
    loop, reader = Loop(), Reader()

    await _run(_worker(loop, reader=reader), loop)

    row = _package(package_id)
    assert (len(reader.calls), row.form_read_status, row.form_read_attempts) == (calls, result, 2)
    assert row.reason_code == (None if result == "done" else "technical_failure")


async def test_attempt_is_saved_and_no_transaction_is_open_during_the_read(test_db):
    package_id, _ = _request(test_db)
    test_db.close()
    engine, open_transactions, during = _models().engine, [0], {}

    def count(step):
        return lambda *args: open_transactions.__setitem__(0, open_transactions[0] + step)

    for name, step in (("begin", 1), ("commit", -1), ("rollback", -1)):
        event.listen(engine, name, count(step))

    def look(url):
        during["open"] = open_transactions[0]
        row = _package(package_id)
        during["row"] = (row.form_read_status, row.form_read_attempts)
        return STRUCTURE

    loop = Loop()

    await _run(_worker(loop, reader=Reader(look)), loop)

    assert during == {"open": 0, "row": ("reading", 1)}


async def test_queued_submission_is_not_sent_by_this_task(test_db, fake_chromium):
    m = _models()
    package = make_package(test_db, make_job(test_db), status="approved")
    submission_id = make_submission(test_db, package, make_snapshot(test_db, package)).id
    test_db.close()
    loop = Loop()

    await _run(_worker(loop, reader=Reader()), loop)

    with m.SessionLocal() as session:
        row = session.get(m.Submission, submission_id)
        assert (row.status, row.attempt, row.started_at) == ("queued", 0, None)
    assert fake_chromium.browsers == []


async def test_log_has_ids_and_codes_only(test_db, caplog):
    secrets = {"company": "SecretCompany AG", "title": "SecretTitle",
               "answers": [{"value": "SecretAnswer"}]}
    failing, failing_url = _request(test_db, "secretlink", **secrets)
    passing, _ = _request(test_db, "secretother", minutes=1, **secrets)
    test_db.close()
    loop = Loop()
    reader = Reader(lambda url: RuntimeError(f"SecretText of SecretCompany at {url}")
                    if url == failing_url else STRUCTURE)
    caplog.set_level(logging.DEBUG)

    await _run(_worker(loop, reader=reader), loop)

    assert _package(failing).form_read_status == "failed"
    assert _package(passing).form_read_status == "done"
    assert str(failing) in caplog.text
    for secret in ("secretcompany", "secrettitle", "secretanswer", "secretquestion", "secrettext",
                   "secretlink", "secretother"):
        assert secret not in caplog.text.lower(), secret


# ── Browser ──────────────────────────────────────────────────────────────────

class _FakePage:
    async def close(self):
        pass

    def set_default_timeout(self, ms):
        pass

    set_default_navigation_timeout = set_default_timeout


class _FakeContext(_FakePage):
    async def new_page(self):
        return _FakePage()


class _FakeBrowser:
    def __init__(self):
        self.closed, self.contexts = False, []

    async def new_context(self, **kwargs):
        self.contexts.append(kwargs)
        return _FakeContext()

    async def close(self):
        self.closed = True


class FakeChromium:
    """Stands for `async_playwright()`, with `async with` and with `start()`."""

    def __init__(self):
        self.browsers, self.running, self.launch_error = [], 0, None
        self.chromium = self

    def __call__(self):
        return self

    async def start(self):
        self.running += 1
        return self

    async def stop(self):
        self.running -= 1

    async def __aenter__(self):
        return await self.start()

    async def __aexit__(self, *args):
        await self.stop()

    async def launch(self, **kwargs):
        if self.launch_error:
            raise self.launch_error
        self.browsers.append(_FakeBrowser())
        return self.browsers[-1]

    def assert_closed(self):
        assert [browser.closed for browser in self.browsers] == [True] * len(self.browsers)
        assert self.running == 0


@pytest.fixture
def fake_chromium(monkeypatch):
    fake = FakeChromium()
    try:
        module = _browser_module()
    except ImportError:
        return fake   # the test then fails on its own assertion or import
    monkeypatch.setattr(module, "async_playwright", fake)
    return fake


async def test_browser_job_gets_a_clean_context_and_the_browser_closes(fake_chromium):
    browser = _browser_module()

    async def job(page):
        return "result"

    assert await browser.run_job(job, timeout=5) == "result"
    assert await browser.run_job(job, timeout=5) == "result"

    assert len(fake_chromium.browsers) == 2
    for started in fake_chromium.browsers:
        (options,) = started.contexts
        assert options["service_workers"] == "block"
        assert options.get("storage_state") is None
    fake_chromium.assert_closed()


async def test_browser_closes_after_an_error_of_the_job(fake_chromium):
    browser = _browser_module()

    async def job(page):
        raise LookupError("job")

    with pytest.raises(LookupError):
        await browser.run_job(job, timeout=5)

    assert len(fake_chromium.browsers) == 1
    fake_chromium.assert_closed()


async def test_browser_closes_after_the_maximum_time(fake_chromium):
    browser = _browser_module()

    with pytest.raises(TimeoutError):
        await asyncio.wait_for(
            browser.run_job(lambda page: asyncio.Event().wait(), timeout=0.05), 5)

    assert len(fake_chromium.browsers) == 1
    fake_chromium.assert_closed()


async def test_failed_start_of_chromium_leaves_nothing_open(fake_chromium):
    browser = _browser_module()
    fake_chromium.launch_error = OSError("no Chromium")

    with pytest.raises(OSError):
        await browser.run_job(lambda page: asyncio.sleep(0), timeout=5)

    fake_chromium.assert_closed()


async def test_a_stop_during_the_start_of_playwright_leaves_no_driver(fake_chromium):
    browser = _browser_module()
    start = fake_chromium.start

    async def slow_start():
        result = await start()   # the driver process runs, but it is not ready
        await asyncio.sleep(0.1)
        return result

    fake_chromium.start = slow_start

    with pytest.raises(TimeoutError):
        await browser.run_job(lambda page: asyncio.sleep(0), timeout=0.01)

    fake_chromium.assert_closed()
    assert fake_chromium.browsers == []


async def test_an_error_that_nobody_reads_is_logged_without_its_text(test_db, caplog):
    """A stopped Playwright call leaves such an error, and its text has links and answers."""
    test_db.close()

    def leave_an_error(n):
        future = asyncio.get_running_loop().create_future()
        future.set_exception(RuntimeError("fill SecretAnswer"))
        del future
        gc.collect()

    lock = FakeLock()
    loop = Loop(rounds=10_000, on_sleep=lambda n: (
        leave_an_error(n), setattr(lock, "held", False)))   # the lost lock ends `serve`

    with mt.no_account_context():
        await asyncio.wait_for(_worker_module().serve(_worker(loop, lock, Reader())), 5)

    assert "RuntimeError" in caplog.text
    assert "SecretAnswer" not in caplog.text


@pytest.fixture
def sigterm():
    """Without a handler of the worker, SIGTERM must not stop pytest."""
    previous = signal.signal(signal.SIGTERM, lambda *args: None)
    yield lambda: os.kill(os.getpid(), signal.SIGTERM)
    signal.signal(signal.SIGTERM, previous)


async def test_stop_signal_closes_the_browser_and_ends_the_worker(test_db, fake_chromium, sigterm):
    browser = _browser_module()
    _request(test_db, "first")
    second, second_url = _request(test_db, "second", minutes=1)
    test_db.close()
    loop, lock = Loop(rounds=10_000), FakeLock()

    async def long_job(page):
        sigterm()
        await asyncio.Event().wait()

    reader = Reader(lambda url: browser.run_job(long_job, timeout=60))
    worker = _worker(loop, lock, reader, job_timeout=60)

    with mt.no_account_context():
        await asyncio.wait_for(_worker_module().serve(worker), 5)

    assert len(fake_chromium.browsers) == 1
    fake_chromium.assert_closed()
    assert lock.released == 1
    assert second_url not in reader.calls
    assert _package(second).form_read_status == "requested"


async def test_stop_signal_ends_an_idle_worker(test_db, sigterm):
    test_db.close()
    loop = Loop(rounds=10_000, on_sleep=lambda n: sigterm() if n == 2 else None)
    lock = FakeLock()
    worker = _worker(loop, lock, Reader())

    with mt.no_account_context():
        await asyncio.wait_for(_worker_module().serve(worker), 5)

    assert len(loop.delays) < 10
    assert lock.released == 1


@pytest.fixture
def chromium_present():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        path = Path(playwright.chromium.executable_path)
    if not path.exists():
        pytest.skip("no local Chromium")


@pytest.mark.chromium
def test_chromium_keeps_no_state_between_jobs_and_closes(chromium_present):
    browser = _browser_module()
    site = FormServer()
    started = []

    async def job(page):
        started.append(page.context.browser)
        await page.goto(site.url())
        before = await page.evaluate("[document.cookie, localStorage.getItem('account')]")
        await page.evaluate("document.cookie = 'account=1'; localStorage.setItem('account', '1')")
        return before

    async def two_jobs():
        return [await browser.run_job(job, timeout=30) for _ in range(2)]

    try:
        assert asyncio.run(two_jobs()) == [["", None], ["", None]]
    finally:
        site.close()
    assert [one.is_connected() for one in started] == [False, False]


@pytest.mark.chromium
def test_chromium_a_stopped_call_writes_no_answer_to_the_log(chromium_present, caplog):
    browser, module = _browser_module(), _worker_module()

    async def fill(page):
        await page.set_content("<input disabled>")
        await page.locator("input").fill("SecretAnswer")   # waits: the field is disabled

    async def stopped_job():
        asyncio.get_running_loop().set_exception_handler(module.log_error_type)
        with pytest.raises(TimeoutError):
            await browser.run_job(fill, timeout=3)
        gc.collect()
        await asyncio.sleep(0.1)

    asyncio.run(stopped_job())
    gc.collect()

    assert "SecretAnswer" not in caplog.text


# ── The lock of PostgreSQL ───────────────────────────────────────────────────

@pytest.fixture
def pg_engine():
    if not PG_URL:
        pytest.skip("TEST_PG_URL is not set")
    engine = create_engine(PG_URL)
    yield engine
    engine.dispose()


_HOLDER = """
import sys
from sqlalchemy import create_engine
from backend.apply.worker import AdvisoryLock

lock = AdvisoryLock(create_engine(sys.argv[1]))
print(lock.acquire(), flush=True)
sys.stdin.read()
"""


def test_postgres_second_worker_gets_no_lock_until_the_process_ends(pg_engine):
    lock = _worker_module().AdvisoryLock(pg_engine)
    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLDER, PG_URL], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True, cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "DATABASE_URL": "sqlite:///:memory:"})
    try:
        assert holder.stdout.readline().strip() == "True"
        assert lock.acquire() is False
    finally:
        holder.kill()   # no release: the process ends
        holder.wait(10)

    deadline = time.monotonic() + 10   # the server sees the closed connection
    while not lock.acquire():
        assert time.monotonic() < deadline, "the lock is not free"
    assert lock.check() is True
    second = _worker_module().AdvisoryLock(pg_engine)   # the same pool, a different connection
    assert second.acquire() is False
    lock.release()
    assert second.acquire() is True
    second.release()


def test_postgres_broken_connection_loses_the_lock(pg_engine):
    lock = _worker_module().AdvisoryLock(pg_engine)
    assert lock.acquire() is True

    with pg_engine.begin() as conn:
        ended = conn.execute(text(
            "SELECT pg_terminate_backend(pid, 5000) FROM pg_locks "
            "WHERE locktype = 'advisory' AND granted")).fetchall()

    assert len(ended) == 1
    assert lock.check() is False
    assert lock.check() is False   # no new connection that looks like a held lock
    lock.release()
