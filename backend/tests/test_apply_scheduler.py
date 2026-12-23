"""T26: scheduled runs and neutral notifications. The reconcile is in `test_apply_reconcile.py`.

The contract of the three jobs is in `apply_scheduler_harness.py`.
"""
import asyncio
import logging
from datetime import UTC, datetime, timedelta

import pytest

from backend.accounts import context as mt
from backend.apply import (
    preparation,
    repo_settings,
    sending,
    snapshots,
    unattended,
    vacancy,
)
from backend.tests.apply_preparation_harness import Setup, confirm_systems, models
from backend.tests.apply_scheduler_harness import (
    FINISHED,
    MEMBER_CHAT,
    OWNER_CHAT,
    Telegram,
    accounts,
    assert_neutral,
    chat,
    clear_running,
    job,
    restart,
    runs,
    state,
    submission,
)
from backend.tests.apply_unattended_harness import trial_run
from backend.tests.test_apply_documents import _master

JOB_IDS = ("apply_unattended", "apply_preparations", "apply_notifications", "apply_reconcile")
NOTIFY = "run_apply_notifications"
_clear = pytest.fixture(autouse=True)(clear_running)


@pytest.fixture
def telegram(test_db, monkeypatch):
    fake = Telegram(monkeypatch)
    chat(test_db, None, OWNER_CHAT)
    return fake


# ── Registration ─────────────────────────────────────────────────────────────

def _registered(monkeypatch):
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

    from backend import scheduler
    fresh = AsyncIOScheduler()
    monkeypatch.setattr(scheduler, "scheduler", fresh)
    scheduler.configure_scheduler()
    return {row.id: row for row in fresh.get_jobs()}


def _period(row):
    now = datetime(2026, 3, 2, 12, tzinfo=UTC)
    first = row.trigger.get_next_fire_time(None, now)
    return row.trigger.get_next_fire_time(first, first + timedelta(seconds=1)) - first


@pytest.mark.parametrize("job_id", JOB_IDS)
def test_the_job_is_registered_with_a_name_and_cannot_overlap(test_db, monkeypatch, job_id):
    from backend.main import SCHEDULE_NAMES

    registered = _registered(monkeypatch)

    assert job_id in registered, sorted(registered)
    row = registered[job_id]
    assert (getattr(row, "max_instances", None), getattr(row, "coalesce", None)) == (1, True)
    assert job_id in SCHEDULE_NAMES


def test_the_intervals_of_the_jobs(test_db, monkeypatch):
    registered = _registered(monkeypatch)

    assert set(JOB_IDS) <= set(registered), sorted(registered)
    # Each run asks the sites again: never an interval of seconds
    assert timedelta(minutes=1) <= _period(registered["apply_unattended"]) <= timedelta(days=1)
    # A preparation has 5 minutes (spec §6), and most of them are for the local AI
    assert _period(registered["apply_preparations"]) <= timedelta(minutes=1)
    assert _period(registered["apply_notifications"]) <= timedelta(hours=1)
    assert _period(registered["apply_reconcile"]) == timedelta(days=1)


# ── Unattended run and preparation ───────────────────────────────────────────

def _count_calls(monkeypatch, module, name):
    calls, real = [], getattr(module, name)

    async def counted(**kwargs):
        calls.append(kwargs)
        await real(**kwargs)

    monkeypatch.setattr(module, name, counted)
    return calls


async def test_one_run_calls_each_step_one_time_for_all_accounts(test_db, monkeypatch):
    accounts(test_db)
    selected = _count_calls(monkeypatch, unattended, "run_unattended")
    continued = _count_calls(monkeypatch, preparation, "continue_waiting")
    resumed = _count_calls(monkeypatch, preparation, "resume_paused")

    await job("run_apply_unattended")

    assert (len(selected), len(continued), len(resumed)) == (1, 1, 1)
    logged = runs(test_db, "apply_unattended")
    assert [(r.trigger, r.status) for rows in logged.values() for r in rows] == [
        ("scheduler", "completed")]


async def test_a_second_run_does_not_start_while_the_first_one_works(test_db, monkeypatch):
    active, highest = [], []

    async def slow(**_kwargs):
        active.append(1)
        highest.append(len(active))
        await asyncio.sleep(0.05)
        active.pop()

    monkeypatch.setattr(unattended, "run_unattended", slow)

    await asyncio.gather(job("run_apply_unattended"), job("run_apply_unattended"))

    assert highest == [1]


