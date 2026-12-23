"""T3: time rules, the conditions of AC-13, Trial Run, the failure streak and Send Limits.

The functions get values, not a database session.
"""
import importlib
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

UTC = timezone.utc
BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)
SECOND = timedelta(seconds=1)


def _domain(name):
    return importlib.import_module(f"backend.apply.domain.{name}")


def _utc(*parts):
    return datetime(*parts, tzinfo=UTC)


# ── Approval: 72 hours (AC-05) ──────────────────────────────────────────────

@pytest.mark.parametrize("age,expired", [
    (timedelta(0), False),
    (timedelta(hours=72) - SECOND, False),
    (timedelta(hours=72), True),
    (timedelta(hours=72) + SECOND, True),
])
def test_approval_expires_after_72_hours(age, expired):
    timing = _domain("timing")
    assert timing.approval_expired(NOW - age, NOW) is expired


def test_approval_expiry_time():
    timing = _domain("timing")
    assert timing.approval_expires_at(NOW) == NOW + timedelta(hours=72)


def test_approval_counts_real_hours_across_the_clock_change():
    """Berlin loses one hour on 2027-03-28. The Approval still lasts 72 real hours."""
    timing = _domain("timing")
    approved = datetime(2027, 3, 27, 12, 0, tzinfo=BERLIN)     # 11:00 UTC
    assert timing.approval_expired(approved, _utc(2027, 3, 30, 10, 59, 59)) is False
    assert timing.approval_expired(approved, _utc(2027, 3, 30, 11, 0)) is True


# ── Verified Answer: 90 days (AC-07) ────────────────────────────────────────

@pytest.mark.parametrize("kind", ["salary", "notice_period", "start_date"])
def test_dated_answer_expires_after_90_days(kind):
    timing = _domain("timing")
    confirmed = NOW - timedelta(days=90)
    assert timing.answer_expires_at(kind, confirmed) == NOW
    assert timing.answer_expired(kind, confirmed, NOW - SECOND) is False
    assert timing.answer_expired(kind, confirmed, NOW) is True


@pytest.mark.parametrize("kind", [
    "work_permit", "work_permit_type", "visa_sponsorship_now", "visa_sponsorship_future",
    "language_level", "fact", "other",
])
def test_other_answers_do_not_expire(kind):
    timing = _domain("timing")
    confirmed = NOW - timedelta(days=3650)
    assert timing.answer_expires_at(kind, confirmed) is None
    assert timing.answer_expired(kind, confirmed, NOW) is False


# ── The day in Europe/Berlin (AC-13) ────────────────────────────────────────

@pytest.mark.parametrize("now,start,end", [
    # winter, UTC+1
    (_utc(2027, 1, 15, 12, 0), _utc(2027, 1, 14, 23, 0), _utc(2027, 1, 15, 23, 0)),
    # the last second of a day, then the first second of the next day
    (_utc(2027, 1, 15, 22, 59, 59), _utc(2027, 1, 14, 23, 0), _utc(2027, 1, 15, 23, 0)),
    (_utc(2027, 1, 15, 23, 0), _utc(2027, 1, 15, 23, 0), _utc(2027, 1, 16, 23, 0)),
    # summer, UTC+2
    (_utc(2027, 7, 15, 22, 30), _utc(2027, 7, 15, 22, 0), _utc(2027, 7, 16, 22, 0)),
    # the change to summer time: a day of 23 hours
    (_utc(2027, 3, 28, 12, 0), _utc(2027, 3, 27, 23, 0), _utc(2027, 3, 28, 22, 0)),
    # the change to winter time: a day of 25 hours
    (_utc(2027, 10, 31, 12, 0), _utc(2027, 10, 30, 22, 0), _utc(2027, 10, 31, 23, 0)),
])
def test_berlin_day_bounds(now, start, end):
    timing = _domain("timing")
    assert timing.berlin_day_bounds(now) == (start, end)


# ── The pause between two Submissions ───────────────────────────────────────

def test_next_submission_waits_two_minutes():
    timing = _domain("timing")
    assert timing.next_submission_not_before(NOW) == NOW + timedelta(minutes=2)


def test_the_first_submission_does_not_wait():
    timing = _domain("timing")
    assert timing.next_submission_not_before(None) is None


# ── The conditions of AC-13 ─────────────────────────────────────────────────

def _question(**changes):
    return {"question_id": "q1", "text": "Work permit in Germany?", "required": True,
            "options": [], "kind": "work_permit", "country": "DE", "value": "yes",
            "source": "verified_answer", "verified_answer_id": "a1", **changes}


def _consent(consent_id="c1", required=True, accepted=True):
    return {"consent_id": consent_id, "text": "Data processing", "required": required,
            "accepted": accepted}


def _fact(**changes):
    return {"fact_id": "f1", "text": "5 years of C#", "document": "cv",
            "source": "master_cv", "source_ref": "experience.0", **changes}


