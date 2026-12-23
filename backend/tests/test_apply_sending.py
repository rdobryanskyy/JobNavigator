"""automatic-application T18: stop, resume and the decisions of the Job Seeker about a Submission.

Interface of backend.apply.sending that these tests use. Each function takes the session first and
commits its change. A row of another account raises repo.NotFound. A state that does not permit
the action raises repo.InvalidState.
  stop_sending(db, *, now=None)          works without a settings row; a second call changes nothing
  resume_sending(db, *, now=None)        a second call changes nothing
  disable_unattended(db, *, now=None)    only Unattended Mode; a second call changes nothing
  start_submission(db, submission_id, *, now=None) -> Submission in `running`, or None
      The gate of the worker (T23). It and stop_sending lock the account row first.
  remove_from_queue(db, submission_id, *, now=None) -> submission
  withdraw(db, package_id, *, now=None) -> package
  resolve_result(db, submission_id, *, received, now=None) -> submission          (AC-21)
  mark_error(db, submission_id, *, now=None) -> submission      a second call changes nothing
  mark_submitted_manually(db, package_id, *, submitted_at=None, now=None) -> package

The tests with two callers at the same time are in test_apply_sending_races.py.
"""
import importlib
import logging
from datetime import timedelta

import pytest

from backend.apply.domain.conditions import trial_run
from backend.tests.apply_fixtures import (
    make_apply_settings, make_job, make_package, make_snapshot, make_verified_answer,
)
from backend.tests.test_apply_repo import (  # noqa: F401 (fixture)
    DAY, MINUTE, NOW, _fresh, _models, _queued, _repo, _send, _tracker_rows, _utc, stranger,
)

LATER = NOW + 10 * MINUTE


def _sending():
    return importlib.import_module("backend.apply.sending")


def _answers():
    return importlib.import_module("backend.apply.answers")


def _settings(db):
    """The settings row of the account as the database has it, or None."""
    db.expire_all()
    return db.query(_models().ApplySettings).first()


def _values(row):
    return {column.name: getattr(row, column.name) for column in row.__table__.columns}


def _states(submission):
    """(status of the Submission, status of its package)."""
    package = _fresh("ApplicationPackage", submission.package_id)
    return _fresh("Submission", submission.id).status, package.status


def _in_status(db, status, mode="approval"):
    """A Submission in `status`, made through the transitions of the repo."""
    if status in ("confirmed", "unconfirmed", "failed", "handoff"):
        return _send(db, status, mode=mode)[2]
    _, _, submission = _queued(db, mode=mode)
    repo = _repo()
    if status == "cancelled":
        repo.cancel_submission(db, submission.id, now=NOW)
    for step in ("running", "clicking"):
        if status in ("running", "clicking"):
            repo.advance_submission(db, submission.id, step, now=NOW)
        if step == status:
            break
    return submission


def _mode_on(db, **kw):
    return make_apply_settings(db, unattended_enabled_at=NOW - DAY, **kw)


def _queue_of_all_kinds(db):
    return {"approved": _queued(db)[2], "unattended": _queued(db, mode="unattended")[2],
            "running": _in_status(db, "running", mode="unattended"),
            "clicking": _in_status(db, "clicking", mode="unattended"),
            "running_approved": _in_status(db, "running")}


# ── Stop all (AC-15) ─────────────────────────────────────────────────────────

def test_stop_turns_the_mode_off_and_cancels_only_queued_submissions_without_approval(test_db):
    sending = _sending()
    _mode_on(test_db)
    rows = _queue_of_all_kinds(test_db)

    sending.stop_sending(test_db, now=LATER)

    settings = _settings(test_db)
    assert _utc(settings.sending_stopped_at) == LATER
    assert settings.unattended_enabled_at is None
    assert settings.unattended_off_reason == "sending_stopped"
    assert {name: _states(row) for name, row in rows.items()} == {
        "approved": ("queued", "approved"), "unattended": ("cancelled", "ready"),
        "running": ("running", "approved"), "clicking": ("clicking", "approved"),
        "running_approved": ("running", "approved")}
    assert _fresh("Submission", rows["unattended"].id).reason_code == "sending_stopped"