async def _paused(setup):
    """A package that the local AI stopped, as after a restart of the backend."""
    package_id = await setup.request()
    setup.finish_read(package_id)
    package = setup.package(package_id)
    package.status, package.reason_code = "paused", "ai_unavailable"
    setup.db.commit()
    return package_id


async def test_the_run_resumes_the_paused_packages_of_each_account(test_db, monkeypatch):
    _owner, member = accounts(test_db)
    mine = Setup(test_db, monkeypatch)
    first = await _paused(mine)
    with mt.use_account(member):
        second = await _paused(Setup(test_db, monkeypatch))
    monkeypatch.setattr(vacancy, "read_vacancy", mine.vacancy)
    monkeypatch.setattr(snapshots, "_render_offline", mine.render)

    await job("run_apply_unattended")

    assert mine.package(first).status == "ready"
    with mt.use_account(member):
        assert mine.package(second).status == "ready"


async def test_a_preparation_continues_soon_after_the_read_of_the_form(test_db, monkeypatch):
    """Spec §6: a preparation takes 5 minutes at most, also without Unattended Mode."""
    _owner, member = accounts(test_db)
    mine = Setup(test_db, monkeypatch)
    first = await mine.request()
    mine.finish_read(first)
    with mt.use_account(member):
        theirs = Setup(test_db, monkeypatch)
        second = await theirs.request()
        theirs.finish_read(second)
    monkeypatch.setattr(vacancy, "read_vacancy", mine.vacancy)
    monkeypatch.setattr(snapshots, "_render_offline", mine.render)

    await job("run_apply_preparations")

    assert mine.package(first).status == "ready"
    with mt.use_account(member):
        assert mine.package(second).status == "ready"
    assert runs(test_db, "apply_preparations") == {}   # it runs each minute


async def test_a_changed_form_gets_a_new_preparation_and_no_message(
        test_db, monkeypatch, telegram):
    setup = Setup(test_db, monkeypatch)
    package_id = await setup.ready()
    await setup.cancel_for_change(package_id)

    await job("run_apply_unattended")
    await job(NOTIFY)

    package = setup.package(package_id)
    assert (package.status, package.form_read_status) == ("preparing", "requested")
    assert telegram.sent == []


# ── Notifications ────────────────────────────────────────────────────────────

def _stop_mode(db, reason="three_failures"):
    repo_settings.save_settings(db, unattended_enabled_at=None, unattended_off_reason=reason)
    db.commit()


def _enable_mode(db):
    repo_settings.save_settings(db, unattended_enabled_at=models().utcnow(),
                                unattended_off_reason=None)
    db.commit()


async def _text_of(db, telegram, event, **values):
    """The one new message after one event."""
    before = len(telegram.sent)
    if event == "stopped":
        _enable_mode(db)
        await job(NOTIFY)
        _stop_mode(db)
    else:
        submission(db, event, **values)
    await job(NOTIFY)
    new = telegram.sent[before:]
    assert len(new) == 1, (event, new)
    chat_id, text, buttons = new[0]
    assert (chat_id, buttons) == (OWNER_CHAT, None) and text.strip()
    assert_neutral(text)
    return text


async def test_each_kind_has_its_own_neutral_text(test_db, telegram, caplog):
    caplog.set_level(logging.INFO, logger="jobnavigator")
    other = {"company": "Acorn Works AG", "title": "Gardener"}
    texts = {}
    for event in ("confirmed", "unconfirmed", "handoff", "failed", "stopped"):
        texts[event] = await _text_of(test_db, telegram, event)

    assert texts["handoff"] == texts["failed"]                       # handoff_created
    assert len(set(texts.values())) == 4
    for event in ("confirmed", "unconfirmed", "handoff"):           # no data of the Application
        assert await _text_of(test_db, telegram, event, **other) == texts[event]
    assert_neutral(*(r.getMessage() for r in caplog.records
                     if r.name.startswith("jobnavigator")))


