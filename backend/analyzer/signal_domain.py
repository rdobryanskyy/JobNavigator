"""Signal domain invariants — pure functions that enforce business rules.

Five rules:
1. compute_penalty    — 20 points per matched signal, capped at 40 (AC-14).
2. assert_no_duplicate — rejects a signal whose (category, value) already exists (AC-07).
3. assert_active_limit — rejects when the account already has 100 active signals (spec §6.1).
4. assert_account_owns — rejects when the signal belongs to a different account (AC-11).
5. signal_matches_job  — returns True when a signal value appears in a job description (ADR-0003).
"""

_PENALTY_PER_SIGNAL = 20
_PENALTY_CAP = 40
_ACTIVE_SIGNAL_LIMIT = 100


def compute_penalty(matched_count: int) -> int:
    """Return the total signal penalty: 20 per match, capped at 40 (AC-14).

    Args:
        matched_count: Number of active signals that fired against a job.

    Returns:
        Integer penalty in the range [0, 40].
    """
    return min(matched_count * _PENALTY_PER_SIGNAL, _PENALTY_CAP)


def assert_no_duplicate(existing_signals, category: str, normalized_value: str) -> None:
    """Raise ValueError when a signal with the same category and normalized value exists (AC-07).

    Args:
        existing_signals: Iterable of Signal-like objects with .category and .normalized_value.
        category: Category of the new signal.
        normalized_value: Normalized value of the new signal.

    Raises:
        ValueError: When a duplicate is found.
    """
    for sig in existing_signals:
        if sig.category == category and sig.normalized_value == normalized_value:
            raise ValueError(
                f"Signal already exists: category={category!r}, value={normalized_value!r}"
            )


def assert_active_limit(active_count: int, limit: int = _ACTIVE_SIGNAL_LIMIT) -> None:
    """Raise ValueError when the active signal count has reached the per-account limit (spec §6.1).

    Args:
        active_count: Current number of active signals for the account.
        limit: Maximum allowed active signals (default 100).

    Raises:
        ValueError: When active_count >= limit.
    """
    if active_count >= limit:
        raise ValueError(
            f"Active signal limit ({limit}) reached. Disable or delete existing signals first."
        )


def assert_account_owns(signal_account_id: str, requesting_account_id: str) -> None:
    """Raise ValueError when the signal belongs to a different account (AC-11).

    Args:
        signal_account_id: account_id stored on the Signal row (as a string or UUID).
        requesting_account_id: account_id of the current request (as a string or UUID).

    Raises:
        ValueError: When the two account IDs do not match.
    """
    if str(signal_account_id) != str(requesting_account_id):
        raise ValueError(
            "Signal belongs to a different account."
        )


def signal_matches_job(normalized_value: str, job_description: str) -> bool:
    """Return True when the signal value appears in the job description (case-insensitive).

    This is the text-based matching strategy from ADR-0003: Batch Re-score checks each
    active Signal by searching its normalized_value in the job's description field.

    Args:
        normalized_value: The signal's normalized_value (e.g. "German C1 required, have B1").
        job_description: The job's description text to search in.

    Returns:
        True when normalized_value appears (case-insensitive) in job_description.
    """
    if not normalized_value or not job_description:
        return False
    return normalized_value.lower() in job_description.lower()
