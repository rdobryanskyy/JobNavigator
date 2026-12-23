"""automatic-application T38: the queue and the stop on a real PostgreSQL 16.

Sources: spec §5 (AC-13, AC-15, AC-21, AC-30), spec §6, sad.md §10 QG-2 and QG-3, ADR-0002.

Each worker is a real operating system process (apply_queue_worker.py). The kill is a real
SIGKILL. The employer is the local form server, and it counts the applications. The 2 minute
pause uses the clock file, not a wait.

The tests run only when TEST_PG_URL names a temporary PostgreSQL 16. They refuse the database
`jobnavigator`. They need a local Chromium.
"""
import os
import signal
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from backend.accounts import context as mt
from backend.apply import sending
from backend.tests.apply_fixtures import make_apply_settings
from backend.tests.apply_form_server import FormServer
from backend.tests.apply_submit_harness import _queue, _rows, _state, pg_db  # noqa: F401
from backend.tests.test_apply_worker_loop import NOW, PG_URL, chromium_present  # noqa: F401

pytestmark = pytest.mark.chromium

ROOT = Path(__file__).resolve().parents[3]
WORKER = "backend.tests.integration.apply_queue_worker"
PAUSE = 120   # seconds (spec §6)
WAIT = 45     # the maximum of one wait; the start of a process and of Chromium is in it


# ── The database ─────────────────────────────────────────────────────────────

def _refuse_real_database(url):
    """Fail for the database of the app. No write occurs before this check."""
    parsed = make_url(url)
    names = [parsed.database or parsed.username or "", str(parsed.query.get("dbname", ""))]
    if any(name.lower() == "jobnavigator" for name in names):
        pytest.fail("TEST_PG_URL names the database of the app. Use a temporary database.")
    engine = create_engine(url)
    try:
        with engine.connect() as conn:   # a service file or an env variable can change the name
            name = conn.scalar(text("SELECT current_database()"))
    finally:
        engine.dispose()
    if name.lower() == "jobnavigator":
        pytest.fail("TEST_PG_URL connects to the database of the app.")


@pytest.fixture
def temporary_database():
    if not PG_URL:
        pytest.skip("TEST_PG_URL is not set (a temporary PostgreSQL 16)")
    _refuse_real_database(PG_URL)


# ── Processes and sites ──────────────────────────────────────────────────────

def _descendants(pid):
    table = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True,
                           check=True, timeout=10).stdout
    pairs = [tuple(map(int, line.split())) for line in table.splitlines()]
    found = [pid]
    for parent in found:
        found += [child for child, of in pairs if of == parent]
    return found[1:]


class Process:
    def __init__(self, folder, name, schema, **env):
        self.folder, self.name = folder, name
        with open(folder / f"{name}.log", "wb") as log:
            self.popen = subprocess.Popen(
                [sys.executable, "-m", WORKER, schema, str(folder), name], cwd=ROOT,
                env={**os.environ, "TEST_PG_URL": PG_URL, **env},
                stdout=log, stderr=subprocess.STDOUT)

    @property
    def events(self):
        path = self.folder / f"{self.name}.events"
        return path.read_text().split() if path.exists() else []

    @property
    def steps(self):
        return [event for event in self.events if event != "round"]

    @property
    def rounds(self):
        return self.events.count("round")

    def log(self):
        return (self.folder / f"{self.name}.log").read_text()[-3000:]

    def kill(self):
        """A real SIGKILL of the worker process only."""
        assert self.popen.poll() is None, self.log()
        self.popen.send_signal(signal.SIGKILL)
        assert self.popen.wait(timeout=10) == -signal.SIGKILL

    def cleanup(self):
        children = _descendants(self.popen.pid) if self.popen.poll() is None else []
        self.popen.kill()
        self.popen.wait(timeout=10)
        for pid in children:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


