"""automatic-application T18: two callers of backend.apply.sending at the same time.

The first caller stops at its first commit, with all its locks. Then the second caller runs.
The interface is in test_apply_sending.py. These tests need PostgreSQL: set TEST_PG_URL.
"""
import threading
import uuid

import pytest
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from backend.accounts import context as mt
from backend.tests.test_apply_models_settings import pg_schema  # noqa: F401 (fixture)
from backend.tests.test_apply_repo import (  # noqa: F401 (fixture)
    NOW, _models, _queued, _repo, _send, _utc, shared_db,
)
from backend.tests.test_apply_sending import (
    LATER, _answers, _finish_unconfirmed, _mode_on, _permit_case, _sending,
)


def _overlap(shared_db, first, second, *, at_first_lock=False):
    """Hold `first` at its first commit, with all its locks, and then run `second`.

    `at_first_lock`: hold it after its first lock of a Submission.
    """
    factory, engine, owner_id = shared_db
    if engine.dialect.name != "postgresql":
        pytest.skip("SQLite has no row locks")
    held, release, outcomes = threading.Event(), threading.Event(), {}

    def hold(conn):
        if threading.current_thread().name == "first" and not held.is_set():
            held.set()
            release.wait(timeout=20)

    def hold_at_lock(conn, cursor, statement, *args):
        if "FROM submissions" in statement and "FOR NO KEY UPDATE" in statement:
            hold(conn)

    def run(name, call):
        try:
            with mt.use_account(owner_id), factory() as session:
                outcomes[name] = call(session)
        except Exception as error:   # the test asserts on the type
            outcomes[name] = error

    threads = [threading.Thread(target=run, args=(name, call), name=name, daemon=True)
               for name, call in (("first", first), ("second", second))]
    point = ("after_cursor_execute", hold_at_lock) if at_first_lock else ("commit", hold)
    event.listen(engine, *point)
    try:
        threads[0].start()
        if held.wait(timeout=10):
            threads[1].start()
            threads[1].join(timeout=1)   # it waits for a lock, or it ends
        release.set()
        for thread in threads:
            if thread.ident:
                thread.join(timeout=30)
    finally:
        release.set()
        event.remove(engine, *point)
    assert set(outcomes) == {"first", "second"}, f"a caller did not finish: {outcomes}"
    return outcomes["first"], outcomes["second"]


def _seed(shared_db, make):
    factory, _, owner_id = shared_db
    with mt.use_account(owner_id), factory() as session:
        return make(session)


def _read(shared_db, submission_id):
    """(status of the Submission, status of its package, settings rows, tracker rows)."""
    m = _models()

    def read(session):
        submission = session.get(m.Submission, submission_id)
        package = session.get(m.ApplicationPackage, submission.package_id)
        return (submission.status, package.status, session.query(m.ApplySettings).all(),
                session.query(m.Application).count())
    return _seed(shared_db, read)


def _errors(*outcomes):
    return [o for o in outcomes if isinstance(o, Exception)]


@pytest.mark.parametrize("mode,with_settings", [
    ("approval", True), ("approval", False), ("unattended", True)])
def test_a_stop_wins_against_the_worker_that_takes_the_next_submission(
        shared_db, mode, with_settings):
    sending = _sending()

    def seed(session):
        if with_settings:
            _mode_on(session)
        return _queued(session, mode=mode)[2].id

    submission_id = _seed(shared_db, seed)

    def start(session):
        row = sending.start_submission(session, submission_id, now=LATER)
        return row and row.status

    stopped, started = _overlap(
        shared_db, lambda s: sending.stop_sending(s, now=LATER), start)

    assert not _errors(stopped, started)
    assert started is None
    assert _read(shared_db, submission_id)[0] == (
        "queued" if mode == "approval" else "cancelled")


def test_a_stop_waits_for_a_start_and_does_not_cancel_it(shared_db):
    sending = _sending()

    def seed(session):
        _mode_on(session)
        return _queued(session, mode="unattended")[2].id

    submission_id = _seed(shared_db, seed)

    started, stopped = _overlap(
        shared_db, lambda s: sending.start_submission(s, submission_id, now=NOW).status,
        lambda s: sending.stop_sending(s, now=LATER))

    assert not _errors(started, stopped)
    assert started == "running"
    status, _, settings, _ = _read(shared_db, submission_id)
    assert status == "running"
    assert [_utc(row.sending_stopped_at) for row in settings] == [LATER]


def test_two_stops_at_the_same_time_keep_the_first_time(shared_db):
    sending = _sending()
    submission_id = _seed(shared_db, lambda s: _queued(s)[2].id)

    outcomes = _overlap(shared_db, lambda s: sending.stop_sending(s, now=NOW),
                        lambda s: sending.stop_sending(s, now=LATER))

    assert not _errors(*outcomes), outcomes
    settings = _read(shared_db, submission_id)[2]
    assert [_utc(row.sending_stopped_at) for row in settings] == [NOW]


