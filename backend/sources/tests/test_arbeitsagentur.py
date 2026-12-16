"""Unit tests for the Arbeitsagentur adapter.

Uses HTML fixtures to avoid live HTTP calls.

AC-04: search() returns a list of normalized jobs with required fields.
AC-12: health_check() returns working, error, or rate_limited.
AC-13: Adapter errors are written to job_sources via update_health after each run.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from backend.sources.adapters.base import AdapterJob, AdapterHealthStatus
from backend.sources.adapters.arbeitsagentur.adapter import ArbeitsagenturAdapter


SAMPLE_SEARCH_RESPONSE = {
    "maxErgebnisse": 2,
    "stellenangebote": [
        {
            "hashId": "abc123",
            "titel": "Python Entwickler",
            "arbeitgeber": "Acme GmbH",
            "arbeitsort": {"ort": "Berlin", "plz": "10115"},
            "refnr": "12345-2026-DE",
            "aktuelleVeroeffentlichungsdatum": "2026-12-15T12:00:00",
        },
        {
            "hashId": "def456",
            "titel": "Senior DevOps Engineer",
            "arbeitgeber": "Tech AG",
            "arbeitsort": {"ort": "München", "plz": "80331"},
            "refnr": "67890-2026-DE",
            "aktuelleVeroeffentlichungsdatum": "2026-12-14T10:00:00",
        },
    ],
}

SAMPLE_DETAIL_RESPONSE = {
    "hashId": "abc123",
    "titel": "Python Entwickler",
    "arbeitgeber": "Acme GmbH",
    "stellenbeschreibung": "Wir suchen einen erfahrenen Python-Entwickler.",
    "arbeitsort": {"ort": "Berlin", "plz": "10115"},
    "refnr": "12345-2026-DE",
    "aktuelleVeroeffentlichungsdatum": "2026-12-15T12:00:00",
    "eintrittsdatum": "2027-01-01",
    "arbeitszeitModelle": ["Vollzeit"],
}


class TestArbeitsagenturSearch:
    def _make_adapter(self, source: dict | None = None) -> ArbeitsagenturAdapter:
        return ArbeitsagenturAdapter(
            source=source or {
                "id": 1,
                "url": "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs",
                "schedule": "0 */6 * * *",
            }
        )

    def test_search_returns_adapter_jobs(self):
        adapter = self._make_adapter()
        with patch.object(adapter, "_get_json", return_value=SAMPLE_SEARCH_RESPONSE):
            jobs = adapter.search(query="Python", location="Berlin")
        assert len(jobs) == 2
        assert all(isinstance(j, AdapterJob) for j in jobs)

    def test_search_job_has_required_fields(self):
        adapter = self._make_adapter()
        with patch.object(adapter, "_get_json", return_value=SAMPLE_SEARCH_RESPONSE):
            jobs = adapter.search(query="Python", location="Berlin")
        job = jobs[0]
        assert job.title == "Python Entwickler"
        assert job.company_name == "Acme GmbH"
        assert "Berlin" in job.location
        assert job.source_id is not None

    def test_search_handles_empty_results(self):
        adapter = self._make_adapter()
        with patch.object(adapter, "_get_json", return_value={"maxErgebnisse": 0, "stellenangebote": []}):
            jobs = adapter.search(query="Nonexistent", location="Mars")
        assert jobs == []


class TestArbeitsagenturFetchDetails:
    def _make_adapter(self) -> ArbeitsagenturAdapter:
        return ArbeitsagenturAdapter(
            source={"id": 1, "url": "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs"}
        )

    def test_fetch_details_returns_full_job(self):
        adapter = self._make_adapter()
        with patch.object(adapter, "_get_json", return_value=SAMPLE_DETAIL_RESPONSE):
            job = adapter.fetch_details("abc123")
        assert job is not None
        assert job.description is not None
        assert "Python" in job.description
        assert job.source_id == "abc123"

    def test_fetch_details_missing_job_returns_none(self):
        adapter = self._make_adapter()
        with patch.object(adapter, "_get_json", return_value=None):
            job = adapter.fetch_details("not_found")
        assert job is None


class TestArbeitsagenturHealthCheck:
    def _make_adapter(self) -> ArbeitsagenturAdapter:
        return ArbeitsagenturAdapter(
            source={"id": 1, "url": "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs"}
        )

    def test_working_health(self):
        adapter = self._make_adapter()
        with patch.object(adapter, "_get_json", return_value={"maxErgebnisse": 1, "stellenangebote": [{}]}):
            status = adapter.health_check()
        assert status == AdapterHealthStatus.WORKING

    def test_error_health_on_exception(self):
        adapter = self._make_adapter()
        with patch.object(adapter, "_get_json", side_effect=Exception("Connection refused")):
            status = adapter.health_check()
        assert status == AdapterHealthStatus.ERROR

    def test_rate_limited_health(self):
        adapter = self._make_adapter()
        with patch.object(adapter, "_get_json", side_effect=RateLimitedError("429")):
            status = adapter.health_check()
        assert status == AdapterHealthStatus.RATE_LIMITED


from backend.sources.adapters.base import RateLimitedError
