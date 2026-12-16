"""Integration tests for Alembic migrations 01-03.

Verifies that upgrade and downgrade for migrations 01-03 work correctly.
Tests run against a live PostgreSQL instance and skip when it is not reachable.

AC-04: job_sources table supports CRUD.
AC-09: jobs table has content_hash and normalized columns.
AC-12: job_sources has health columns.
AC-13: job_sources supports enable/disable via is_enabled.
"""
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text


ALEMBIC_CFG_PATH = "backend/alembic.ini"


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(ALEMBIC_CFG_PATH)
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


@pytest.mark.integration
def test_upgrade_creates_job_sources(db_engine):
    """After upgrade head, job_sources exists with all required columns."""
    cfg = _alembic_cfg(str(db_engine.url))
    command.upgrade(cfg, "head")

    inspector = inspect(db_engine)
    assert "job_sources" in inspector.get_table_names(), "job_sources table must exist"

    cols = {c["name"] for c in inspector.get_columns("job_sources")}
    required = {
        "id", "name", "adapter_type", "url", "schedule", "is_enabled",
        "health_status", "last_run_at", "last_success_at", "last_error",
        "last_processed_hash", "success_rate", "created_at", "updated_at",
    }
    assert required <= cols, f"Missing columns: {required - cols}"


@pytest.mark.integration
def test_upgrade_creates_jobs(db_engine):
    """After upgrade head, jobs exists with content_hash, normalized columns, and indexes."""
    cfg = _alembic_cfg(str(db_engine.url))
    command.upgrade(cfg, "head")

    inspector = inspect(db_engine)
    assert "jobs" in inspector.get_table_names(), "jobs table must exist"

    cols = {c["name"] for c in inspector.get_columns("jobs")}
    required = {
        "id", "title", "normalized_title", "company_name", "normalized_company_name",
        "location", "description", "url", "language", "salary_min", "salary_max",
        "salary_currency", "experience_level", "content_hash", "ai_score",
        "ai_score_explanation", "scoring_status", "last_updated_from_source",
        "posted_at", "created_at", "updated_at",
    }
    assert required <= cols, f"Missing columns: {required - cols}"

    index_names = {idx["name"] for idx in inspector.get_indexes("jobs")}
    assert "idx_jobs_dedup" in index_names, "Dedup composite index must exist"
    assert "idx_jobs_scoring_status" in index_names, "Scoring status index must exist"
    assert "idx_jobs_last_updated" in index_names, "Last updated index must exist"
    assert "idx_jobs_ai_score" in index_names, "AI score index must exist"


@pytest.mark.integration
def test_upgrade_creates_job_source_jobs(db_engine):
    """After upgrade head, job_source_jobs exists with PK and FK index."""
    cfg = _alembic_cfg(str(db_engine.url))
    command.upgrade(cfg, "head")

    inspector = inspect(db_engine)
    assert "job_source_jobs" in inspector.get_table_names(), "job_source_jobs table must exist"

    cols = {c["name"] for c in inspector.get_columns("job_source_jobs")}
    assert {"job_id", "job_source_id", "source_url", "scraped_at"} <= cols

    index_names = {idx["name"] for idx in inspector.get_indexes("job_source_jobs")}
    assert "idx_job_source_jobs_source" in index_names, "FK index on job_source_id must exist"


@pytest.mark.integration
def test_downgrade_base_drops_all(db_engine):
    """After downgrade base, all three tables are removed."""
    cfg = _alembic_cfg(str(db_engine.url))
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")

    inspector = inspect(db_engine)
    table_names = inspector.get_table_names()
    assert "job_source_jobs" not in table_names, "job_source_jobs must be dropped"
    assert "jobs" not in table_names, "jobs must be dropped"
    assert "job_sources" not in table_names, "job_sources must be dropped"
