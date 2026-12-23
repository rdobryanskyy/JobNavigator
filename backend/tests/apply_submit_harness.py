"""Harness of test_apply_submit_run.py: the adapter, the lock, the rows and one life of a worker."""
import asyncio
import copy
import os
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, text

from backend.accounts import context as mt
from backend.apply import repo_settings
from backend.apply.adapters.greenhouse import GreenhouseAdapter
from backend.apply.domain.text import normalize_text
from backend.apply.worker import AdvisoryLock, Worker
from backend.models import db as models
from backend.tests.apply_fixtures import (
    make_job,
    make_package,
    make_snapshot,
    make_submission,
)
from backend.tests.test_apply_adapter_greenhouse_submit import (
    CV_PDF,
    LETTER_PDF,
    _content,
)
from backend.tests.test_apply_worker_loop import NOW, PG_URL, Loop

VACANCY = "Invented Test Engineer at Acme. We build invented things with Python."


class Crash(BaseException):
    """The process of the worker ends. No `except Exception` can stop it."""


def _structure() -> dict:
    content = _content()
    questions = [{name: q[name] for name in ("question_id", "text", "required", "options")}
                 for q in content["questions"]]
    consents = [{name: c[name] for name in ("consent_id", "text", "required")}
                for c in content["consents"]]
    return {"questions": questions, "consents": consents}


class Form:
    """The adapter and the vacancy of one test. `on(step, action)` runs `action` at a step.

    Steps in order: read_vacancy and read_form, fill, filled, submit (before the click),
    clicked, recognize, recognized.
    """

    def __init__(self):
        self.structure, self.vacancy = _structure(), ("open", VACANCY)
        self.steps, self._actions = [], {}
        self.page = None

    def on(self, step, action):
        self._actions[step] = action

    async def at(self, step):
        self.steps.append(step)
        action = self._actions.get(step)
        if action:
            result = action()
            if asyncio.iscoroutine(result):
                await result

    def count(self, step) -> int:
        return self.steps.count(step)

    async def read_vacancy(self, url):
        await self.at("read_vacancy")
        return self.vacancy

    def adapter(self, ats):
        form = self

        class Adapter(GreenhouseAdapter):
            async def _read_form(self, url):
                await form.at("read_form")
                return copy.deepcopy(form.structure)

            async def _fill(self, page, content):
                await form.at("fill")
                await super()._fill(page, content)
                await form.at("filled")

            async def _submit(self, page):
                form.page = page
                await form.at("submit")
                await super()._submit(page)
                await form.at("clicked")

            async def _recognize_confirmation(self, page):
                await form.at("recognize")
                result = await super()._recognize_confirmation(page)
                await form.at("recognized")
                return result

        return Adapter(confirmed=frozenset({"greenhouse"}))


