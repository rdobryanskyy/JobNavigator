"""Time rules. A time without a zone is UTC, as SQLite returns it.

Durations are real time, thus each sum is in UTC.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

APPROVAL_LIFETIME = timedelta(hours=72)
DATED_ANSWER_LIFETIME = timedelta(days=90)
DATED_ANSWER_KINDS = frozenset({"salary", "notice_period", "start_date"})
SUBMISSION_PAUSE = timedelta(minutes=2)
DAY_ZONE = ZoneInfo("Europe/Berlin")


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def approval_expires_at(approved_at: datetime) -> datetime:
    return _utc(approved_at) + APPROVAL_LIFETIME


def approval_expired(approved_at: datetime, now: datetime) -> bool:
    return _utc(now) >= approval_expires_at(approved_at)


def answer_expires_at(kind: str, confirmed_at: datetime) -> datetime | None:
    """None: the answer does not expire."""
    if kind not in DATED_ANSWER_KINDS:
        return None
    return _utc(confirmed_at) + DATED_ANSWER_LIFETIME


def answer_expired(kind: str, confirmed_at: datetime, now: datetime) -> bool:
    expires_at = answer_expires_at(kind, confirmed_at)
    return expires_at is not None and _utc(now) >= expires_at


def berlin_day_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Start and end of the German day that contains `now`, in UTC. The end is not in the day."""
    day = _utc(now).astimezone(DAY_ZONE).date()
    start, end = (_utc(datetime.combine(d, time.min, DAY_ZONE))
                  for d in (day, day + timedelta(days=1)))
    return start, end


def next_submission_not_before(last_finished_at: datetime | None) -> datetime | None:
    """None: no earlier Submission, thus no pause."""
    if last_finished_at is None:
        return None
    return _utc(last_finished_at) + SUBMISSION_PAUSE
