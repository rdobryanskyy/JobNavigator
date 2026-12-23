"""The `submitter` process: `python -m backend.apply.worker` (ADR-0001, ADR-0002).

One advisory lock of PostgreSQL lets one worker work for the whole install. Each row runs in the
account of its owner. No transaction stays open during a network or browser call. Logs have ids
and codes only.
"""
import asyncio
import logging
import signal
import sys
from datetime import timedelta

from sqlalchemy import select, text, update

from backend.accounts.context import unscoped, use_account
from backend.apply import submit_run, vacancy
from backend.apply.adapters import get_adapter as registry_adapter
from backend.apply.adapters.base import AdapterError
from backend.models import db as models
from backend.scraper._shared.url_safety import UnsafeURLError, assert_public_http_url_async

logger = logging.getLogger("jobnavigator.apply.worker")

LOCK_KEY = 0x6A6E6170   # the id of the advisory lock of the worker
POLL_SECONDS = 1.5
HEARTBEAT = timedelta(seconds=15)   # the dashboard warns after 60 s
JOB_TIMEOUT_SECONDS = 120
MAX_FORM_ATTEMPTS = 2   # as for a Submission (AC-30)
_PENDING = ("requested", "reading")


class AdvisoryLock:
    """The lock of the install, on its own connection. A broken connection loses it for good."""

    def __init__(self, engine):
        self._engine = engine
        self._conn = None

    def acquire(self) -> bool:
        """Does not wait."""
        conn = self._engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        try:
            held = conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY})
        except Exception:
            conn.close()
            raise
        if held:
            self._conn = conn
        else:
            conn.close()
        return bool(held)

    def check(self) -> bool:
        if self._conn is None:
            return False
        try:
            self._conn.scalar(text("SELECT 1"))
        except Exception as error:
            logger.error("the lock connection is broken: %s", type(error).__name__)
            self._discard()   # SQLAlchemy would connect again, without the lock
            return False
        return True

    def release(self) -> None:
        if self._conn is None:
            return
        try:
            self._conn.scalar(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
        except Exception as error:
            logger.warning("the lock release failed: %s", type(error).__name__)
            self._discard()
        else:
            self._conn.close()
            self._conn = None

    def execute(self, statement):
        """A committed write on the connection of the lock, thus never without the lock."""
        result = self._conn.execute(statement)
        self._conn.commit()
        return result

    def _discard(self) -> None:
        self._conn.invalidate()
        self._conn.close()
        self._conn = None


class Worker:
    def __init__(self, lock, *, clock=models.utcnow, sleep=asyncio.sleep,
                 get_adapter=registry_adapter, job_timeout: float = JOB_TIMEOUT_SECONDS,
                 read_vacancy=None):
        self._lock = lock
        self._clock = clock
        self._sleep = sleep
        self._get_adapter = get_adapter
        self._job_timeout = job_timeout
        self._beat_at = None
        self._can_send = read_vacancy is not None
        self._sender = submit_run.Sender(
            lock, clock=clock, get_adapter=get_adapter, read_vacancy=read_vacancy,
            job_timeout=job_timeout, supervise=self._supervise)

    async def run(self, stop: asyncio.Event) -> bool:
        """Work until `stop` is set (True) or the lock is lost (False)."""
        if not self._can_send:
            logger.warning("no source of the vacancy text: the worker sends no Submission")
        locked = False
        try:
            while not stop.is_set():
                try:
                    locked = locked or self._lock.acquire()
                    if locked:
                        if not self._lock.check():
                            return False
                        await self._round(stop)
                except Exception as error:   # for example, the tables do not exist yet
                    logger.warning("round failed: %s", type(error).__name__)
                if not stop.is_set():
                    await self._sleep(POLL_SECONDS)
            return True
        finally:
            self._lock.release()

    async def _round(self, stop) -> None:
        """One piece of work at most, thus each round has a sleep after it."""
        self._beat()
        request = _next_form_request()
        if request:
            with use_account(request.account_id):
                await self._read_form(request.id, stop)
            return
        await self._sender.run_next(stop)
        # T24: select the Unattended Submissions here.

    def _beat(self) -> None:
        now = self._clock()
        if self._beat_at and now - self._beat_at < HEARTBEAT:
            return
        with unscoped(), models.SessionLocal() as db:   # the row has no account
            state = db.get(models.ApplyWorkerState, 1) or models.ApplyWorkerState(id=1)
            state.last_seen_at = now
            db.add(state)
            db.commit()
        self._beat_at = now

    async def _read_form(self, package_id, stop) -> None:
        started = _start_attempt(package_id)
        if started is None:
            return
        url, ats, attempt = started
        reading = asyncio.create_task(self._fetch(package_id, ats, url))
        if await self._supervise(reading, stop) and self._lock.check():
            _finish_attempt(package_id, attempt, *reading.result())

    async def _fetch(self, package_id, ats, url) -> tuple:
        """(structure, None), or (None, reason code)."""
        try:
            async with asyncio.timeout(self._job_timeout):
                await assert_public_http_url_async(url)
                return await self._get_adapter(ats).read_form(url), None
        except UnsafeURLError as error:
            return None, submit_run.url_reason(error)
        except AdapterError as error:
            return None, error.reason_code
        except Exception as error:
            logger.warning("package %s: read error %s", package_id, type(error).__name__)
            return None, "technical_failure"

    async def _supervise(self, job: asyncio.Task, stop) -> bool:
        """Wait for `job` with the heartbeat. A stop or a lost lock cancels it (False)."""
        stopped = asyncio.create_task(stop.wait())
        try:
            while not job.done() and not stop.is_set() and self._lock.check():
                self._beat()
                await asyncio.wait({job, stopped}, timeout=HEARTBEAT.total_seconds(),
                                   return_when=asyncio.FIRST_COMPLETED)
        finally:
            stopped.cancel()
            if not job.done():
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)   # the browser closes
        return not job.cancelled()


