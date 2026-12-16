"""Factory-boy factories for all seven domain entities (AC-01 through AC-14).

These factories use no real PII. All names and content are synthetic.
"""
from __future__ import annotations

import datetime

EPOCH = datetime.datetime(2026, 12, 16, 12, 0, 0, tzinfo=datetime.timezone.utc)


class JobSourceFactory:
    """Build a job_sources row dict."""

    _counter = 0

    @classmethod
    def build(cls, **overrides) -> dict:
        cls._counter += 1
        return {
            "id": cls._counter,
            "name": f"Source {cls._counter}",
            "adapter_type": "arbeitsagentur",
            "url": f"https://example.com/api/{cls._counter}",
            "schedule": "0 */6 * * *",
            "is_enabled": True,
            "health_status": "working",
            "last_run_at": None,
            "last_success_at": None,
            "last_error": None,
            "last_processed_hash": None,
            "success_rate": None,
            "created_at": EPOCH,
            "updated_at": EPOCH,
            **overrides,
        }


class JobFactory:
    """Build a jobs row dict."""

    _counter = 0

    @classmethod
    def build(cls, **overrides) -> dict:
        cls._counter += 1
        return {
            "id": cls._counter,
            "title": f"Senior Developer {cls._counter}",
            "normalized_title": f"senior developer {cls._counter}",
            "company_name": f"Company {cls._counter} GmbH",
            "normalized_company_name": f"company {cls._counter}",
            "location": "Berlin",
            "description": "Build scalable services.",
            "url": f"https://example.com/job/{cls._counter}",
            "language": "de",
            "salary_min": 80000.0,
            "salary_max": 120000.0,
            "salary_currency": "EUR",
            "experience_level": "senior",
            "content_hash": f"hash{cls._counter}",
            "ai_score": None,
            "ai_score_explanation": None,
            "scoring_status": "pending",
            "last_updated_from_source": EPOCH,
            "created_at": EPOCH,
            "updated_at": EPOCH,
            **overrides,
        }


class SearchProfileFactory:
    """Build a search_profiles row dict."""

    _counter = 0

    @classmethod
    def build(cls, **overrides) -> dict:
        cls._counter += 1
        return {
            "id": cls._counter,
            "name": f"Profile {cls._counter}",
            "job_titles": ["Senior Developer"],
            "skills": ["Python"],
            "locations": ["Berlin"],
            "salary_min": 80000.0,
            "salary_max": 120000.0,
            "languages": ["de"],
            "experience_levels": ["senior"],
            "is_active": True,
            "created_at": EPOCH,
            "updated_at": EPOCH,
            **overrides,
        }


class MasterCVFactory:
    """Build a master_cvs row dict."""

    _counter = 0

    @classmethod
    def build(cls, **overrides) -> dict:
        cls._counter += 1
        return {
            "id": cls._counter,
            "content": "Ten years of Python experience. No PII here.",
            "file_path": None,
            "format": "text",
            "file_name": f"cv_v{cls._counter}.txt",
            "version": cls._counter,
            "created_at": EPOCH,
            "updated_at": EPOCH,
            **overrides,
        }


class ApplicationFactory:
    """Build an applications row dict."""

    _counter = 0

    @classmethod
    def build(cls, **overrides) -> dict:
        cls._counter += 1
        return {
            "id": cls._counter,
            "job_id": cls._counter,
            "status": "draft",
            "notes": None,
            "stale_job_acknowledged": False,
            "submitted_at": None,
            "created_at": EPOCH,
            "updated_at": EPOCH,
            **overrides,
        }


class TailoredCVFactory:
    """Build a tailored_cvs row dict."""

    _counter = 0

    @classmethod
    def build(cls, **overrides) -> dict:
        cls._counter += 1
        return {
            "id": cls._counter,
            "application_id": cls._counter,
            "master_cv_id": 1,
            "job_id": cls._counter,
            "content": "Tailored CV content. No PII.",
            "file_path": None,
            "format": "text",
            "language": "de",
            "fact_sources": {"Python experience": "Master CV line 1"},
            "unverified_facts": [],
            "created_at": EPOCH,
            "updated_at": EPOCH,
            **overrides,
        }


class CoverLetterFactory:
    """Build a cover_letters row dict."""

    _counter = 0

    @classmethod
    def build(cls, **overrides) -> dict:
        cls._counter += 1
        return {
            "id": cls._counter,
            "application_id": cls._counter,
            "job_id": cls._counter,
            "content": "Cover letter content. No PII.",
            "file_path": None,
            "format": "text",
            "language": "de",
            "created_at": EPOCH,
            "updated_at": EPOCH,
            **overrides,
        }