@pytest.mark.parametrize("received", [True, False])
def test_two_equal_results_at_the_same_time_give_one_result(shared_db, received):
    sending, repo = _sending(), _repo()
    submission_id = _seed(shared_db, lambda s: _send(s, "unconfirmed")[2].id)

    def resolve(session):
        return sending.resolve_result(session, submission_id, received=received).status

    outcomes = _overlap(shared_db, resolve, resolve)

    expected = "confirmed" if received else "failed"
    assert outcomes[0] == expected
    assert outcomes[1] == expected or isinstance(outcomes[1], repo.InvalidState), outcomes
    status, package_status, _, tracker = _read(shared_db, submission_id)
    assert (status, package_status, tracker) == (
        expected, "submitted" if received else "ready", 1 if received else 0)


def test_two_marks_at_the_same_time_keep_the_first_time(shared_db):
    sending = _sending()
    submission_id = _seed(shared_db, lambda s: _send(s, "confirmed")[2].id)

    outcomes = _overlap(
        shared_db,
        lambda s: sending.mark_error(s, submission_id, now=NOW).status,
        lambda s: sending.mark_error(s, submission_id, now=LATER).status)

    assert not _errors(*outcomes), outcomes
    settings = _read(shared_db, submission_id)[2]
    assert [_utc(row.trial_run_since) for row in settings] == [NOW]


def test_two_withdrawals_at_the_same_time_give_one_result(shared_db):
    sending, repo = _sending(), _repo()

    def seed(session):
        row = _queued(session)[2]
        return row.id, row.package_id

    submission_id, package_id = _seed(shared_db, seed)

    def withdraw(session):
        return sending.withdraw(session, package_id).status

    outcomes = _overlap(shared_db, withdraw, withdraw)

    assert outcomes[0] == "withdrawn"
    assert outcomes[1] == "withdrawn" or isinstance(outcomes[1], repo.InvalidState), outcomes
    assert _read(shared_db, submission_id)[:2] == ("cancelled", "withdrawn")


def test_a_withdrawal_that_comes_after_the_click_mark_is_refused(shared_db):
    sending, repo = _sending(), _repo()

    def seed(session):
        row = _queued(session)[2]
        repo.advance_submission(session, row.id, "running", now=NOW)
        return row.id, row.package_id

    submission_id, package_id = _seed(shared_db, seed)

    clicked, refused = _overlap(
        shared_db,
        lambda s: repo.advance_submission(s, submission_id, "clicking", now=NOW).status,
        lambda s: sending.withdraw(s, package_id).status)

    assert clicked == "clicking"
    assert isinstance(refused, repo.InvalidState), refused
    assert _read(shared_db, submission_id)[:2] == ("clicking", "approved")


@pytest.mark.parametrize("change", ["remove", "change"])
@pytest.mark.parametrize("result_first", [True, False])
def test_an_answer_that_changes_during_the_result_is_asked_again(shared_db, change, result_first):
    sending, answers = _sending(), _answers()

    def seed(session):
        answer, submission = _permit_case(session)
        _finish_unconfirmed(session, submission)
        return answer.id, submission.id

    answer_id, submission_id = _seed(shared_db, seed)

    def resolve(session):
        return sending.resolve_result(session, submission_id, received=False).status

    def edit(session):
        if change == "remove":
            answers.remove_answer(session, answer_id)
        else:
            answers.change_answer(session, answer_id, "no")

    calls = (resolve, edit) if result_first else (edit, resolve)
    outcomes = _overlap(shared_db, *calls)

    assert not _errors(*outcomes), outcomes
    assert _read(shared_db, submission_id)[:2] == ("failed", "needs_input")


def test_a_withdrawal_during_an_approval_cancels_the_new_submission(shared_db):
    sending, repo = _sending(), _repo()

    def seed(session):
        submission = _queued(session)[2]
        repo.cancel_submission(session, submission.id, now=NOW)
        return submission.package_id, submission.snapshot_id

    package_id, snapshot_id = _seed(shared_db, seed)

    queued, withdrawn = _overlap(
        shared_db, lambda s: repo.enqueue_submission(s, package_id, snapshot_id, now=NOW).id,
        lambda s: sending.withdraw(s, package_id, now=LATER).status)

    assert not _errors(queued, withdrawn), (queued, withdrawn)
    assert _read(shared_db, queued)[:2] == ("cancelled", "withdrawn")


def test_a_marked_error_and_a_delete_of_the_copies_have_one_order_of_locks(shared_db):
    """The queued Submission has the lower id, and the marked one has the higher id."""
    from backend.apply import snapshots
    sending, m = _sending(), _models()
    low, high = uuid.UUID(int=1), uuid.UUID(int=2)

    def seed(session):
        _mode_on(session)
        failed = _send(session, "failed")[2]
        copy_id, sha, package_id = failed.snapshot_id, failed.snapshot_sha256, failed.package_id
        session.query(m.Submission).filter(m.Submission.id == failed.id).update({"id": high})
        session.add(m.Submission(id=low, package_id=package_id, snapshot_id=copy_id,
                                 snapshot_sha256=sha, mode="unattended", status="queued"))
        session.get(m.ApplicationPackage, package_id).status = "approved"
        session.commit()
        return package_id

    package_id = _seed(shared_db, seed)

    marked, deleted = _overlap(
        shared_db, lambda s: sending.mark_error(s, high, now=NOW).status,
        lambda s: snapshots.delete_copies(s, package_id, now=LATER), at_first_lock=True)

    assert not isinstance(marked, Exception), marked
    assert not isinstance(deleted, OperationalError), deleted
    assert _read(shared_db, low)[0] == "cancelled"
