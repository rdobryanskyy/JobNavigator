"""T29: the routes of the stop, resume and state of sending (openapi.yaml, tag sending).

AC-05, AC-15, AC-22, AC-33.
"""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from backend.apply import repo
from backend.models.db import utcnow
from backend.tests.apply_routes_harness import (  # noqa: F401 (fixtures)
    PIN, browser, client, ok, owner, person, program,
)
from backend.tests.apply_routes_sending_harness import (
    SENDING, SENDING_FIELDS, SUBS, SUMMARY, UNATTENDED, everything, make, mode_on, moment,
    settings, states, worker,
)
from backend.tests.test_apply_repo import stranger  # noqa: F401 (fixture)
from backend.tests.test_mt_auth import _set_pin

STOP, RESUME = f"{SENDING}/stop", f"{SENDING}/resume"


def _state(response):
    body = ok(response)
    assert set(body) == SENDING_FIELDS, sorted(set(body) ^ SENDING_FIELDS)
    return body


# ── getSending ───────────────────────────────────────────────────────────────

def test_the_state_of_a_new_account(client, test_db):
    assert _state(client.get(SENDING)) == {
        "stopped_at": None, "unattended_enabled": False, "queued_count": 0, "running": None,
        "worker_last_seen_at": None, "next_submission_not_before": None}


@pytest.mark.parametrize("status", ["running", "clicking"])
def test_the_state_shows_the_running_submission_and_the_queue(client, test_db, status):
    mode_on(test_db)
    sent = make(test_db, status)
    make(test_db), make(test_db, mode="unattended"), make(test_db, "unconfirmed")

    body = _state(client.get(SENDING))

    assert (body["unattended_enabled"], body["queued_count"]) == (True, 2)
    assert set(body["running"]) == SUMMARY
    assert (body["running"]["id"], body["running"]["status"]) == (str(sent.id), status)


def test_the_state_shows_an_old_worker_time_and_the_end_of_the_pause(client, test_db):
    seen, finished = utcnow() - timedelta(hours=1), utcnow()
    worker(test_db, last_seen_at=seen, last_submission_finished_at=finished)

    body = _state(client.get(SENDING))

    assert moment(body["worker_last_seen_at"]) == seen   # the dashboard warns after 60 s
    assert moment(body["next_submission_not_before"]) == finished + timedelta(minutes=2)


# ── stopSending (AC-15) ──────────────────────────────────────────────────────

@pytest.mark.parametrize("pin_set", [False, True])
def test_stop_works_without_the_pin(browser, test_db, owner, pin_set):
    if pin_set:
        _set_pin(test_db, owner, PIN)

    body = _state(browser.post(STOP))

    assert moment(body["stopped_at"]) and settings(test_db).sending_stopped_at


def test_a_program_can_stop(client, test_db, owner):
    assert _state(client.post(STOP, headers=program(owner.id)))["stopped_at"]


def test_stop_cancels_only_the_queue_without_approval(client, test_db):
    mode_on(test_db)
    approved, unattended = make(test_db), make(test_db, mode="unattended")
    running = make(test_db, "running", mode="unattended")

    body = _state(client.post(STOP))

    assert (body["unattended_enabled"], body["queued_count"]) == (False, 1)
    assert body["running"]["id"] == str(running.id)
    assert states(test_db, approved) == ("queued", "approved")
    assert states(test_db, unattended) == ("cancelled", "ready")
    assert states(test_db, running) == ("running", "approved")
    assert ok(client.get(UNATTENDED))["off_reason"] == "sending_stopped"


def test_the_running_submission_gives_its_result_after_a_stop(person, test_db):
    running = make(test_db, "clicking")
    ok(person.post(STOP))

    repo.advance_submission(test_db, running.id, "confirmed")

    assert ok(person.get(f"{SUBS}/{running.id}"))["status"] == "confirmed"
    assert _state(person.get(SENDING))["running"] is None


def test_a_second_stop_changes_nothing(client, test_db):
    make(test_db)
    first = _state(client.post(STOP))
    before = everything(test_db)

    assert _state(client.post(STOP)) == first
    assert everything(test_db) == before


# ── resumeSending ────────────────────────────────────────────────────────────

def test_resume_keeps_the_queue_and_the_mode_off(person, test_db):
    mode_on(test_db)
    approved = make(test_db, approved_at=utcnow() - timedelta(hours=100))
    ok(person.post(STOP))

    body = _state(person.post(RESUME))

    assert (body["stopped_at"], body["unattended_enabled"], body["queued_count"]) == (
        None, False, 1)
    assert states(test_db, approved) == ("queued", "approved")   # the worker cancels it


def test_a_resume_of_active_sending_changes_nothing(person, test_db):
    assert _state(person.post(RESUME))["stopped_at"] is None
    assert _state(person.post(RESUME))["stopped_at"] is None


# ── One account only (AC-22) ─────────────────────────────────────────────────

def test_the_stop_of_one_account_does_not_stop_another(person, test_db, stranger):
    with stranger() as other:
        mode_on(other)
        theirs = SimpleNamespace(id=make(other, mode="unattended").id)   # the session closes
        before = everything(other)
    make(test_db)

    ok(person.post(STOP))

    with stranger() as other:
        assert everything(other) == before
        assert states(other, theirs) == ("queued", "approved")


def test_the_stop_of_another_account_does_not_stop_this_one(client, test_db, owner, stranger):
    mode_on(test_db)
    mine = make(test_db, mode="unattended")
    with stranger() as other:
        other_id = mode_on(other).account_id

    ok(client.post(STOP, headers=program(other_id)))

    state = _state(client.get(SENDING, headers=program(owner.id)))
    assert (state["stopped_at"], state["unattended_enabled"], state["queued_count"]) == (
        None, True, 1)
    assert states(test_db, mine) == ("queued", "approved")


def test_the_state_has_nothing_of_another_account(client, test_db, stranger):
    with stranger() as other:
        mode_on(other, sending_stopped_at=utcnow())
        make(other), make(other, "running")

    body = _state(client.get(SENDING))

    assert (body["stopped_at"], body["unattended_enabled"], body["queued_count"],
            body["running"]) == (None, False, 0, None)
    assert ok(client.get(UNATTENDED))["enabled_at"] is None
