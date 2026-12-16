"""Unit tests for Job domain: normalization, content hash, scoring_status.

AC-09: normalize_title and normalize_company_name produce consistent output;
       compute_content_hash returns a stable SHA-256 for the same input.
AC-11: ScoringStatus enum covers pending, scored, and unavailable.
"""
import hashlib

import pytest

from backend.jobs.domain import (
    ScoringStatus,
    compute_content_hash,
    normalize_company_name,
    normalize_title,
)


# --- normalize_title ---

class TestNormalizeTitle:
    def test_lowercases_input(self):
        assert normalize_title("Senior Python Developer") == normalize_title("senior python developer")

    def test_strips_whitespace(self):
        assert normalize_title("  Lead Engineer  ") == normalize_title("Lead Engineer")

    def test_collapses_internal_spaces(self):
        assert normalize_title("Python  Developer") == normalize_title("Python Developer")

    def test_removes_punctuation(self):
        # Parentheses and slashes are stripped so "Python (Backend)" == "Python Backend"
        result = normalize_title("Python (Backend)")
        assert "(" not in result and ")" not in result

    def test_same_input_same_output(self):
        title = "Full Stack Developer"
        assert normalize_title(title) == normalize_title(title)

    def test_empty_string(self):
        assert normalize_title("") == ""

    def test_unicode_normalization(self):
        # German umlaut — must not raise
        result = normalize_title("Softwareentwickler (m/w/d)")
        assert isinstance(result, str)


# --- normalize_company_name ---

class TestNormalizeCompanyName:
    def test_lowercases_input(self):
        assert normalize_company_name("Acme Corp") == normalize_company_name("acme corp")

    def test_strips_legal_suffixes(self):
        # "GmbH", "GmbH & Co. KG", "AG" etc. are stripped for dedup
        raw = normalize_company_name("Mustermann GmbH")
        assert "gmbh" not in raw, "GmbH suffix must be stripped"

    def test_same_input_same_output(self):
        name = "Deutsche Telekom"
        assert normalize_company_name(name) == normalize_company_name(name)

    def test_empty_string(self):
        assert normalize_company_name("") == ""


# --- compute_content_hash ---

class TestComputeContentHash:
    def test_returns_hex_string(self):
        result = compute_content_hash("title", "company", "some description text")
        assert isinstance(result, str)
        assert len(result) == 64  # SHA-256 hex digest

    def test_same_inputs_same_hash(self):
        h1 = compute_content_hash("Python Dev", "Acme", "Build APIs")
        h2 = compute_content_hash("Python Dev", "Acme", "Build APIs")
        assert h1 == h2

    def test_different_inputs_different_hash(self):
        h1 = compute_content_hash("Python Dev", "Acme", "Build APIs")
        h2 = compute_content_hash("Java Dev", "Acme", "Build APIs")
        assert h1 != h2

    def test_uses_normalized_inputs(self):
        # Hash must be the same regardless of casing/whitespace.
        h1 = compute_content_hash("Python Developer", "Acme Corp", "desc")
        h2 = compute_content_hash("PYTHON DEVELOPER", "ACME CORP", "desc")
        assert h1 == h2

    def test_empty_description_is_handled(self):
        # Must not raise when description is empty.
        result = compute_content_hash("title", "company", "")
        assert len(result) == 64


# --- ScoringStatus ---

class TestScoringStatus:
    def test_pending_member_exists(self):
        assert ScoringStatus.PENDING.value == "pending"

    def test_scored_member_exists(self):
        assert ScoringStatus.SCORED.value == "scored"

    def test_unavailable_member_exists(self):
        assert ScoringStatus.UNAVAILABLE.value == "unavailable"

    def test_exactly_three_members(self):
        assert len(ScoringStatus) == 3
