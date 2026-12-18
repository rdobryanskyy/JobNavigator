"""T2: Unit tests for signal_domain.py invariant rules.

Tests cover: dedup, penalty cap (1→20, 2→40, 3→40),
active signal limit (100), account guard, and text matching.
"""
import pytest


def test_compute_penalty_one_match():
    """One matching signal → penalty 20."""
    from backend.analyzer.signal_domain import compute_penalty
    assert compute_penalty(1) == 20


def test_compute_penalty_two_matches():
    """Two matching signals → penalty 40."""
    from backend.analyzer.signal_domain import compute_penalty
    assert compute_penalty(2) == 40


def test_compute_penalty_three_matches_capped():
    """Three matching signals → penalty capped at 40 (AC-14)."""
    from backend.analyzer.signal_domain import compute_penalty
    assert compute_penalty(3) == 40


def test_compute_penalty_zero():
    """Zero matching signals → penalty 0."""
    from backend.analyzer.signal_domain import compute_penalty
    assert compute_penalty(0) == 0


def test_compute_penalty_many():
    """Ten matching signals → still capped at 40."""
    from backend.analyzer.signal_domain import compute_penalty
    assert compute_penalty(10) == 40


def test_assert_no_duplicate_raises_on_duplicate():
    """Duplicate (category, normalized_value) raises ValueError (AC-07)."""
    from backend.analyzer.signal_domain import assert_no_duplicate

    class _FakeSig:
        def __init__(self, cat, val):
            self.category = cat
            self.normalized_value = val

    existing = [_FakeSig("language_gap", "German C1 required, have B1")]
    with pytest.raises(ValueError, match="already exists"):
        assert_no_duplicate(existing, "language_gap", "German C1 required, have B1")


def test_assert_no_duplicate_passes_different_category():
    """Different category with same value does not raise."""
    from backend.analyzer.signal_domain import assert_no_duplicate

    class _FakeSig:
        def __init__(self, cat, val):
            self.category = cat
            self.normalized_value = val

    existing = [_FakeSig("language_gap", "German C1")]
    assert_no_duplicate(existing, "domain_mismatch", "German C1")  # no raise


def test_assert_no_duplicate_passes_different_value():
    """Same category with different value does not raise."""
    from backend.analyzer.signal_domain import assert_no_duplicate

    class _FakeSig:
        def __init__(self, cat, val):
            self.category = cat
            self.normalized_value = val

    existing = [_FakeSig("language_gap", "German C1")]
    assert_no_duplicate(existing, "language_gap", "German B2")  # no raise


def test_assert_active_limit_raises_at_100():
    """Active count ≥ 100 raises ValueError (spec §6.1)."""
    from backend.analyzer.signal_domain import assert_active_limit
    with pytest.raises(ValueError, match="limit"):
        assert_active_limit(100)


def test_assert_active_limit_passes_below_100():
    """Active count < 100 does not raise."""
    from backend.analyzer.signal_domain import assert_active_limit
    assert_active_limit(99)  # no raise
    assert_active_limit(0)   # no raise


def test_assert_account_owns_raises_on_mismatch():
    """Signal owned by a different account raises ValueError (AC-11)."""
    import uuid
    from backend.analyzer.signal_domain import assert_account_owns
    owner = uuid.uuid4()
    requester = uuid.uuid4()
    with pytest.raises(ValueError, match="account"):
        assert_account_owns(str(owner), str(requester))


def test_assert_account_owns_passes_same_account():
    """Signal owned by the same account does not raise."""
    import uuid
    from backend.analyzer.signal_domain import assert_account_owns
    account_id = uuid.uuid4()
    assert_account_owns(str(account_id), str(account_id))  # no raise


def test_signal_matches_job_true():
    """Signal value found in job description → True."""
    from backend.analyzer.signal_domain import signal_matches_job
    result = signal_matches_job(
        "German C1 required",
        "Must have German C1 required. English C1 also needed.",
    )
    assert result is True


def test_signal_matches_job_false():
    """Signal value not in job description → False."""
    from backend.analyzer.signal_domain import signal_matches_job
    result = signal_matches_job(
        "Environmental law Natura 2000",
        "Great Python skills needed.",
    )
    assert result is False


def test_signal_matches_job_case_insensitive():
    """Match is case-insensitive."""
    from backend.analyzer.signal_domain import signal_matches_job
    result = signal_matches_job(
        "environmental law",
        "Expert in Environmental Law required.",
    )
    assert result is True