def test_the_running_submission_gives_its_result_after_a_stop(test_db):
    sending = _sending()
    running = _in_status(test_db, "clicking")

    sending.stop_sending(test_db, now=LATER)
    _repo().advance_submission(test_db, running.id, "confirmed", now=LATER)

    assert _states(running) == ("confirmed", "submitted")


def test_stop_works_without_a_settings_row(test_db):
    sending = _sending()
    assert _settings(test_db) is None

    sending.stop_sending(test_db, now=NOW)

    assert _utc(_settings(test_db).sending_stopped_at) == NOW


def test_a_second_stop_changes_nothing(test_db):
    sending = _sending()
    _mode_on(test_db)
    rows = _queue_of_all_kinds(test_db)
    sending.stop_sending(test_db, now=NOW)
    before = _values(_settings(test_db))
    states = [_states(row) for row in rows.values()]

    sending.stop_sending(test_db, now=LATER)

    assert _values(_settings(test_db)) == before
    assert _utc(before["sending_stopped_at"]) == NOW
    assert [_states(row) for row in rows.values()] == states


def test_after_a_stop_the_worker_starts_no_submission(test_db):
    sending = _sending()
    _, _, approved = _queued(test_db)
    sending.stop_sending(test_db, now=NOW)

    assert sending.start_submission(test_db, approved.id, now=LATER) is None

    assert _states(approved) == ("queued", "approved")
    assert _fresh("Submission", approved.id).started_at is None


@pytest.mark.parametrize("mode", ["approval", "unattended"])
def test_start_submission_starts_a_queued_submission(test_db, mode):
    sending = _sending()
    _mode_on(test_db)
    _, _, submission = _queued(test_db, mode=mode)

    started = sending.start_submission(test_db, submission.id, now=LATER)

    assert started.id == submission.id
    assert _states(submission) == ("running", "approved")
    assert _utc(_fresh("Submission", submission.id).started_at) == LATER


@pytest.mark.parametrize("status", ["running", "clicking", "confirmed", "cancelled"])
def test_start_submission_does_not_start_a_submission_that_is_not_queued(test_db, status):
    sending = _sending()
    submission = _in_status(test_db, status)

    assert sending.start_submission(test_db, submission.id, now=LATER) is None

    assert _fresh("Submission", submission.id).status == status


# ── Resume (AC-15, AC-05) ────────────────────────────────────────────────────

def test_resume_lets_the_approved_queue_continue_and_keeps_the_mode_off(test_db):
    sending = _sending()
    _mode_on(test_db)
    _, _, approved = _queued(test_db, now=NOW)
    sending.stop_sending(test_db, now=NOW)

    sending.resume_sending(test_db, now=LATER)

    settings = _settings(test_db)
    assert settings.sending_stopped_at is None
    assert settings.unattended_enabled_at is None
    assert sending.start_submission(test_db, approved.id, now=LATER).status == "running"


@pytest.mark.parametrize("age,expired", [
    (timedelta(hours=72), True), (timedelta(hours=100), True),
    (timedelta(hours=72) - MINUTE, False)])
def test_resume_does_not_send_an_expired_approval(test_db, age, expired):
    sending = _sending()
    _, _, submission = _queued(test_db, now=NOW - age)
    sending.stop_sending(test_db, now=NOW - age)

    sending.resume_sending(test_db, now=NOW)
    started = sending.start_submission(test_db, submission.id, now=NOW)

    if not expired:
        assert started.status == "running"
        return
    assert started is None
    assert _states(submission) == ("cancelled", "ready")
    assert _fresh("Submission", submission.id).reason_code == "approval_expired"


def test_resume_without_a_stop_changes_nothing(test_db):
    sending = _sending()
    _mode_on(test_db)
    _, _, approved = _queued(test_db)
    before = _values(_settings(test_db))

    sending.resume_sending(test_db, now=LATER)

    assert _values(_settings(test_db)) == before
    assert _states(approved) == ("queued", "approved")


# ── Unattended Mode off only (AC-38) ─────────────────────────────────────────