def _passing(**changes):
    """Values that obey each condition. A test changes only what it examines."""
    return {
        "unattended_enabled": True, "used_today": 4, "daily_limit": 5,
        "score": 80, "min_score": 80,
        "open_items": [], "questions": [_question()],
        "answers_valid_until": {"a1": None}, "now": NOW, "facts": [_fact()],
        "vacancy_closed": False, "content_changed": False,
        "company": "Example GmbH", "blocklist_match": False, "company_similar": False,
        "role_similar": False,
        "ats": "greenhouse", "allowed_ats": ["greenhouse"],
        "consents": [_consent()], "data_processing_consent_ids": {"c1"},
        "source_trusted": True,
        **changes,
    }


def _unmet(**changes):
    conditions = _domain("conditions")
    return conditions.unmet_conditions(conditions.UnattendedCheck(**_passing(**changes)))


def test_all_conditions_met():
    assert _unmet() == ()


@pytest.mark.parametrize("changes", [
    {"questions": []},
    {"consents": [], "data_processing_consent_ids": set()},
    {"consents": [_consent(), _consent("c2", required=False, accepted=False)]},
    {"questions": [_question(), _question(question_id="q2", required=False, value=None,
                                          source=None, verified_answer_id=None)]},
    {"answers_valid_until": {"a1": NOW + SECOND}},
    {"score": 100},
], ids=["no-questions", "no-consents", "empty-optional-consent", "empty-optional-question",
        "answer-still-valid", "high-score"])
def test_permitted_variants_meet_the_conditions(changes):
    assert _unmet(**changes) == ()


@pytest.mark.parametrize("changes,code", [
    ({"unattended_enabled": False}, "unattended_off"),
    ({"used_today": 5}, "daily_limit_reached"),
    ({"score": 79}, "score_below_minimum"),
    ({"score": None}, "score_below_minimum"),
    ({"questions": [_question(value=None, source=None, verified_answer_id=None)]},
     "answer_not_verified"),
    ({"questions": [_question(source="model_draft", verified_answer_id=None)]},
     "answer_not_verified"),
    ({"questions": [_question(source="job_seeker", verified_answer_id=None)]},
     "answer_not_verified"),
    ({"answers_valid_until": {"a1": NOW}}, "answer_not_verified"),        # expired
    ({"answers_valid_until": {}}, "answer_not_verified"),                 # deleted
    ({"open_items": [{"kind": "answer_to_confirm", "ref_id": "q1"}]}, "answer_not_verified"),
    ({"vacancy_closed": True}, "vacancy_closed"),
    ({"content_changed": True}, "content_changed"),
    ({"company": None}, "employer_unknown"),
    ({"blocklist_match": True}, "blocklist_match"),
    ({"company_similar": True}, "company_similar"),
    ({"role_similar": True}, "role_similar"),
    ({"ats": "personio"}, "ats_not_allowed"),
    ({"ats": None}, "ats_not_allowed"),
    ({"allowed_ats": []}, "ats_not_allowed"),
    ({"data_processing_consent_ids": set()}, "consent_not_allowed"),      # another required one
    ({"consents": [_consent(), _consent("c2")]}, "consent_not_allowed"),
    ({"consents": [_consent(required=None)]}, "consent_not_allowed"),     # unclear
    ({"consents": [_consent(accepted=False)]}, "consent_not_allowed"),    # refused
    ({"consents": [_consent(), _consent("c2", required=None, accepted=False)]},
     "consent_not_allowed"),
    ({"consents": [_consent(), _consent("c2", required=False)]}, "consent_not_allowed"),
    ({"source_trusted": False}, "source_not_trusted"),
])
def test_one_unmet_condition_is_named(changes, code):
    assert _unmet(**changes) == (code,)


@pytest.mark.parametrize("changes", [
    {"open_items": [{"kind": "document_missing", "ref_id": "cover_letter"}]},
    {"facts": [_fact(source=None, source_ref=None)]},
    {"facts": [_fact(source="verified_answer", source_ref="deleted")]},
    {"facts": [_fact(source="verified_answer", source_ref="a2")],
     "answers_valid_until": {"a1": None, "a2": NOW}},
], ids=["incomplete", "fact-without-source", "fact-with-deleted-answer",
        "fact-with-expired-answer"])
def test_incomplete_application_or_fact_without_source_blocks(changes):
    """The contract has no special code for these two, so the test accepts one known code."""
    states = _domain("states")
    unmet = _unmet(**changes)
    assert len(unmet) == 1
    assert unmet[0] in states.REASON_CODES


def test_each_unmet_condition_is_named_once():
    unmet = _unmet(score=10, source_trusted=False, answers_valid_until={},
                   questions=[_question(), _question(question_id="q2")])
    assert sorted(unmet) == ["answer_not_verified", "score_below_minimum", "source_not_trusted"]


# ── Trial Run (AC-12) ───────────────────────────────────────────────────────

def _record(status, mode="approval", hours_ago=1, marked_error=False):
    conditions = _domain("conditions")
    finished = NOW - timedelta(hours=hours_ago)
    return conditions.SubmissionRecord(
        mode=mode, status=status, finished_at=finished,
        marked_error_at=finished if marked_error else None,
    )


