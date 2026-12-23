"""T29: the routes of Unattended Mode, Trial Run and Send Limits (openapi.yaml, tag unattended).

AC-12, AC-13, AC-16, AC-22, AC-25, AC-38.
`apply.master_cv_not_confirmed` of enable_unattended is not in the contract of this operation.
It is 409, as in createApplication.
"""
from datetime import timedelta

import pytest

from backend.models.db import utcnow
from backend.tests.apply_preparation_harness import confirm_systems
from backend.tests.apply_routes_harness import (  # noqa: F401 (fixtures)
    browser, client, error, ok, owner, person,
)
from backend.tests.apply_routes_sending_harness import (
    UNATTENDED, UNATTENDED_FIELDS, everything, make, mode_on, moment, settings, settings_values,
    states,
)
from backend.tests.apply_unattended_harness import trial_run, trial_submission
from backend.tests.test_apply_documents import _master
from backend.tests.test_apply_repo import stranger  # noqa: F401 (fixture)

ENABLE = {"allowed_ats": ["greenhouse"], "min_score": 80, "daily_limit": 5}
LIMITS = [("min_score", 69, 70, 100), ("min_score", 101, 70, 100), ("daily_limit", 0, 1, 10),
          ("daily_limit", 11, 1, 10)]


@pytest.fixture
def confirmed(monkeypatch):
    """The Job Seeker checked the terms of use of Greenhouse."""
    confirm_systems(monkeypatch, "greenhouse")


@pytest.fixture
def ready(test_db, confirmed):
    """A finished Trial Run and a confirmed Master CV."""
    trial_run(test_db, 20)
    _master(test_db)


def _state(response):
    body = ok(response)
    assert set(body) == UNATTENDED_FIELDS, sorted(set(body) ^ UNATTENDED_FIELDS)
    return body


# ── getUnattended ────────────────────────────────────────────────────────────

def test_the_state_of_a_new_account(client, test_db):
    assert _state(client.get(UNATTENDED)) == {
        "enabled_at": None, "off_reason": None, "min_score": 80, "daily_limit": 5,
        "used_today": 0, "allowed_ats": [], "supported_ats": [],
        "trial_run": {"confirmed": 0, "required": 20, "remaining": 20, "since": None}}


def test_no_system_is_supported_before_the_terms_are_confirmed(person, test_db):
    trial_run(test_db, 20)
    _master(test_db)

    assert _state(person.get(UNATTENDED))["supported_ats"] == []
    error(person.put(UNATTENDED, json=ENABLE), 422, "apply.ats_not_supported",
          {"ats": ["greenhouse"]})
    assert settings(test_db) is None


def test_a_confirmed_system_is_supported_and_not_allowed_at_first(client, test_db, confirmed):
    body = _state(client.get(UNATTENDED))

    assert (body["supported_ats"], body["allowed_ats"]) == (["greenhouse"], [])


def test_the_state_counts_the_trial_run(client, test_db):
    trial_run(test_db, 12)
    trial_submission(test_db, status="unconfirmed")
    trial_submission(test_db, status="failed")

    assert _state(client.get(UNATTENDED))["trial_run"] == {
        "confirmed": 12, "required": 20, "remaining": 8, "since": None}


def test_used_today_counts_the_started_unattended_submissions(client, test_db):
    make(test_db, "confirmed", mode="unattended", started_at=utcnow())
    make(test_db, "failed", mode="unattended", started_at=utcnow())
    make(test_db, "confirmed", mode="unattended", started_at=utcnow() - timedelta(hours=30))
    make(test_db, "confirmed", started_at=utcnow())
    make(test_db, mode="unattended")

    assert _state(client.get(UNATTENDED))["used_today"] == 2


@pytest.mark.parametrize("reason", ["three_failures", "marked_error", "sending_stopped",
                                    "turned_off"])
