"""Base adapter contract for job board scrapers.

AC-04: Every adapter implements search(), fetch_details(), and health_check()
       using the uniform contract defined here.
AC-12: Adapters report health status (working, error, rate_limited).
AC-13: The registry updates health fields after each adapter run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AdapterHealthStatus(str, Enum):
    """Possible health states reported by health_check()."""

    WORKING = "working"
    ERROR = "error"
    RATE_LIMITED = "rate_limited"


class RateLimitedError(Exception):
    """Raised when the job board responds with a rate-limit signal (HTTP 429, etc.)."""


class AdapterError(Exception):
    """Raised when the adapter encounters a non-retryable error."""


@dataclass
class AdapterJob:
    """A normalized job posting returned by an adapter.

    All fields that the deduplication service needs are required (title,
    company_name, source_id). All other fields are optional because not every
    board exposes them at the search stage.
    """

    # Required.
    title: str
    company_name: str
    source_id: str  # Board-specific identifier for fetch_details().

    # Optional — may be populated by fetch_details().
    location: str | None = None
    description: str | None = None
    url: str | None = None
    language: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    experience_level: str | None = None
    posted_at: str | None = None   # ISO-8601 string; parsed by the service layer.
    extra: dict = field(default_factory=dict)


class JobBoardAdapter:
    """Abstract base class for all job board adapters.

    Subclasses must implement search(), fetch_details(), and health_check().
    """

    adapter_type: str = ""  # e.g. "arbeitsagentur", "stepstone"

    def __init__(self, source: dict) -> None:
        """Accept the full job_sources row so the adapter has URL, schedule, etc."""
        self.source = source

    def search(self, *, query: str, location: str = "") -> list[AdapterJob]:
        """Return a list of normalized jobs matching the query and location.

        Raises AdapterError or RateLimitedError on failure.
        """
        raise NotImplementedError

    def fetch_details(self, source_id: str) -> AdapterJob | None:
        """Return a full job record for the given board-specific ID.

        Returns None when the posting is no longer available.
        Raises AdapterError or RateLimitedError on failure.
        """
        raise NotImplementedError

    def health_check(self) -> AdapterHealthStatus:
        """Test that the board is reachable and return the health status.

        Must never raise — catches all exceptions and maps them to ERROR
        or RATE_LIMITED.
        """
        raise NotImplementedError

    def normalize(self, raw: Any) -> AdapterJob:
        """Convert raw board API data to an AdapterJob.

        Called internally by search() and fetch_details().
        """
        raise NotImplementedError
