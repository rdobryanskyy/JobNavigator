"""T16: pause and resume, restart, `content_changed`, changes during the calls and two callers.

AC-27, AC-37, AC-40. The contract is in apply_preparation_harness.py. The race test also runs on
PostgreSQL when TEST_PG_URL names a temporary PostgreSQL 16.
"""
import asyncio
import os
import threading

import pytest
from sqlalchemy import create_engine, text

from backend.accounts import context as mt
from backend.analyzer import llm_client as L
from backend.apply import answers, repo, repo_settings, snapshots
from backend.tests.apply_preparation_harness import (
    GH_URL, NEW_GH_URL, SALARY, Setup, age_answer, by_id, models, open_items, preparation,
    question, structure,
)
from backend.tests.r4_support import set_setting
from backend.tests.test_apply_documents import CONTROL, FORKLIFT
from backend.tests.test_apply_worker_loop import PG_URL

pytestmark = pytest.mark.asyncio


@pytest.fixture
def setup(test_db, monkeypatch):
    return Setup(test_db, monkeypatch)


class Crash(BaseException):
    """The process of the backend ends."""


# ── Local AI (AC-27) ─────────────────────────────────────────────────────────

async def test_without_the_local_ai_the_package_pauses_and_resumes(setup):
    setup.model.error = L.LocalAIUnavailable("the server is down")

    package_id = await setup.ready()

    package = setup.package(package_id)
    assert (package.status, package.reason_code) == ("paused", "ai_unavailable")
    assert setup.copies(package_id) == [] and setup.model.cloud == []
    await setup.resume()   # still down
    assert setup.package(package_id).status == "paused"

    setup.model.error = None
    await setup.resume()

    package = setup.package(package_id)
    assert (package.status, package.reason_code) == ("ready", None)
    assert len(setup.copies(package_id)) == 1
    assert setup.model.cloud == []


async def test_a_cloud_provider_pauses_and_gets_no_data(setup):
    set_setting(setup.db, "llm_provider", "claude_api")

    package_id = await setup.ready()

    assert setup.package(package_id).status == "paused"
    assert setup.model.cloud == []


async def test_a_resume_resolves_the_expired_answers_again(setup):
    old = repo_settings.create_answer(setup.db, kind="salary", value="70000", phrasing=SALARY).id
    setup.db.commit()
    setup.model.error = L.LocalAIUnavailable("the server is down")
    package_id = await setup.ready(form=structure(question("q_salary", SALARY)))
    age_answer(setup.db, old)
    setup.model.error = None

    await setup.resume()

    package = setup.package(package_id)
    assert package.status == "needs_input"
    assert ("answer_expired", "q_salary") in open_items(package)
    assert by_id(package.answers)["q_salary"]["value"] is None


@pytest.mark.parametrize("failure", ["refused", "bad_reply"])
async def test_another_model_failure_is_no_pause(setup, failure):
    if failure == "refused":
        setup.model.error = L.NonRetryableLLMError("the request is not usable")
    else:
        setup.model.text = "this is not JSON"

    package_id = await setup.ready()

    package = setup.package(package_id)
    assert (package.status, package.reason_code) == ("handoff", "technical_failure")
    assert setup.copies(package_id) == []


# ── Restart ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("call", [1, 3])
async def test_a_preparation_continues_after_a_crash_in_a_model_call(setup, call):
    def crash():
        raise Crash

    setup.model.during = {call: crash}
    with pytest.raises(Crash):
        await setup.ready()
    setup.db.rollback()
    package_id = setup.db.query(models().ApplicationPackage.id).one().id
    assert setup.package(package_id).status == "preparing"

    setup.model.during = {}
    await setup.waiting()

    package = setup.package(package_id)
    assert package.status == "ready"
    assert len(setup.copies(package_id)) == 1
    assert setup.tailored(package.job_id) == ({package.resume_id}, {package.cover_letter_id})


async def test_a_render_error_is_a_handoff_and_does_not_repeat_the_model_calls(setup):
    setup.render.error = RuntimeError("no browser")
    package_id = await setup.request()
    setup.finish_read(package_id)
    for _ in range(3):
        await setup.waiting()

    package = setup.package(package_id)
    assert (package.status, package.reason_code) == ("handoff", "technical_failure")
    assert package.resume_id and package.cover_letter_id
    assert len(setup.model.calls) == 3
    assert setup.copies(package_id) == []


async def test_an_error_at_the_save_of_the_draft_leaves_no_documents(setup, monkeypatch):
    def fail(*_args):
        raise RuntimeError("boom")

    package_id = await setup.request()
    setup.finish_read(package_id)
    job_id = setup.package(package_id).job_id
    monkeypatch.setattr(preparation(), "draft_content", fail)

    await setup.waiting()

    assert setup.tailored(job_id) == (set(), set())
    assert setup.package(package_id).status == "preparing"