class Queue:
    """The schema of one test, its clock, its processes and its sites."""

    def __init__(self, db, folder):
        self.db, self.folder = db, folder
        self.schema = db.scalar(text("SELECT current_schema()"))
        db.commit()
        self.processes, self.sites = [], []
        self.set_clock(0)

    def set_clock(self, seconds):
        new = self.folder / "clock.new"
        new.write_text(str(seconds))
        os.replace(new, self.folder / "clock")

    def site(self):
        self.sites.append(FormServer())
        return self.sites[-1]

    def submission(self, *, minutes=0, **kw):
        """(id, site) of a queued Submission with its own site."""
        site = self.site()
        return _queue(self.db, site, minutes=minutes, **kw), site

    def worker(self, **env):
        env.setdefault("JN_ROUND_SECONDS", "0.1")
        name = f"w{len(self.processes)}"
        self.processes.append(Process(self.folder, name, self.schema, **env))
        return self.processes[-1]

    def release(self):
        (self.folder / "release").touch()

    def until(self, condition, what, timeout=WAIT):
        end = time.monotonic() + timeout
        while not condition():
            dead = [p for p in self.processes if p.popen.poll() not in (None, -signal.SIGKILL)]
            assert not dead, f"a worker ended: {dead[0].log()}"
            assert time.monotonic() < end, (
                f"no {what} after {timeout} s\n" + "\n".join(p.log() for p in self.processes))
            time.sleep(0.05)

    def rounds(self, process, count=5):
        """The process works for `count` more rounds."""
        target = process.rounds + count
        self.until(lambda: process.rounds >= target, f"{count} rounds of {process.name}")


@pytest.fixture
def queue(temporary_database, chromium_present, pg_db, tmp_path):   # noqa: F811
    found = Queue(pg_db, tmp_path)
    try:
        yield found
    finally:
        for process in found.processes:
            process.cleanup()
        for site in found.sites:
            site.close()


def _status(submission_id):
    return _rows(submission_id)[0].status


def _times(submission_id):
    """(start, end) in seconds after NOW, from the record."""
    row = _rows(submission_id)[0]
    return tuple((moment - NOW).total_seconds() for moment in (row.started_at, row.finished_at))


# ── Two workers: one Submission at a time, with the pause (AC-13, spec §6) ───

def test_two_workers_send_one_at_a_time_with_a_pause_of_two_minutes(queue):
    (first, site_1), (second, site_2), (third, site_3) = (
        queue.submission(minutes=n) for n in range(3))
    holder = queue.worker(JN_HOLD="fill")
    queue.until(lambda: "fill" in holder.steps, "start of the first Submission")
    standby = queue.worker(JN_HOLD="fill")
    queue.until(lambda: standby.rounds or standby.steps, "start of the second worker")
    assert standby.steps == []
    queue.rounds(standby, 10)

    assert standby.steps == []   # it has no lock, thus it touches no row
    assert [_status(i) for i in (first, second, third)] == ["running", "queued", "queued"]
    assert _rows(first)[0].attempt == 1

    queue.release()
    queue.until(lambda: _status(first) == "confirmed", "result of the first Submission")
    for number, (before, after) in enumerate([(first, second), (second, third)], start=1):
        end = _times(before)[1]
        queue.set_clock(end + PAUSE - 1)
        queue.rounds(holder)
        queue.rounds(standby)
        assert _status(after) == "queued", f"Submission {number + 1} started in the pause"
        queue.set_clock(end + PAUSE)
        queue.until(lambda after=after: _status(after) == "confirmed", "start after the pause")
        assert _times(after)[0] - end >= PAUSE

    assert standby.steps == []
    assert [len(site.applications) for site in (site_1, site_2, site_3)] == [1, 1, 1]


# ── SIGKILL in `clicking` (AC-21, QG-2) ──────────────────────────────────────

@pytest.mark.parametrize("step, received", [("recognize", 1), ("submit", 0)],
                         ids=["after-the-click", "before-the-click"])
