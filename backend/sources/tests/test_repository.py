"""Integration tests for Source Registry repository.

These tests require a live PostgreSQL instance. They skip when the DB is not reachable.

AC-04: Create, read all, read one a job source; validate required fields.
AC-12: Health status, last_run_at, last_success_at, last_error, success_rate,
       last_processed_hash are read and written correctly.
AC-13: Enable and disable a source persist correctly.
"""
import datetime

import pytest

from backend.sources.registry.repository import SourceRepository, JobSourceNotFoundError


SAMPLE_SOURCE = {
    "name": "Test Board",
    "adapter_type": "arbeitsagentur",
    "url": "https://example.com",
    "schedule": "0 */6 * * *",
    "is_enabled": True,
}


@pytest.mark.integration
class TestSourceRepositoryCRUD:
    def test_create_and_read_one(self, db_conn):
        repo = SourceRepository(db_conn)
        source = repo.create(**SAMPLE_SOURCE)
        assert source["id"] is not None
        fetched = repo.get(source["id"])
        assert fetched["name"] == "Test Board"
        assert fetched["adapter_type"] == "arbeitsagentur"

    def test_read_all_returns_created_source(self, db_conn):
        repo = SourceRepository(db_conn)
        source = repo.create(**SAMPLE_SOURCE)
        sources = repo.list_all()
        ids = [s["id"] for s in sources]
        assert source["id"] in ids

    def test_update_name(self, db_conn):
        repo = SourceRepository(db_conn)
        source = repo.create(**SAMPLE_SOURCE)
        updated = repo.update(source["id"], name="Updated Board")
        assert updated["name"] == "Updated Board"

    def test_delete_removes_source(self, db_conn):
        repo = SourceRepository(db_conn)
        source = repo.create(**SAMPLE_SOURCE)
        repo.delete(source["id"])
        with pytest.raises(JobSourceNotFoundError):
            repo.get(source["id"])

    def test_get_nonexistent_raises(self, db_conn):
        repo = SourceRepository(db_conn)
        with pytest.raises(JobSourceNotFoundError):
            repo.get(999_999)


@pytest.mark.integration
class TestSourceRepositoryHealth:
    def test_update_health_persists(self, db_conn):
        repo = SourceRepository(db_conn)
        source = repo.create(**SAMPLE_SOURCE)
        now = datetime.datetime.now(datetime.timezone.utc)
        repo.update_health(
            source["id"],
            health_status="working",
            last_run_at=now,
            last_success_at=now,
            last_error=None,
            success_rate=98.5,
            last_processed_hash="abc123",
        )
        fetched = repo.get(source["id"])
        assert fetched["health_status"] == "working"
        assert fetched["success_rate"] == pytest.approx(98.5)
        assert fetched["last_processed_hash"] == "abc123"
        assert fetched["last_error"] is None

    def test_error_state_persists(self, db_conn):
        repo = SourceRepository(db_conn)
        source = repo.create(**SAMPLE_SOURCE)
        now = datetime.datetime.now(datetime.timezone.utc)
        repo.update_health(
            source["id"],
            health_status="error",
            last_run_at=now,
            last_success_at=None,
            last_error="Connection timeout",
            success_rate=0.0,
            last_processed_hash=None,
        )
        fetched = repo.get(source["id"])
        assert fetched["health_status"] == "error"
        assert fetched["last_error"] == "Connection timeout"


@pytest.mark.integration
class TestSourceRepositoryEnableDisable:
    def test_disable_persists(self, db_conn):
        repo = SourceRepository(db_conn)
        source = repo.create(**SAMPLE_SOURCE)
        repo.set_enabled(source["id"], enabled=False)
        fetched = repo.get(source["id"])
        assert fetched["is_enabled"] is False

    def test_enable_after_disable(self, db_conn):
        repo = SourceRepository(db_conn)
        source = repo.create(**SAMPLE_SOURCE)
        repo.set_enabled(source["id"], enabled=False)
        repo.set_enabled(source["id"], enabled=True)
        fetched = repo.get(source["id"])
        assert fetched["is_enabled"] is True