class Lock(AdvisoryLock):
    """AdvisoryLock without PostgreSQL: the same connection attribute, no advisory lock."""

    def __init__(self):
        super().__init__(models.engine)
        self.held = True

    def acquire(self):
        self._conn = models.engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        return True

    def check(self):
        return self.held and self._conn is not None

    def release(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None


def _queue(db, site, *, minutes=0, package=None, snapshot=None, **submission):
    """The id of a queued Submission of a complete copy for the form of `site`."""
    content = _content()
    package = {"company": "Example GmbH", "status": "approved", "ats": "greenhouse",
               "form_url": site.url(), **(package or {})}
    row = make_package(db, make_job(db), **package)
    values = {"cv_pdf": CV_PDF, "cover_letter_pdf": LETTER_PDF, "answers": content["questions"],
              "consents": content["consents"], "job_text": normalize_text(VACANCY),
              "form_text": "invented form", "form_url": site.url(), **(snapshot or {})}
    copy_row = make_snapshot(db, row, **values)
    defaults = {"approved_at": NOW - timedelta(hours=1),
                "created_at": NOW - timedelta(hours=1) + timedelta(minutes=minutes)}
    return make_submission(db, row, copy_row, **{**defaults, **submission}).id


def _finished(db, status, minutes_ago, **kw):
    """An earlier Unattended Submission with a result."""
    package = make_package(db, make_job(db), status="handoff")
    moment = NOW - timedelta(minutes=minutes_ago)
    make_submission(db, package, None, mode="unattended", approved_at=None, status=status,
                    attempt=1, started_at=moment, finished_at=moment, **kw)


def _rows(submission_id):
    """(Submission, its package) as they are in the database."""
    with mt.unscoped(), models.SessionLocal() as db:
        submission = db.get(models.Submission, submission_id)
        return submission, db.get(models.ApplicationPackage, submission.package_id)


def _state(submission_id):
    """(status, reason code, state of the Application)."""
    submission, package = _rows(submission_id)
    return submission.status, submission.reason_code, package.status


def _tracker_rows() -> int:
    with mt.unscoped(), models.SessionLocal() as db:
        return db.query(models.Application).count()


def _write(model, row_id, **values):
    with mt.unscoped(), models.SessionLocal() as db:
        row = db.get(model, row_id)
        for name, value in values.items():
            setattr(row, name, value)
        db.commit()


def _as_owner(submission_id, change):
    """A change of the dashboard during a Submission, in the account of the owner."""
    def run():
        account_id = _rows(submission_id)[0].account_id
        with mt.use_account(account_id), models.SessionLocal() as db:
            change(db)
            db.commit()
    return run


def _block(db):
    repo_settings.add_blocklist_entry(db, name="Example AG", kind="other")


async def _work(form, *, lock=None, loop=None, **kw):
    """One life of a worker: it starts, works for some rounds and stops."""
    loop = loop or Loop()
    worker = Worker(lock or Lock(), clock=loop.clock, sleep=loop.sleep, get_adapter=form.adapter,
                    read_vacancy=form.read_vacancy, **kw)
    with mt.no_account_context():
        await asyncio.wait_for(worker.run(loop.stop), 60)
    return loop


def _fail(error, times=None):
    left = [times]

    def action():
        if left[0] is None or left[0] > 0:
            left[0] = None if left[0] is None else left[0] - 1
            raise error

    return action


class Kill:
    """The process ends at a step. The rows stay as they were at this moment."""

    def __init__(self, submission_id, lock, site, clicked):
        self.submission_id, self.lock, self.site, self.clicked = submission_id, lock, site, clicked
        self.saved = None

    async def __call__(self):
        while self.clicked and not self.site.applications:
            await asyncio.sleep(0.05)
        row, package = _rows(self.submission_id)
        names = ("status", "attempt", "reason_code", "started_at", "clicked_at", "finished_at")
        self.saved = ({name: getattr(row, name) for name in names}, package.id, package.status)
        self.lock.held = False
        raise Crash

    def restore(self):
        assert self.saved, "the worker did not reach the step"
        values, package_id, status = self.saved
        _write(models.Submission, self.submission_id, **values)
        _write(models.ApplicationPackage, package_id, status=status)


async def _crash(submission_id, site, step, form=None, clicked=False):
    form, lock = form or Form(), Lock()
    kill = Kill(submission_id, lock, site, clicked)
    form.on(step, kill)
    try:
        await _work(form, lock=lock)
    except Crash:
        pass
    kill.restore()
    return form


@pytest.fixture
def pg_db():
    """SessionLocal on a new schema of the temporary database, in the account of an owner."""
    if not PG_URL:
        pytest.skip("TEST_PG_URL is not set")
    schema = f"jn_submit_{os.getpid()}"
    admin = create_engine(PG_URL)
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(PG_URL, connect_args={"options": f"-csearch_path={schema}"})
    with engine.begin() as conn:
        conn.execute(text("CREATE SEQUENCE jobs_short_id_seq"))
    models.Base.metadata.create_all(engine)
    old_engine, old_bind = models.engine, models.SessionLocal.kw.get("bind")
    models.engine = engine
    models.SessionLocal.configure(bind=engine)
    session = models.SessionLocal()
    scoped = mt._unscoped.set(False)
    try:
        with mt.unscoped():
            owner = models.Account(name="Owner", role="owner", color=models.ACCOUNT_COLORS[0])
            session.add(owner)
            session.commit()
            owner_id = owner.id
        mt.remember_owner(engine, owner_id)
        with mt.use_account(owner_id):
            yield session
    finally:
        mt._unscoped.reset(scoped)
        session.close()
        models.engine = old_engine
        models.SessionLocal.configure(bind=old_bind)
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()