async def test_a_crash_after_the_first_save_keeps_the_form(setup, monkeypatch):
    """The package and its form are one save, so no row looks like a vacancy without a form."""
    from backend.apply import repo
    create = repo.create_package

    def then_crash(*args, **kw):
        create(*args, **kw)
        raise Crash

    monkeypatch.setattr(repo, "create_package", then_crash)
    with pytest.raises(Crash):
        await setup.request()
    setup.db.rollback()

    package = setup.db.query(models().ApplicationPackage).one()
    assert (package.form_url, package.ats, package.form_read_status) == (
        GH_URL, "greenhouse", "requested")
    assert package.form_requested_at


async def test_crashes_in_the_render_leave_one_set_of_documents(setup):
    setup.render.error = Crash()
    package_id = await setup.request()
    setup.finish_read(package_id)
    for _ in range(3):
        with pytest.raises(Crash):
            await setup.step(package_id)
        setup.db.rollback()
    setup.render.error = None

    await setup.waiting()

    package = setup.package(package_id)
    assert package.status == "ready" and len(setup.copies(package_id)) == 1
    assert setup.tailored(package.job_id) == ({package.resume_id}, {package.cover_letter_id})


async def test_no_transaction_is_open_during_a_model_or_render_call(setup):
    seen = []

    def look():
        seen.append(setup.db.in_transaction())

    setup.model.during = {1: look, 2: look, 3: look}
    setup.render.on_call = look

    await setup.ready()

    assert len(seen) == 5 and not any(seen), seen


# ── Changes during the model calls ───────────────────────────────────────────

def _during(setup, change):
    """`change(session)` runs during the last model call, as another request."""
    def run():
        with models().SessionLocal() as db:
            change(db)
            db.commit()
    setup.model.during = {3: run}


async def test_an_answer_that_is_removed_during_the_calls_is_not_saved(setup):
    _during(setup, lambda db: answers.remove_answer(db, setup.visa))

    package_id = await setup.ready()

    package = setup.package(package_id)
    assert package.status == "needs_input"
    assert by_id(package.answers)["question_1001"]["value"] is None
    assert ("answer_missing", "question_1001") in open_items(package)
    for copy in setup.copies(package_id):
        assert by_id(copy.answers)["question_1001"]["value"] is None


async def test_an_answer_that_changes_during_the_calls_is_not_saved_with_the_old_value(setup):
    _during(setup, lambda db: answers.change_answer(db, setup.visa, "yes"))

    package_id = await setup.ready()

    package = setup.package(package_id)
    assert by_id(package.answers)["question_1001"]["value"] != "No"
    assert by_id(setup.copies(package_id)[-1].answers)["question_1001"]["value"] != "No"


async def test_a_fact_whose_answer_is_removed_during_the_calls_has_no_source(setup):
    known = repo_settings.create_answer(setup.db, kind="fact", value=FORKLIFT).id
    setup.db.commit()
    setup.model.set_reply(body_paragraphs=[CONTROL, FORKLIFT])
    _during(setup, lambda db: answers.remove_answer(db, known))

    package_id = await setup.ready()

    package = setup.package(package_id)
    [fact] = [f for f in package.facts if f["text"] == FORKLIFT]
    assert (fact["source"], fact["source_ref"]) == (None, None)
    assert ("fact_without_source", fact["fact_id"]) in open_items(package)
    assert package.status == "needs_input"


async def test_a_withdrawal_during_the_calls_wins(setup):
    def withdraw():
        with models().SessionLocal() as db:
            package_id = db.query(models().ApplicationPackage.id).one().id
            repo.set_package_status(db, package_id, "withdrawn")

    setup.model.during = {2: withdraw}
    package_id = await setup.ready()

    package = setup.package(package_id)
    assert (package.status, package.answers) == ("withdrawn", [])
    assert setup.copies(package_id) == []


async def test_a_new_form_link_during_the_calls_is_not_overwritten(setup):
    def new_link(db):
        package = db.query(models().ApplicationPackage).one()
        package.form_url, package.form_source = NEW_GH_URL, "pasted"
        package.form_structure, package.form_read_status = None, "requested"
        package.form_read_attempts, package.form_requested_at = 0, models().utcnow()

    _during(setup, new_link)
    package_id = await setup.ready()

    package = setup.package(package_id)
    assert (package.status, package.form_url, package.form_read_status) == (
        "preparing", NEW_GH_URL, "requested")
    assert package.answers == [] and setup.copies(package_id) == []


# ── content_changed (AC-05, AC-37) ───────────────────────────────────────────