def test_the_state_shows_why_the_mode_is_off(client, test_db, reason):
    mode_on(test_db, unattended_enabled_at=None, unattended_off_reason=reason)

    assert _state(client.get(UNATTENDED))["off_reason"] == reason


# ── enableUnattended (AC-12, AC-25) ──────────────────────────────────────────

def test_enable_turns_the_mode_on(person, test_db, ready):
    body = _state(person.put(UNATTENDED, json=ENABLE))

    assert moment(body["enabled_at"]) and body["off_reason"] is None
    assert (body["allowed_ats"], body["min_score"], body["daily_limit"]) == (
        ["greenhouse"], 80, 5)
    assert body["trial_run"]["remaining"] == 0


@pytest.mark.parametrize("score,limit", [(70, 1), (100, 10)])
def test_the_limits_of_the_ranges_are_allowed(person, test_db, ready, score, limit):
    body = _state(person.put(UNATTENDED, json={**ENABLE, "min_score": score,
                                               "daily_limit": limit}))

    assert (body["min_score"], body["daily_limit"]) == (score, limit)


def test_enable_of_a_mode_that_is_on_saves_the_limits_and_keeps_the_time(person, test_db, ready):
    first = _state(person.put(UNATTENDED, json=ENABLE))

    body = _state(person.put(UNATTENDED, json={**ENABLE, "min_score": 90, "daily_limit": 2}))

    assert (body["min_score"], body["daily_limit"]) == (90, 2)
    assert body["enabled_at"] == first["enabled_at"]


def test_enable_without_a_trial_run_is_409_with_the_rest(person, test_db, confirmed):
    trial_run(test_db, 12)
    _master(test_db)

    error(person.put(UNATTENDED, json=ENABLE), 409, "apply.trial_run_incomplete",
          {"confirmed": 12, "required": 20, "remaining": 8})

    assert settings(test_db) is None


def test_enable_while_sending_is_stopped_is_409(person, test_db, ready):
    mode_on(test_db, unattended_enabled_at=None, sending_stopped_at=utcnow())
    before = settings_values(test_db)

    error(person.put(UNATTENDED, json=ENABLE), 409, "apply.sending_stopped")

    assert settings_values(test_db) == before


def test_enable_without_a_confirmed_master_cv_is_409(person, test_db, confirmed):
    trial_run(test_db, 20)

    error(person.put(UNATTENDED, json=ENABLE), 409, "apply.master_cv_not_confirmed")

    assert settings(test_db) is None


@pytest.mark.parametrize("field,value,minimum,maximum", LIMITS)
def test_enable_with_a_value_out_of_range_saves_nothing(person, test_db, ready, field, value,
                                                        minimum, maximum):
    error(person.put(UNATTENDED, json={**ENABLE, field: value}), 422, "apply.out_of_range",
          {"field": field, "minimum": minimum, "maximum": maximum})

    assert settings(test_db) is None


@pytest.mark.parametrize("systems,code,details", [
    ([], "apply.no_allowed_ats", None),
    (["greenhouse", "example"], "apply.ats_not_supported", {"ats": ["example"]})])
def test_enable_with_wrong_systems_is_422(person, test_db, ready, systems, code, details):
    error(person.put(UNATTENDED, json={**ENABLE, "allowed_ats": systems}), 422, code, details)

    assert settings(test_db) is None


@pytest.mark.parametrize("body,field", [
    ({"min_score": 80, "daily_limit": 5}, "allowed_ats"),
    ({**ENABLE, "min_score": 80.5}, "min_score"),
    ({**ENABLE, "daily_limit": None}, "daily_limit"),
    ({**ENABLE, "allowed_ats": "greenhouse"}, "allowed_ats"),
    ({**ENABLE, "enabled_at": None}, "enabled_at")])
def test_a_wrong_enable_body_is_422(person, test_db, ready, body, field):
    error(person.put(UNATTENDED, json=body), 422, "apply.invalid_value", {"field": field})

    assert settings(test_db) is None