def test_disable_unattended_keeps_the_approved_submissions_in_the_sending(test_db):
    sending = _sending()
    _mode_on(test_db)
    rows = _queue_of_all_kinds(test_db)

    sending.disable_unattended(test_db, now=LATER)

    settings = _settings(test_db)
    assert settings.unattended_enabled_at is None
    assert settings.unattended_off_reason == "turned_off"
    assert settings.sending_stopped_at is None
    assert {name: _states(row)[0] for name, row in rows.items()} == {
        "approved": "queued", "unattended": "cancelled", "running": "running",
        "clicking": "clicking", "running_approved": "running"}
    assert _fresh("Submission", rows["unattended"].id).reason_code == "unattended_off"
    assert sending.start_submission(test_db, rows["approved"].id, now=LATER).status == "running"


def test_disable_unattended_when_the_mode_is_off_changes_nothing(test_db):
    sending = _sending()
    make_apply_settings(test_db, unattended_off_reason="three_failures")
    _, _, approved = _queued(test_db)
    before = _values(_settings(test_db))

    sending.disable_unattended(test_db, now=LATER)

    assert _values(_settings(test_db)) == before
    assert _states(approved) == ("queued", "approved")


def test_with_the_mode_off_no_submission_without_approval_starts(test_db):
    sending = _sending()
    make_apply_settings(test_db)
    _, _, submission = _queued(test_db, mode="unattended")

    assert sending.start_submission(test_db, submission.id, now=LATER) is None

    assert _fresh("Submission", submission.id).started_at is None


# ── Remove from the queue and refuse (AC-15, AC-38) ──────────────────────────

def test_remove_from_queue_returns_the_package_to_ready(test_db):
    sending = _sending()
    _, _, submission = _queued(test_db)

    sending.remove_from_queue(test_db, submission.id, now=LATER)

    assert _states(submission) == ("cancelled", "ready")
    assert _fresh("Submission", submission.id).reason_code == "removed_from_queue"


@pytest.mark.parametrize("status", ["running", "clicking", "confirmed", "unconfirmed",
                                    "cancelled"])
def test_remove_from_queue_is_only_for_a_queued_submission(test_db, status):
    sending = _sending()
    submission = _in_status(test_db, status)
    before = _states(submission)

    with pytest.raises(_repo().InvalidState):
        sending.remove_from_queue(test_db, submission.id)

    assert _states(submission) == before


@pytest.mark.parametrize("status", ["preparing", "paused", "needs_input", "ready", "handoff"])
def test_withdraw_refuses_an_application_that_is_not_sent(test_db, status):
    sending = _sending()
    package = make_package(test_db, make_job(test_db), status=status)

    sending.withdraw(test_db, package.id, now=LATER)

    assert _fresh("ApplicationPackage", package.id).status == "withdrawn"
    assert _tracker_rows(test_db) == []


def test_withdraw_removes_the_queued_submission(test_db):
    sending = _sending()
    _, package, submission = _queued(test_db)

    sending.withdraw(test_db, package.id, now=LATER)

    assert _states(submission) == ("cancelled", "withdrawn")
    assert _fresh("Submission", submission.id).reason_code == "removed_from_queue"
    assert sending.start_submission(test_db, submission.id, now=LATER) is None


def test_withdraw_before_the_click_stops_the_sending(test_db):
    """AC-38: the refusal is not possible only after the click."""
    sending = _sending()
    running = _in_status(test_db, "running")

    sending.withdraw(test_db, running.package_id, now=LATER)

    assert _states(running) == ("cancelled", "withdrawn")
    with pytest.raises(_repo().InvalidState):
        _repo().advance_submission(test_db, running.id, "clicking", now=LATER)


@pytest.mark.parametrize("status", ["clicking", "unconfirmed", "confirmed"])
def test_withdraw_is_not_possible_after_the_click(test_db, status):
    sending = _sending()
    submission = _in_status(test_db, status)
    before = _states(submission)

    with pytest.raises(_repo().InvalidState):
        sending.withdraw(test_db, submission.package_id)

    assert _states(submission) == before


@pytest.mark.parametrize("status", ["submitted", "closed"])
def test_withdraw_is_not_possible_for_a_finished_application(test_db, status):
    sending = _sending()
    package = make_package(test_db, make_job(test_db), status=status)

    with pytest.raises(_repo().InvalidState):
        sending.withdraw(test_db, package.id)

    assert _fresh("ApplicationPackage", package.id).status == status


