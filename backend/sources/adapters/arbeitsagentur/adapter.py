"""Arbeitsagentur (German Federal Employment Agency) job board adapter.

API: https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs
No API key required for public search. Rate limit: ~1 request/second.

AC-04: search() returns a list of normalized AdapterJob records.
AC-12: health_check() returns WORKING, ERROR, or RATE_LIMITED.
AC-13: The caller writes health results back via SourceRepository.update_health().
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.sources.adapters.base import (
    AdapterHealthStatus,
    AdapterJob,
    JobBoardAdapter,
    RateLimitedError,
)

logger = logging.getLogger(__name__)

_BASE_URL = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs"
_HEADERS = {
    "X-API-Key": "jobboerse-jobsuche",  # Public key documented in the BA developer portal.
    "Accept": "application/json",
}
_TIMEOUT = 10.0


class ArbeitsagenturAdapter(JobBoardAdapter):
    """Adapter for the Bundesagentur für Arbeit job board API."""

    adapter_type = "arbeitsagentur"

    def _get_json(self, url: str, params: dict | None = None) -> Any:
        """Make a GET request and return parsed JSON.

        Raises RateLimitedError on HTTP 429. Raises on other HTTP errors.
        """
        response = httpx.get(url, headers=_HEADERS, params=params, timeout=_TIMEOUT)
        if response.status_code == 429:
            raise RateLimitedError("Arbeitsagentur rate limit reached (HTTP 429).")
        response.raise_for_status()
        return response.json()

    def search(self, *, query: str, location: str = "") -> list[AdapterJob]:
        """Return normalized jobs matching the query and location (AC-04)."""
        base_url = self.source.get("url", _BASE_URL)
        params: dict[str, Any] = {
            "was": query,
            "wo": location,
            "angebotsart": 1,  # 1 = Arbeit (jobs), not training or apprenticeships
            "size": 50,
        }
        data = self._get_json(base_url, params=params)
        postings = (data or {}).get("stellenangebote") or []
        return [self.normalize(p) for p in postings]

    def fetch_details(self, source_id: str) -> AdapterJob | None:
        """Return the full job record for the given hashId (AC-04).

        Returns None when the posting no longer exists.
        """
        base_url = self.source.get("url", _BASE_URL)
        try:
            data = self._get_json(f"{base_url}/{source_id}")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            raise
        if data is None:
            return None
        return self.normalize(data, full=True)

    def health_check(self) -> AdapterHealthStatus:
        """Test reachability; return WORKING, RATE_LIMITED, or ERROR (AC-12)."""
        try:
            data = self._get_json(
                self.source.get("url", _BASE_URL),
                params={"was": "test", "wo": "", "size": 1},
            )
            if data is not None:
                return AdapterHealthStatus.WORKING
            return AdapterHealthStatus.ERROR
        except RateLimitedError:
            return AdapterHealthStatus.RATE_LIMITED
        except Exception as exc:
            logger.warning("Arbeitsagentur health check failed: %s", exc)
            return AdapterHealthStatus.ERROR

    def normalize(self, raw: dict, *, full: bool = False) -> AdapterJob:
        """Convert a raw Arbeitsagentur API record to an AdapterJob."""
        arbeitsort = raw.get("arbeitsort") or {}
        location = arbeitsort.get("ort") or ""
        plz = arbeitsort.get("plz") or ""
        if plz:
            location = f"{location} {plz}".strip()

        return AdapterJob(
            title=raw.get("titel") or "",
            company_name=raw.get("arbeitgeber") or "",
            source_id=raw.get("hashId") or raw.get("refnr") or "",
            location=location or None,
            description=raw.get("stellenbeschreibung") if full else None,
            url=(
                f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{raw.get('hashId')}"
                if raw.get("hashId")
                else None
            ),
            language="de",
            posted_at=raw.get("aktuelleVeroeffentlichungsdatum"),
        )