# ── updateSendLimits (AC-25) ─────────────────────────────────────────────────

def test_a_patch_saves_the_values_and_does_not_turn_the_mode_on(person, test_db, confirmed):
    body = _state(person.patch(UNATTENDED, json={"min_score": 85}))

    assert (body["enabled_at"], body["min_score"], body["daily_limit"]) == (None, 85, 5)
    body = _state(person.patch(UNATTENDED, json={"allowed_ats": ["greenhouse"],
                                                 "daily_limit": 7}))
    assert (body["min_score"], body["daily_limit"], body["allowed_ats"]) == (
        85, 7, ["greenhouse"])
    assert _state(person.patch(UNATTENDED, json={"allowed_ats": []}))["allowed_ats"] == []


def test_a_patch_of_a_mode_that_is_on_keeps_it_on(person, test_db, confirmed):
    mode_on(test_db)
    enabled_at = _state(person.get(UNATTENDED))["enabled_at"]

    body = _state(person.patch(UNATTENDED, json={"daily_limit": 3}))

    assert (body["enabled_at"], body["daily_limit"]) == (enabled_at, 3)


@pytest.mark.parametrize("field,value,minimum,maximum", LIMITS)
def test_a_patch_out_of_range_saves_nothing(person, test_db, field, value, minimum, maximum):
    mode_on(test_db)
    before = settings_values(test_db)
    other = "daily_limit" if field == "min_score" else "min_score"

    error(person.patch(UNATTENDED, json={field: value, other: {"daily_limit": 2,
                                                              "min_score": 90}[other]}),
          422, "apply.out_of_range", {"field": field, "minimum": minimum, "maximum": maximum})

    assert settings_values(test_db) == before


@pytest.mark.parametrize("systems,code,details", [
    ([], "apply.no_allowed_ats", None),
    (["example"], "apply.ats_not_supported", {"ats": ["example"]})])
def test_a_patch_with_wrong_systems_saves_nothing(person, test_db, confirmed, systems, code,
                                                  details):
    mode_on(test_db)
    before = settings_values(test_db)

    error(person.patch(UNATTENDED, json={"allowed_ats": systems, "min_score": 90}), 422, code,
          details)

    assert settings_values(test_db) == before


@pytest.mark.parametrize("body,field", [
    ({}, None), ({"min_score": None}, "min_score"), ({"allowed_ats": None}, "allowed_ats"),
    ({"enabled_at": None}, "enabled_at")])
def test_a_wrong_patch_body_is_422(person, test_db, body, field):
    error(person.patch(UNATTENDED, json=body), 422, "apply.invalid_value", {"field": field})

    assert settings(test_db) is None


# ── disableUnattended (AC-38) ────────────────────────────────────────────────

def test_disable_turns_off_only_the_mode(person, test_db):
    mode_on(test_db)
    approved, unattended = make(test_db), make(test_db, mode="unattended")

    body = _state(person.delete(UNATTENDED))

    assert (body["enabled_at"], body["off_reason"]) == (None, "turned_off")
    assert settings(test_db).sending_stopped_at is None
    assert states(test_db, unattended) == ("cancelled", "ready")
    assert states(test_db, approved) == ("queued", "approved")


def test_a_second_disable_changes_nothing(person, test_db):
    mode_on(test_db)
    first = _state(person.delete(UNATTENDED))
    before = everything(test_db)

    assert _state(person.delete(UNATTENDED)) == first
    assert everything(test_db) == before


# ── One account only (AC-22) ─────────────────────────────────────────────────

def test_a_change_of_the_limits_stays_in_its_account(person, test_db, stranger, ready):
    with stranger() as other:
        mode_on(other)
        make(other, mode="unattended")
        before = everything(other)

    ok(person.put(UNATTENDED, json=ENABLE))
    ok(person.patch(UNATTENDED, json={"min_score": 95}))
    ok(person.delete(UNATTENDED))

    with stranger() as other:
        assert everything(other) == before