# ── The actual result of an unconfirmed Submission (AC-21) ───────────────────

@pytest.mark.parametrize("mode", ["approval", "unattended"])
def test_received_confirms_the_submission_and_makes_one_tracker_row(test_db, mode):
    sending = _sending()
    submission = _in_status(test_db, "unconfirmed", mode=mode)

    sending.resolve_result(test_db, submission.id, received=True, now=LATER)

    row = _fresh("Submission", submission.id)
    assert (row.status, _utc(row.resolved_at)) == ("confirmed", LATER)
    package = _fresh("ApplicationPackage", submission.package_id)
    assert (package.status, package.submitted_via) == ("submitted", mode)
    assert [t.id for t in _tracker_rows(test_db)] == [package.application_id]
    assert trial_run(_repo().submission_records(test_db, "approval"), None).confirmed == (
        1 if mode == "approval" else 0)


def test_not_received_fails_the_submission_and_permits_a_new_approval(test_db):
    sending, repo = _sending(), _repo()
    submission = _in_status(test_db, "unconfirmed")

    sending.resolve_result(test_db, submission.id, received=False, now=LATER)

    row = _fresh("Submission", submission.id)
    assert (row.status, row.reason_code) == ("failed", "not_received")
    assert _utc(row.resolved_at) == LATER
    assert _states(submission) == ("failed", "ready")
    assert _tracker_rows(test_db) == []
    again = repo.enqueue_submission(test_db, row.package_id, row.snapshot_id, now=LATER)
    assert again.id != submission.id


@pytest.mark.parametrize("received", [True, False])
@pytest.mark.parametrize("status", ["queued", "running", "clicking", "confirmed", "failed",
                                    "handoff", "cancelled"])
def test_only_an_unconfirmed_submission_gets_a_result(test_db, status, received):
    sending = _sending()
    submission = _in_status(test_db, status)
    before, tracker = _states(submission), len(_tracker_rows(test_db))

    with pytest.raises(_repo().InvalidState):
        sending.resolve_result(test_db, submission.id, received=received)

    assert _states(submission) == before
    assert len(_tracker_rows(test_db)) == tracker


# ── An answer that changed during the sending (AC-21, AC-40) ─────────────────

def _question(answer_id, value, options):
    return {"question_id": "q1", "text": "Do you have a work permit for Germany?",
            "required": True, "options": options, "kind": "work_permit", "country": "DE",
            "value": value, "source": "verified_answer", "verified_answer_id": str(answer_id)}


def _fact(answer_id, text):
    return {"fact_id": "f1", "text": text, "document": "cover_letter",
            "source": "verified_answer", "source_ref": str(answer_id)}


def _unconfirmed_with(db, *, answers=(), facts=()):
    """An unconfirmed Submission whose draft and copy use these answers and facts."""
    repo = _repo()
    package = make_package(db, make_job(db), answers=list(answers), facts=list(facts),
                           open_items=[])
    copy = make_snapshot(db, package, answers=list(answers), facts=list(facts))
    submission = repo.enqueue_submission(db, package.id, copy.id, now=NOW)
    for status in ("running", "clicking"):
        repo.advance_submission(db, submission.id, status, now=NOW)
    return submission


def _finish_unconfirmed(db, submission):
    _repo().advance_submission(db, submission.id, "unconfirmed", now=NOW)


def _permit_case(db, value="yes", options=()):
    answer = make_verified_answer(db, value="yes")
    return answer, _unconfirmed_with(db, answers=[_question(answer.id, value, list(options))])


def _fact_case(db):
    answer = make_verified_answer(db, kind="fact", country=None, value="I led a team.")
    return answer, _unconfirmed_with(db, facts=[_fact(answer.id, "I led a team.")])


@pytest.mark.parametrize("case,new_value", [
    (_permit_case, None), (_permit_case, "no"), (_fact_case, None),
    (_fact_case, "I led two teams.")],
    ids=["answer-removed", "answer-changed", "fact-removed", "fact-changed"])
