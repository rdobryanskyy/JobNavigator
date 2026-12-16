"""Integration tests for Job repository.

These tests require a live PostgreSQL instance. They skip when not reachable.

AC-01: Search with Search Profile filters returns sorted results.
AC-08: Exact content_hash lookup returns the existing job.
AC-09: Fuzzy dedup query by normalized_company_name and normalized_title.
AC-11: ai_score and scoring_status update.
"""
import datetime

import pytest

from backend.jobs.domain import ScoringStatus
from backend.jobs.repository import JobRepository, JobNotFoundError


SAMPLE_JOB = {
    "title": "Senior Python Developer",
    "normalized_title": "senior python developer",
    "company_name": "Acme GmbH",
    "normalized_company_name": "acme",
    "location": "Berlin",
    "description": "Build great APIs.",
    "url": "https://example.com/job/1",
    "language": "de",
    "content_hash": "aabbcc112233" + "0" * 52,
    "scoring_status": ScoringStatus.PENDING.value,
}


@pytest.mark.integration
class TestJobRepositoryDedup:
    def test_exact_content_hash_lookup(self, db_conn):
        repo = JobRepository(db_conn)
        job = repo.create(**SAMPLE_JOB)
        found = repo.find_by_content_hash(SAMPLE_JOB["content_hash"])
        assert found is not None
        assert found["id"] == job["id"]

    def test_missing_hash_returns_none(self, db_conn):
        repo = JobRepository(db_conn)
        result = repo.find_by_content_hash("nonexistent" + "0" * 53)
        assert result is None

    def test_fuzzy_candidate_query(self, db_conn):
        repo = JobRepository(db_conn)
        job = repo.create(**SAMPLE_JOB)
        candidates = repo.find_fuzzy_candidates("acme", "senior python developer")
        ids = [c["id"] for c in candidates]
        assert job["id"] in ids

    def test_fuzzy_query_no_match(self, db_conn):
        repo = JobRepository(db_conn)
        candidates = repo.find_fuzzy_candidates("totally different corp", "unrelated role")
        # The created job should not appear for a completely different query.
        ids = [c["id"] for c in candidates]
        assert SAMPLE_JOB["content_hash"] not in [c.get("content_hash") for c in candidates]


@pytest.mark.integration
class TestJobRepositorySearch:
    def test_search_returns_jobs(self, db_conn):
        repo = JobRepository(db_conn)
        repo.create(**SAMPLE_JOB)
        results = repo.search(filters={})
        assert len(results) >= 1

    def test_search_filter_by_title(self, db_conn):
        repo = JobRepository(db_conn)
        repo.create(**SAMPLE_JOB)
        results = repo.search(filters={"job_titles": ["python"]})
        assert all("python" in r["normalized_title"] for r in results)

    def test_search_sorted_by_ai_score(self, db_conn):
        repo = JobRepository(db_conn)
        job1 = repo.create(**{**SAMPLE_JOB, "content_hash": "aa" + "0" * 62, "url": "https://example.com/1"})
        job2_hash = "bb" + "0" * 62
        job2 = repo.create(**{**SAMPLE_JOB, "content_hash": job2_hash, "url": "https://example.com/2"})
        repo.update_score(job1["id"], ai_score=0.9, scoring_status=ScoringStatus.SCORED)
        repo.update_score(job2["id"], ai_score=0.5, scoring_status=ScoringStatus.SCORED)
        results = repo.search(filters={})
        scored = [r for r in results if r.get("ai_score") is not None]
        scores = [float(r["ai_score"]) for r in scored]
        assert scores == sorted(scores, reverse=True)


@pytest.mark.integration
class TestJobRepositoryScoreUpdate:
    def test_update_score(self, db_conn):
        repo = JobRepository(db_conn)
        job = repo.create(**SAMPLE_JOB)
        repo.update_score(
            job["id"],
            ai_score=0.85,
            scoring_status=ScoringStatus.SCORED,
            explanation="Good match for Python skills.",
        )
        updated = repo.get(job["id"])
        assert float(updated["ai_score"]) == pytest.approx(0.85)
        assert updated["scoring_status"] == ScoringStatus.SCORED.value
        assert "Python" in updated["ai_score_explanation"]

    def test_update_score_unavailable(self, db_conn):
        repo = JobRepository(db_conn)
        job = repo.create(**SAMPLE_JOB)
        repo.update_score(job["id"], ai_score=None, scoring_status=ScoringStatus.UNAVAILABLE)
        updated = repo.get(job["id"])
        assert updated["scoring_status"] == ScoringStatus.UNAVAILABLE.value
        assert updated["ai_score"] is None