async def _prepare_after_change(setup, package_id, form=None):
    await setup.waiting()
    package = setup.package(package_id)
    assert (package.status, package.form_read_status, package.form_read_attempts) == (
        "preparing", "requested", 0), "the form must be read again"
    setup.finish_read(package_id, form)
    await setup.waiting()


async def test_a_changed_form_starts_a_new_preparation_by_itself(setup):
    package_id = await setup.ready()
    old = setup.copies(package_id)[-1].sha256
    await setup.cancel_for_change(package_id)
    assert setup.package(package_id).status == "preparing"

    await _prepare_after_change(setup, package_id, structure(why="Why this invented role?"))

    package = setup.package(package_id)
    assert (package.status, package.reason_code) == ("ready", None)
    new = setup.copies(package_id)[-1]
    assert new.sha256 != old and snapshots.verify_snapshot(new)
    assert by_id(new.answers)["question_1003"]["text"] == "Why this invented role?"
    assert setup.db.query(models().Submission).filter_by(status="queued").count() == 0


async def test_the_new_documents_are_for_the_new_vacancy_text(setup):
    package_id = await setup.ready()
    await setup.cancel_for_change(package_id)
    setup.vacancy.answer = ("open", "The new text needs HASKELLMARK knowledge.")
    before = len(setup.model.calls)

    await _prepare_after_change(setup, package_id, structure())

    calls = setup.model.calls[before:]
    assert setup.package(package_id).status == "ready"
    assert len(calls) == 3 and all("HASKELLMARK" in call["prompt"] for call in calls)


async def test_after_three_automatic_preparations_the_next_change_gives_a_handoff(setup):
    package_id = await setup.ready()
    for number in range(1, 4):
        await setup.cancel_for_change(package_id)
        await _prepare_after_change(setup, package_id, structure(why=f"Why, round {number}?"))
        assert setup.package(package_id).status == "ready", number
    await setup.cancel_for_change(package_id)

    await setup.waiting()

    package = setup.package(package_id)
    assert (package.status, package.reason_code) == ("handoff", "content_changed")
    assert package.resume_id and package.cover_letter_id
    assert package.form_read_status != "requested"


# ── Two callers ──────────────────────────────────────────────────────────────

@pytest.fixture(params=["sqlite", "postgresql"])
def shared(request, tmp_path, monkeypatch):
    """A database where each session has its own connection."""
    m = models()
    admin, schema = None, f"jn_prepare_{os.getpid()}"
    if request.param == "postgresql":
        if not PG_URL:
            pytest.skip("TEST_PG_URL is not set")
        admin = create_engine(PG_URL)
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {schema}"))
        engine = create_engine(PG_URL, connect_args={"options": f"-csearch_path={schema}"})
        with engine.begin() as conn:
            conn.execute(text("CREATE SEQUENCE jobs_short_id_seq"))
        m.Base.metadata.create_all(engine)
    else:
        engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}",
                               connect_args={"check_same_thread": False, "timeout": 15})
        stashed = [(c, c.server_default) for t in m.Base.metadata.tables.values()
                   for c in t.columns if c.server_default is not None]
        for column, _ in stashed:
            column.server_default = None
        try:
            m.Base.metadata.create_all(engine)
        finally:
            for column, default in stashed:
                column.server_default = default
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
            yield session, owner_id
    finally:
        mt._unscoped.reset(scoped)
        m.SessionLocal.configure(bind=old_bind)
        engine.dispose()
        if admin is not None:
            with admin.begin() as conn:
                conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
            admin.dispose()


async def test_two_parallel_preparations_make_one_copy_and_one_cv(shared, monkeypatch):
    db, owner_id = shared
    setup = Setup(db, monkeypatch)
    package_id = await setup.request()
    setup.finish_read(package_id)
    module = preparation()
    barrier, waited, errors = threading.Barrier(2), threading.local(), []

    def meet():
        if not getattr(waited, "done", False):
            waited.done = True
            try:
                barrier.wait(timeout=3)
            except threading.BrokenBarrierError:
                pass   # a claim lets only one caller reach the model

    setup.model.during = {number: meet for number in range(1, 7)}

    def run():
        try:
            with mt.use_account(owner_id), models().SessionLocal() as session:
                asyncio.run(module.continue_preparation(
                    session, package_id, read_vacancy=setup.vacancy, render=setup.render))
        except BaseException as error:
            errors.append(error)

    db.commit()
    threads = [threading.Thread(target=run, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert not errors and not any(t.is_alive() for t in threads), errors
    package = setup.package(package_id)
    assert (package.status, package.form_url) == ("ready", GH_URL)
    assert len(setup.copies(package_id)) == 1
    assert setup.tailored(package.job_id) == ({package.resume_id}, {package.cover_letter_id})