def test_not_received_with_an_old_answer_needs_input(test_db, case, new_value):
    """The answer changes while the click runs, thus T14 does not touch this package."""
    sending, answers = _sending(), _answers()
    answer, submission = case(test_db)
    answer_id = str(answer.id)
    if new_value is None:
        answers.remove_answer(test_db, answer.id)
    else:
        answers.change_answer(test_db, answer.id, new_value)
    _finish_unconfirmed(test_db, submission)

    sending.resolve_result(test_db, submission.id, received=False, now=LATER)

    assert _states(submission) == ("failed", "needs_input")
    package = _fresh("ApplicationPackage", submission.package_id)
    assert package.reason_code == "answer_removed"
    assert answer_id not in [a.get("verified_answer_id") for a in package.answers]
    assert answer_id not in [f.get("source_ref") for f in package.facts]
    assert {item["ref_id"] for item in package.open_items} & {"q1", "f1"}


@pytest.mark.parametrize("value,options", [
    ("yes", []), ("Yes", ["Yes", "No"]), ("Ja", ["Ja", "Nein"])])
def test_not_received_with_the_same_answer_in_the_option_form_is_ready(test_db, value, options):
    sending = _sending()
    _, submission = _permit_case(test_db, value=value, options=options)
    _finish_unconfirmed(test_db, submission)

    sending.resolve_result(test_db, submission.id, received=False, now=LATER)

    assert _states(submission) == ("failed", "ready")


def test_not_received_with_an_unchanged_fact_is_ready(test_db):
    sending = _sending()
    _, submission = _fact_case(test_db)
    _finish_unconfirmed(test_db, submission)

    sending.resolve_result(test_db, submission.id, received=False, now=LATER)

    assert _states(submission) == ("failed", "ready")


@pytest.mark.parametrize("new_value,status", [
    ("5 years of Rust experience.", "ready"), ("6 years of Rust experience.", "needs_input")])
def test_the_content_of_a_fact_counts_and_not_its_confirmation_time(test_db, new_value, status):
    """The fact is a fixed form of the answer (T12), so the two texts are not equal."""
    sending = _sending()
    answer = make_verified_answer(test_db, kind="fact", country=None,
                                  value="5 years of Rust experience.")
    submission = _unconfirmed_with(
        test_db, facts=[_fact(answer.id, "I have 5 years of Rust experience.")])
    _answers().change_answer(test_db, answer.id, new_value)
    _finish_unconfirmed(test_db, submission)

    sending.resolve_result(test_db, submission.id, received=False, now=LATER)

    assert _states(submission) == ("failed", status)


def test_received_stays_submitted_when_the_answer_is_removed(test_db):
    sending = _sending()
    answer, submission = _permit_case(test_db)
    _answers().remove_answer(test_db, answer.id)
    _finish_unconfirmed(test_db, submission)

    sending.resolve_result(test_db, submission.id, received=True, now=LATER)

    assert _states(submission) == ("confirmed", "submitted")


# ── Marked error (AC-16, AC-12) ──────────────────────────────────────────────

@pytest.mark.parametrize("status", ["confirmed", "unconfirmed", "failed"])
def test_a_marked_error_turns_the_mode_off_and_restarts_the_trial_run(test_db, status):
    sending, repo = _sending(), _repo()
    _mode_on(test_db)
    _send(test_db, "confirmed", now=NOW - 2 * DAY)
    submission = _in_status(test_db, status)
    _, _, approved = _queued(test_db)
    _, _, unattended = _queued(test_db, mode="unattended")
    assert trial_run(repo.submission_records(test_db, "approval"), None).confirmed >= 1
    states, tracker = _states(submission), len(_tracker_rows(test_db))

    sending.mark_error(test_db, submission.id, now=LATER)

    settings = _settings(test_db)
    assert _utc(_fresh("Submission", submission.id).marked_error_at) == LATER
    assert settings.unattended_enabled_at is None
    assert settings.unattended_off_reason == "marked_error"
    assert _utc(settings.trial_run_since) == LATER
    assert trial_run(repo.submission_records(test_db, "approval"),
                     _utc(settings.trial_run_since)).confirmed == 0
    assert settings.sending_stopped_at is None
    assert _states(approved) == ("queued", "approved")
    assert _states(unattended) == ("cancelled", "ready")
    assert _states(submission) == states and len(_tracker_rows(test_db)) == tracker


