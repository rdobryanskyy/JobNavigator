"""T24: the daily limit of a German day, the accounts and two parallel runs (AC-13, AC-29).

The contract is in apply_unattended_harness.py. The race tests run on PostgreSQL only, when
TEST_PG_URL names a temporary PostgreSQL 16.
"""
import asyncio
import os
import threading
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, text

from backend.accounts import context as mt
from backend.apply import repo_settings
from backend.apply.domain.timing import berlin_day_bounds
from backend.tests.apply_preparation_harness import models
from backend.tests.apply_unattended_harness import Auto, trial_submission, unattended
from backend.tests.test_apply_worker_loop import PG_URL


@pytest.fixture
def auto(test_db, monkeypatch):
    return Auto(test_db, monkeypatch)


def _today():
    return berlin_day_bounds(models().utcnow())[0]


def _started(auto, status="confirmed", at=None, **kw):
    """An Unattended Submission that started today, or at `at`."""
    moment = at or _today() + timedelta(seconds=1)
    trial_submission(auto.db, mode="unattended", status=status, started_at=moment,
                     finished_at=moment, **kw)


# ── Daily limit ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("status, reason", [
    ("confirmed", None), ("failed", "technical_failure"), ("handoff", "captcha_required"),
    ("cancelled", "content_changed")])
async def test_each_started_submission_uses_the_limit_of_the_day(auto, status, reason):
    auto.enable(daily_limit=1)
    package_id = await auto.prepared()
    _started(auto, status, reason_code=reason)

    await auto.run()

    auto.left(package_id, "daily_limit_reached")


@pytest.mark.parametrize("case", ["yesterday", "approval", "limit_refusal"])
async def test_what_does_not_use_the_limit(auto, case):
    auto.enable(daily_limit=1)
    await auto.prepared()
    if case == "yesterday":
        _started(auto, at=_today() - timedelta(seconds=1))
    elif case == "approval":
        trial_submission(auto.db, minutes_ago=0)
    else:
        _started(auto, "cancelled", reason_code="daily_limit_reached")

    await auto.run()

    assert len(auto.queued()) == 1


async def test_a_waiting_application_is_checked_again_the_next_day(auto):
    auto.enable(daily_limit=1)
    package_id = await auto.prepared()
    _started(auto)
    await auto.run()
    auto.left(package_id, "daily_limit_reached")

    await auto.run(now=models().utcnow() + timedelta(days=1))

    [submission] = auto.queued()
    package = auto.package(package_id)
    assert (submission.package_id, package.status, package.reason_code) == (
        package_id, "approved", None)


async def test_the_next_day_check_can_refuse_the_waiting_application(auto):
    auto.enable(daily_limit=1)
    package_id = await auto.prepared(auto.vacancy_of(company="Acorn Works"))
    _started(auto)
    await auto.run()
    repo_settings.add_blocklist_entry(auto.db, name="Acorn Works", kind="other")
    auto.db.commit()

    await auto.run(now=models().utcnow() + timedelta(days=1))

    auto.left(package_id, "blocklist_match")


async def test_no_preparation_when_the_limit_of_the_day_is_used(auto):
    auto.enable(daily_limit=1)
    _started(auto)
    job = auto.vacancy_of()

    await auto.run()

    assert auto.of_job(job) is None


async def test_the_unused_limit_does_not_go_to_the_next_day(auto):
    auto.enable(daily_limit=1)
    for score in (99, 95, 90):
        auto.vacancy_of(score=score)

    await auto.run(now=models().utcnow() + timedelta(days=3))

    assert len(auto.packages()) == 1


async def test_queued_submissions_and_new_ones_stay_in_the_limit(auto):
    auto.enable(daily_limit=2)
    for score in (99, 95, 90):
        auto.vacancy_of(score=score)
    for _ in range(3):
        await auto.run()
        await auto.finish()

    assert len(auto.queued()) == 2 and len(auto.packages()) == 2


# ── Accounts ─────────────────────────────────────────────────────────────────