def _next_form_request():
    """The oldest request of all accounts. A `reading` row is from a worker that stopped."""
    package = models.ApplicationPackage
    with unscoped(), models.SessionLocal() as db:
        return db.execute(
            select(package.id, package.account_id)
            .where(package.form_read_status.in_(_PENDING))
            .order_by(package.form_requested_at, package.id).limit(1)).first()


def _start_attempt(package_id):
    """Save the try before the read: (url, ats, try number). None: no read in this round."""
    package = models.ApplicationPackage
    with models.SessionLocal() as db:
        # Columns only: a row with bad JSON must not stop the queue.
        url, ats, attempts = db.execute(
            select(package.form_url, package.ats, package.form_read_attempts)
            .where(package.id == package_id)).one()
    if attempts >= MAX_FORM_ATTEMPTS:
        _update_form(package_id, _PENDING,
                     form_read_status="failed", reason_code="technical_failure")
        return None
    changed = _update_form(
        package_id, _PENDING, package.form_url.is_not_distinct_from(url),
        package.form_read_attempts == attempts,
        form_read_status="reading", form_read_attempts=attempts + 1)
    return (url, ats, attempts + 1) if changed else None   # None: the backend saved a new link


def _finish_attempt(package_id, attempt, structure, reason) -> None:
    """A technical failure goes back to the queue while a try is left."""
    if reason is None:
        try:
            _update_form(package_id, ("reading",), form_read_status="done",
                         form_structure=structure, reason_code=None)
            logger.info("package %s: form read", package_id)
            return
        except Exception as error:
            logger.warning("package %s: save error %s", package_id, type(error).__name__)
            reason = "technical_failure"
    if reason == "technical_failure" and attempt < MAX_FORM_ATTEMPTS:
        _update_form(package_id, ("reading",), form_read_status="requested")
    else:
        _update_form(package_id, ("reading",), form_read_status="failed", reason_code=reason)
    logger.info("package %s: form not read, try %s, %s", package_id, attempt, reason)


def _update_form(package_id, from_states, *conditions, **values) -> bool:
    """Change the row only if the backend did not change its read state in the meantime."""
    package = models.ApplicationPackage
    with models.SessionLocal() as db:
        changed = db.execute(
            update(package).where(package.id == package_id,
                                  package.form_read_status.in_(from_states), *conditions)
            .values(**values).execution_options(synchronize_session=False)).rowcount
        db.commit()
        return bool(changed)


def log_error_type(_loop, context: dict) -> None:
    """For an error that nobody reads, for example of a stopped Playwright call.

    The default handler logs its full text, and that text has links and answers.
    """
    logger.error("error in the background: %s", type(context.get("exception")).__name__)


async def serve(worker: Worker) -> bool:
    """`run` with SIGTERM (`docker compose stop`) as the stop signal."""
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(log_error_type)
    loop.add_signal_handler(signal.SIGTERM, stop.set)
    try:
        return await worker.run(stop)
    finally:
        loop.remove_signal_handler(signal.SIGTERM)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)   # its INFO lines have the links
    worker = Worker(AdvisoryLock(models.engine), read_vacancy=vacancy.read_vacancy)
    stopped = asyncio.run(serve(worker))
    sys.exit(0 if stopped else 1)   # 1: the lock is lost, the container starts again


if __name__ == "__main__":
    main()