def test_a_marked_error_works_without_a_settings_row(test_db):
    sending = _sending()
    submission = _in_status(test_db, "confirmed")

    sending.mark_error(test_db, submission.id, now=LATER)

    assert _utc(_settings(test_db).trial_run_since) == LATER


def test_a_second_mark_changes_nothing(test_db):
    sending = _sending()
    submission = _in_status(test_db, "confirmed")
    sending.mark_error(test_db, submission.id, now=NOW)
    before = _values(_settings(test_db))

    sending.mark_error(test_db, submission.id, now=LATER)

    assert _utc(_fresh("Submission", submission.id).marked_error_at) == NOW
    assert _values(_settings(test_db)) == before


@pytest.mark.parametrize("status", ["queued", "running", "clicking", "handoff", "cancelled"])
def test_a_submission_without_a_sending_result_cannot_be_marked(test_db, status):
    sending = _sending()
    _mode_on(test_db)
    submission = _in_status(test_db, status)
    before = _values(_settings(test_db))

    with pytest.raises(_repo().InvalidState):
        sending.mark_error(test_db, submission.id)

    assert _fresh("Submission", submission.id).marked_error_at is None
    assert _values(_settings(test_db)) == before


# ── Handoff sent by hand (AC-26) ─────────────────────────────────────────────

def test_a_handoff_sent_by_hand_makes_a_tracker_row_outside_the_trial_run(test_db):
    sending = _sending()
    _, _, handoff = _send(test_db, "handoff")

    sending.mark_submitted_manually(test_db, handoff.package_id, now=LATER)

    package = _fresh("ApplicationPackage", handoff.package_id)
    assert (package.status, package.submitted_via) == ("submitted", "manual")
    assert _utc(package.submitted_at) == LATER
    assert [t.id for t in _tracker_rows(test_db)] == [package.application_id]
    assert trial_run(_repo().submission_records(test_db, "approval"), None).confirmed == 0


@pytest.mark.parametrize("status", ["ready", "approved", "unconfirmed", "submitted", "withdrawn"])
def test_only_a_handoff_can_be_marked_as_sent_by_hand(test_db, status):
    sending = _sending()
    package = make_package(test_db, make_job(test_db), status=status)

    with pytest.raises(_repo().InvalidState):
        sending.mark_submitted_manually(test_db, package.id)

    assert _fresh("ApplicationPackage", package.id).status == status
    assert _tracker_rows(test_db) == []


# ── Accounts and logs ────────────────────────────────────────────────────────

def test_a_foreign_account_finds_no_row_and_stops_only_its_own_sending(test_db, stranger):
    sending, repo = _sending(), _repo()
    _mode_on(test_db)
    _, package, queued = _queued(test_db)
    unconfirmed = _in_status(test_db, "unconfirmed")
    handoff = _send(test_db, "handoff")[1]
    calls = (
        lambda s: sending.start_submission(s, queued.id),
        lambda s: sending.remove_from_queue(s, queued.id),
        lambda s: sending.withdraw(s, package.id),
        lambda s: sending.resolve_result(s, unconfirmed.id, received=True),
        lambda s: sending.mark_error(s, unconfirmed.id),
        lambda s: sending.mark_submitted_manually(s, handoff.id))
    before = _values(_settings(test_db))

    with stranger() as other:
        for call in calls:
            with pytest.raises(repo.NotFound):
                call(other)
        sending.stop_sending(other, now=NOW)
        sending.disable_unattended(other, now=NOW)
        sending.resume_sending(other, now=NOW)

    assert _values(_settings(test_db)) == before
    assert _states(queued) == ("queued", "approved")
    assert _states(unconfirmed) == ("unconfirmed", "unconfirmed")
    assert _fresh("ApplicationPackage", handoff.id).status == "handoff"


def test_the_logs_have_ids_but_no_company_and_no_title(test_db, caplog):
    sending = _sending()
    caplog.set_level(logging.DEBUG, logger="jobnavigator.apply")
    values = dict(company="Secretname GmbH", title="Hidden Title")
    _, package, queued = _queued(test_db, **values)

    sending.stop_sending(test_db)
    sending.resume_sending(test_db)
    sending.withdraw(test_db, package.id)

    assert str(queued.id) in caplog.text or str(package.id) in caplog.text
    assert "Secretname" not in caplog.text and "Hidden Title" not in caplog.text
