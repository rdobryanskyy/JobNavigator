"""Create job_source_jobs join table (migration 03).

Revision ID: 20261216_120200
Revises: 20261216_120100
Create Date: 2026-12-16 12:02:00

Links jobs to their scraped sources. Supports many-to-many (one job can appear
on multiple job boards; one board can list many jobs).
"""
from alembic import op

revision = "20261216_120200"
down_revision = "20261216_120100"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS job_source_jobs (
            job_id        INTEGER     NOT NULL REFERENCES jobs(id),
            job_source_id INTEGER     NOT NULL REFERENCES job_sources(id),
            source_url    TEXT,
            scraped_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (job_id, job_source_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_job_source_jobs_source "
        "ON job_source_jobs (job_source_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_job_source_jobs_source")
    op.execute("DROP TABLE IF EXISTS job_source_jobs")