async def test_a_result_gets_one_message_also_after_a_restart(test_db, telegram, monkeypatch):
    for status in FINISHED:
        submission(test_db, status)
    for status in ("queued", "running", "clicking", "cancelled"):
        submission(test_db, status)

    await job(NOTIFY)
    await job(NOTIFY)
    restart(monkeypatch)
    await job(NOTIFY)

    assert len(telegram.sent) == len(FINISHED)
    submission(test_db, "confirmed")   # a later result still gets its message
    await job(NOTIFY)
    assert len(telegram.sent) == len(FINISHED) + 1


async def test_a_later_result_of_an_unconfirmed_submission_is_silent(test_db, telegram):
    received = submission(test_db, "unconfirmed")
    lost = submission(test_db, "unconfirmed")
    await job(NOTIFY)
    assert len(telegram.sent) == 2

    sending.resolve_result(test_db, received.id, received=True)
    sending.resolve_result(test_db, lost.id, received=False)
    await job(NOTIFY)

    assert len(telegram.sent) == 2


@pytest.mark.parametrize("received", [True, False])
async def test_a_result_of_the_job_seeker_gets_no_message(test_db, telegram, received):
    """The Job Seeker gave the result before the first run of the job."""
    row = submission(test_db, "unconfirmed")
    sending.resolve_result(test_db, row.id, received=received)

    await job(NOTIFY)

    assert telegram.sent == []


async def test_a_second_stop_between_two_runs_gets_its_own_message(test_db, telegram, monkeypatch):
    confirm_systems(monkeypatch, "greenhouse")
    _master(test_db)
    trial_run(test_db)
    await job(NOTIFY)
    telegram.sent.clear()
    for _ in range(2):   # the job runs after each stop only
        unattended.enable_unattended(test_db, allowed_ats=["greenhouse"])
        _stop_mode(test_db)
        await job(NOTIFY)

    assert len(telegram.sent) == 2


async def test_each_automatic_stop_gets_one_message(test_db, telegram, monkeypatch):
    _enable_mode(test_db)
    await job(NOTIFY)
    assert telegram.sent == []
    _stop_mode(test_db)
    await job(NOTIFY)
    restart(monkeypatch)
    await job(NOTIFY)
    assert len(telegram.sent) == 1

    _enable_mode(test_db)
    await job(NOTIFY)
    _stop_mode(test_db, "marked_error")
    await job(NOTIFY)
    await job(NOTIFY)

    assert len(telegram.sent) == 2


@pytest.mark.parametrize("reason", ["turned_off", "sending_stopped"])
async def test_a_stop_by_the_job_seeker_gets_no_message(test_db, telegram, reason):
    _enable_mode(test_db)
    await job(NOTIFY)
    _stop_mode(test_db, reason)

    await job(NOTIFY)

    assert telegram.sent == []


@pytest.mark.parametrize("mode", ["refuses", "raises"])
async def test_a_telegram_error_changes_no_state(test_db, telegram, mode):
    for status in FINISHED:
        submission(test_db, status, mode="unattended")
    _stop_mode(test_db)
    before = state(test_db)
    telegram.mode = mode

    await job(NOTIFY)   # it does not raise

    assert state(test_db) == before
    settings = repo_settings.get_settings(test_db)
    assert settings.unattended_off_reason == "three_failures"


async def test_each_account_gets_its_messages_in_its_own_chat(test_db, telegram):
    _owner, member = accounts(test_db)
    submission(test_db, "confirmed")
    with mt.use_account(member):
        submission(test_db, "unconfirmed")
        submission(test_db, "handoff")

    await job(NOTIFY)
    await job(NOTIFY)

    assert (len(telegram.texts(OWNER_CHAT)), len(telegram.texts(MEMBER_CHAT))) == (1, 2)


async def test_a_telegram_error_of_one_account_does_not_stop_the_next(test_db, telegram):
    _owner, member = accounts(test_db)
    submission(test_db, "confirmed")
    with mt.use_account(member):
        submission(test_db, "confirmed")
    telegram.broken_chats = {OWNER_CHAT}

    await job(NOTIFY)

    assert len(telegram.texts(MEMBER_CHAT)) == 1


async def test_an_account_with_telegram_off_gets_nothing(test_db, telegram):
    from backend.accounts.settings import put_setting
    put_setting(test_db, "telegram_enabled", "false")
    test_db.commit()
    submission(test_db, "confirmed")

    await job(NOTIFY)

    assert telegram.sent == []