def _trial(records, since=None):
    return _domain("conditions").trial_run(records, since)


@pytest.mark.parametrize("confirmed,remaining", [(0, 20), (19, 1), (20, 0), (25, 0)])
def test_trial_run_counts_down_from_20(confirmed, remaining):
    state = _trial([_record("confirmed") for _ in range(confirmed)])
    assert (state.confirmed, state.required, state.remaining) == (confirmed, 20, remaining)


@pytest.mark.parametrize("status", ["failed", "unconfirmed", "handoff", "cancelled", "queued"])
def test_trial_run_ignores_other_results_without_a_reset(status):
    records = [_record("confirmed", hours_ago=3), _record(status, hours_ago=2),
               _record("confirmed")]
    assert _trial(records).remaining == 18


def test_trial_run_ignores_unattended_submissions():
    assert _trial([_record("confirmed", mode="unattended")]).remaining == 20


def test_trial_run_starts_again_after_a_marked_error():
    since = NOW - timedelta(hours=5)
    records = [_record("confirmed", hours_ago=9),
               _record("confirmed", hours_ago=5, marked_error=True),
               _record("confirmed", hours_ago=1)]
    state = _trial(records, since)
    assert (state.confirmed, state.remaining, state.since) == (1, 19, since)


# ── Three failures in a row (AC-16) ─────────────────────────────────────────

def _series(*statuses, mode="unattended"):
    """Records from the oldest to the newest."""
    return [_record(status, mode=mode, hours_ago=len(statuses) - index)
            for index, status in enumerate(statuses)]


@pytest.mark.parametrize("statuses,reached", [
    ((), False),
    (("failed", "failed"), False),
    (("failed", "failed", "failed"), True),
    (("failed", "unconfirmed", "failed"), True),
    (("failed", "failed", "confirmed"), False),
    (("failed", "failed", "confirmed", "failed"), False),
    (("confirmed", "failed", "failed", "failed"), True),
    # a Handoff does not count and does not break the series
    (("failed", "handoff", "failed", "handoff", "failed"), True),
    (("failed", "failed", "handoff"), False),
    (("handoff", "handoff", "handoff"), False),
    # a cancelled or open Submission does not count and does not break the series
    (("failed", "cancelled", "failed", "queued", "failed"), True),
])
def test_three_failures_in_a_row(statuses, reached):
    conditions = _domain("conditions")
    assert conditions.three_failures_in_a_row(_series(*statuses)) is reached


def test_the_series_follows_the_finish_time_not_the_list_order():
    conditions = _domain("conditions")
    records = _series("failed", "failed", "confirmed", "failed")
    assert conditions.three_failures_in_a_row(list(reversed(records))) is False


def test_approval_submissions_neither_count_nor_break_the_series():
    conditions = _domain("conditions")
    assert conditions.three_failures_in_a_row(
        _series("failed", "failed", "failed", mode="approval")) is False
    mixed = [*_series("failed", "failed", "failed"), _record("confirmed", hours_ago=0)]
    assert conditions.three_failures_in_a_row(mixed) is True


# ── Send Limits (AC-25) ─────────────────────────────────────────────────────

def test_default_send_limits():
    conditions = _domain("conditions")
    assert (conditions.DEFAULT_MIN_SCORE, conditions.DEFAULT_DAILY_LIMIT) == (80, 5)


@pytest.mark.parametrize("min_score,daily_limit", [(70, 1), (100, 10), (80, 5)])
def test_send_limits_inside_the_range(min_score, daily_limit):
    conditions = _domain("conditions")
    conditions.validate_send_limits(min_score, daily_limit)


@pytest.mark.parametrize("min_score,daily_limit,allowed_range", [
    (69, 5, ("70", "100")),
    (101, 5, ("70", "100")),
    (80, 0, ("1", "10")),
    (80, 11, ("1", "10")),
])
def test_send_limits_outside_the_range_show_the_range(min_score, daily_limit, allowed_range):
    conditions = _domain("conditions")
    with pytest.raises(ValueError) as error:
        conditions.validate_send_limits(min_score, daily_limit)
    assert all(bound in str(error.value) for bound in allowed_range)


def test_unattended_mode_needs_one_allowed_system():
    conditions = _domain("conditions")
    conditions.validate_allowed_ats(["greenhouse"], supported_ats=["greenhouse", "personio"])
    with pytest.raises(ValueError):
        conditions.validate_allowed_ats([], supported_ats=["greenhouse"])


def test_unattended_mode_refuses_an_unsupported_system():
    conditions = _domain("conditions")
    with pytest.raises(ValueError):
        conditions.validate_allowed_ats(["workday"], supported_ats=["greenhouse"])


def test_failures_before_the_mode_was_enabled_do_not_count():
    """AC-16: the Job Seeker enabled the mode again, so a new series starts."""
    conditions = _domain("conditions")
    records = _series("failed", "failed", "failed")
    enabled_at = max(r.finished_at for r in records)
    assert conditions.three_failures_in_a_row(records, since=enabled_at) is False
    assert conditions.three_failures_in_a_row(records, since=None) is True
