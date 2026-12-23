"""Conditions of Unattended Mode, Trial Run, the failure series and Send Limits.

The functions get values, not a database session.
"""
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from .shapes import Consent, Fact, OpenItem, Question

DEFAULT_MIN_SCORE = 80
DEFAULT_DAILY_LIMIT = 5
MIN_SCORE_RANGE = (70, 100)
DAILY_LIMIT_RANGE = (1, 10)
TRIAL_RUN_REQUIRED = 20
FAILURE_SERIES_LENGTH = 3
_FAILURES = ("failed", "unconfirmed")


@dataclass(frozen=True)
class UnattendedCheck:
    unattended_enabled: bool
    used_today: int
    daily_limit: int
    score: int | None
    min_score: int
    open_items: Sequence[OpenItem]
    questions: Sequence[Question]
    answers_valid_until: Mapping[str, datetime | None]  # id of each Verified Answer that exists
    now: datetime
    facts: Sequence[Fact]
    vacancy_closed: bool
    content_changed: bool
    company: str | None
    blocklist_match: bool
    company_similar: bool
    role_similar: bool
    ats: str | None
    allowed_ats: Collection[str]
    consents: Sequence[Consent]
    data_processing_consent_ids: Collection[str]
    source_trusted: bool


def _answer_valid(answer_id: str | None, check: UnattendedCheck) -> bool:
    """The Verified Answer exists and did not expire."""
    if answer_id not in check.answers_valid_until:
        return False
    valid_until = check.answers_valid_until[answer_id]
    return valid_until is None or valid_until > check.now


def _question_verified(question: Question, check: UnattendedCheck) -> bool:
    if question["value"] is None:
        return not question["required"]
    return (question["source"] == "verified_answer"
            and _answer_valid(question["verified_answer_id"], check))


def _fact_verified(fact: Fact, check: UnattendedCheck) -> bool:
    if fact["source"] == "verified_answer":
        return _answer_valid(fact["source_ref"], check)
    return bool(fact["source"] and fact["source_ref"])


def _content_verified(check: UnattendedCheck) -> bool:
    """Complete, each fact has a source, each answer is a valid Verified Answer."""
    return (not check.open_items
            and all(_fact_verified(fact, check) for fact in check.facts)
            and all(_question_verified(question, check) for question in check.questions))


def _consent_allowed(consent: Consent, data_processing_ids: Collection[str]) -> bool:
    """The only mandatory consent is data processing, and the Job Seeker did not refuse it.
    Optional consents stay empty."""
    if consent["required"] is None:
        return False
    if consent["required"]:
        return consent["accepted"] and consent["consent_id"] in data_processing_ids
    return not consent["accepted"]


def unmet_conditions(check: UnattendedCheck) -> tuple[str, ...]:
    """Reason codes of the unmet conditions of AC-13. Empty: all conditions are met."""
    results = (
        ("unattended_off", check.unattended_enabled),
        ("daily_limit_reached", check.used_today < check.daily_limit),
        ("score_below_minimum", check.score is not None and check.score >= check.min_score),
        # The contract has no code for a missing document or a fact without a source
        ("answer_not_verified", _content_verified(check)),
        ("vacancy_closed", not check.vacancy_closed),
        ("content_changed", not check.content_changed),
        ("employer_unknown", bool(check.company)),
        ("blocklist_match", not check.blocklist_match),
        ("company_similar", not check.company_similar),
        ("role_similar", not check.role_similar),
        ("ats_not_allowed", check.ats in check.allowed_ats),
        ("consent_not_allowed",
         all(_consent_allowed(c, check.data_processing_consent_ids) for c in check.consents)),
        ("source_not_trusted", check.source_trusted),
    )
    return tuple(code for code, met in results if not met)


@dataclass(frozen=True)
class SubmissionRecord:
    mode: str  # approval, unattended
    status: str
    finished_at: datetime | None
    marked_error_at: datetime | None


@dataclass(frozen=True)
class TrialRun:
    confirmed: int
    required: int
    remaining: int
    since: datetime | None  # time of the last marked error


def trial_run(records: Iterable[SubmissionRecord], since: datetime | None) -> TrialRun:
    """Only a marked error starts the count again. Other results do not change it (AC-12)."""
    confirmed = sum(
        1 for r in records
        if r.mode == "approval" and r.status == "confirmed" and r.marked_error_at is None
        and (since is None or r.finished_at > since)
    )
    return TrialRun(confirmed, TRIAL_RUN_REQUIRED,
                    max(TRIAL_RUN_REQUIRED - confirmed, 0), since)


def three_failures_in_a_row(records: Iterable[SubmissionRecord],
                            since: datetime | None = None) -> bool:
    """AC-16. Only finished Unattended Submissions count. A Handoff does not break the series.

    `since` is the time when the Job Seeker enabled the mode: an older series does not count.
    """
    counted = sorted(
        (r for r in records
         if r.mode == "unattended" and r.status in ("confirmed", *_FAILURES)
         and (since is None or r.finished_at > since)),
        key=lambda r: r.finished_at,
    )
    last = counted[-FAILURE_SERIES_LENGTH:]
    return len(last) == FAILURE_SERIES_LENGTH and all(r.status in _FAILURES for r in last)


def _check_range(name: str, value: int, bounds: tuple[int, int]) -> None:
    low, high = bounds
    if not low <= value <= high:
        raise ValueError(f"{name} must be from {low} to {high}")


def validate_send_limits(min_score: int, daily_limit: int) -> None:
    _check_range("Minimum score", min_score, MIN_SCORE_RANGE)
    _check_range("Daily limit", daily_limit, DAILY_LIMIT_RANGE)


def validate_allowed_ats(allowed_ats: Collection[str], supported_ats: Collection[str]) -> None:
    """Unattended Mode must have one or more supported systems (AC-25)."""
    if not allowed_ats:
        raise ValueError("Allow one or more recruitment systems")
    unsupported = sorted(set(allowed_ats) - set(supported_ats))
    if unsupported:
        raise ValueError(f"Recruitment systems without support: {', '.join(unsupported)}")