def _other_account(db):
    m = models()
    with mt.unscoped():
        other = m.Account(name="Other", role="member", color=m.ACCOUNT_COLORS[1])
        db.add(other)
        db.commit()
        return other.id


async def test_one_run_serves_each_account_with_its_own_rows(auto):
    auto.enable()
    mine = auto.vacancy_of()
    with mt.use_account(_other_account(auto.db)):
        theirs = auto.vacancy_of(confirmed=False)

    await auto.run()

    assert auto.of_job(mine) is not None
    with mt.unscoped():
        package = models().ApplicationPackage
        assert auto.db.query(package).filter(package.job_id == theirs.id).count() == 0


async def test_the_trial_run_of_one_account_does_not_help_another(auto):
    auto.enable()
    module = unattended()
    with mt.use_account(_other_account(auto.db)):
        with pytest.raises(module.EnableError):
            module.enable_unattended(auto.db, allowed_ats=["greenhouse"])


# ── Two parallel runs (PostgreSQL) ───────────────────────────────────────────

@pytest.fixture
def pg(monkeypatch):
    if not PG_URL:
        pytest.skip("TEST_PG_URL is not set")
    m, schema = models(), f"jn_unattended_{os.getpid()}"
    admin = create_engine(PG_URL)
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(PG_URL, connect_args={"options": f"-csearch_path={schema}"})
    with engine.begin() as conn:
        conn.execute(text("CREATE SEQUENCE jobs_short_id_seq"))
    m.Base.metadata.create_all(engine)
    monkeypatch.setattr(m, "engine", engine)
    old_bind = m.SessionLocal.kw.get("bind")
    m.SessionLocal.configure(bind=engine)
    scoped = mt._unscoped.set(False)
    try:
        with mt.unscoped(), m.SessionLocal() as session:
            owner = m.Account(name="Owner", role="owner", color=m.ACCOUNT_COLORS[0])
            session.add(owner)
            session.commit()
            owner_id = owner.id
        mt.remember_owner(engine, owner_id)
        with mt.use_account(owner_id), m.SessionLocal() as session:
            yield session
    finally:
        mt._unscoped.reset(scoped)
        m.SessionLocal.configure(bind=old_bind)
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


def _in_parallel(auto, barrier):
    """Two runs that meet at the request to the site."""
    errors, waited = [], threading.local()

    def meet():
        if not getattr(waited, "done", False):
            waited.done = True
            try:
                barrier.wait(timeout=5)
            except threading.BrokenBarrierError:
                pass   # one run can leave the vacancy to the other one

    async def check_link(url, fetch=None):
        meet()
        return "open", "test"

    async def read_vacancy(url):
        meet()
        return auto.vacancy.answer

    def run():
        try:
            with mt.no_account_context():
                asyncio.run(unattended().run_unattended(
                    read_vacancy=read_vacancy, render=auto.render, check_link=check_link))
        except BaseException as error:
            errors.append(error)

    auto.db.commit()
    threads = [threading.Thread(target=run, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not errors and not any(t.is_alive() for t in threads), errors
    auto.db.expire_all()


async def test_two_parallel_selections_queue_one_submission(pg, monkeypatch):
    auto = Auto(pg, monkeypatch)
    auto.enable()
    package_id = await auto.prepared()

    _in_parallel(auto, threading.Barrier(2))

    pg.expire_all()
    [submission] = pg.query(models().Submission).filter_by(package_id=package_id).all()
    assert (submission.status, submission.mode) == ("queued", "unattended")


async def test_two_parallel_selections_stay_in_the_limit(pg, monkeypatch):
    auto = Auto(pg, monkeypatch)
    auto.enable(daily_limit=1)
    first = await auto.prepared()
    second_job = auto.vacancy_of(score=95)
    auto.db.commit()
    from backend.apply import preparation
    second, _ = await preparation.request_preparation(pg, second_job.id, origin="unattended")
    await auto.finish()
    assert auto.package(second.id).status == "ready" and auto.package(first).status == "ready"

    _in_parallel(auto, threading.Barrier(2))

    assert len(auto.queued()) == 1