def test_a_killed_worker_in_clicking_never_sends_again(queue, step, received):
    killed, site = queue.submission()
    other, other_site = queue.submission(minutes=1)
    first = queue.worker(JN_HOLD=step)
    queue.until(lambda: step in first.steps and len(site.applications) == received,
                f"worker at {step}")
    assert _status(killed) == "clicking"

    first.kill()
    queue.release()   # the new process must not wait, thus a second send can occur
    assert _status(killed) == "clicking"
    restarted = queue.worker()
    queue.until(lambda: _status(killed) not in ("clicking", "running"), "result after the restart")

    assert len(site.applications) == received
    assert _state(killed)[0] == "unconfirmed"
    assert _rows(killed)[0].attempt == 1
    assert restarted.steps == []   # it opened no form

    queue.set_clock(10 * PAUSE)
    queue.until(lambda: _status(other) == "confirmed", "the next Submission")
    queue.rounds(restarted)

    assert _status(killed) == "unconfirmed"
    assert len(site.applications) == received
    assert len(other_site.applications) == 1


# ── SIGKILL before the click (AC-30) ─────────────────────────────────────────

def test_a_worker_that_is_killed_two_times_before_the_click_leaves_a_handoff(queue):
    submission, site = queue.submission()
    for attempt in (1, 2):
        process = queue.worker(JN_HOLD="fill")
        queue.until(lambda p=process: "fill" in p.steps, f"try {attempt}")
        assert (_status(submission), _rows(submission)[0].attempt) == ("running", attempt)
        process.kill()

    last = queue.worker()
    queue.until(lambda: _status(submission) != "running", "result of the third process")

    assert _state(submission) == ("failed", "technical_failure", "handoff")
    assert last.steps == []   # no third try
    assert site.applications == []


# ── Stop with a full queue (AC-15, QG-3) ─────────────────────────────────────

def test_a_stop_with_a_full_queue_starts_no_new_submission(queue):
    with mt.use_account(mt.current_account.get()):
        make_apply_settings(queue.db, unattended_enabled_at=NOW - timedelta(hours=2),
                            daily_limit=10)
    running = queue.submission()
    approved = [queue.submission(minutes=n) for n in (1, 2)]
    unattended = [queue.submission(minutes=n, mode="unattended", approved_at=None)
                  for n in (3, 4)]
    waiting = approved + unattended
    # The sleep of production, thus the 5 seconds are those of the real poll interval
    process = queue.worker(JN_HOLD="fill", JN_ROUND_SECONDS="")
    queue.until(lambda: "fill" in process.steps, "start of the first Submission")

    sending.stop_sending(queue.db, now=NOW)

    for submission, _ in unattended:
        assert _state(submission)[:2] == ("cancelled", "sending_stopped")
    assert [_status(i) for i, _ in approved] == ["queued", "queued"]   # AC-15: they stay
    queue.release()
    queue.until(lambda: _status(running[0]) == "confirmed", "result of the running Submission")
    steps = list(process.steps)

    queue.set_clock(10 * PAUSE)   # without the stop, the next one can start now
    rounds = process.rounds
    time.sleep(5)

    assert process.rounds >= rounds + 2   # the worker was active in this time
    assert process.steps == steps
    assert [_rows(i)[0].started_at for i, _ in waiting] == [None] * 4
    assert [len(site.applications) for _, site in [running] + waiting] == [1, 0, 0, 0, 0]

    sending.resume_sending(queue.db)   # control: the queue was ready to go
    queue.until(lambda: _status(approved[0][0]) == "confirmed", "start after the resume")
    assert [_status(i) for i, _ in unattended] == ["cancelled", "cancelled"]


# ── The guard of the database ────────────────────────────────────────────────

@pytest.mark.parametrize("url", [
    "postgresql://u:p@127.0.0.1:1/jobnavigator",
    "postgresql://u:p@127.0.0.1:1/JobNavigator",
    "postgresql://jobnavigator:p@127.0.0.1:1",
    "postgresql://u:p@127.0.0.1:1/postgres?dbname=JOBNAVIGATOR",
])
def test_the_database_of_the_app_is_refused_without_a_connection(url, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "create_engine",
                        lambda *args, **kwargs: pytest.fail("the guard opened a connection"))

    with pytest.raises(pytest.fail.Exception, match="database of the app"):
        _refuse_real_database(url)
