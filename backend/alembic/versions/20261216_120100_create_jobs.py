"""Create jobs table (migration 02).

Revision ID: 20261216_120100
Revises: 20261216_120000
Create Date: 2026-12-16 12:01:00

AC-09: Store normalized_title, normalized_company_name, and content_hash for deduplication.
AC-11: Store ai_score, ai_score_explanation, and scoring_status.
AC-01: Index ai_score DESC for sorted job search results.
AC-10: Index last_updated_from_source for staleness checks.
"""
from alembic import op

revision = "20261216_120100"
down_revision = "20261216_120000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            id                       SERIAL        PRIMARY KEY,
            title                    TEXT          NOT NULL,
            normalized_title         TEXT          NOT NULL,
            company_name             TEXT          NOT NULL,
            normalized_company_name  TEXT          NOT NULL,
            location                 TEXT,
            description              TEXT,
            url                      TEXT,
            language                 TEXT,
            salary_min               NUMERIC,
            salary_max               NUMERIC,
            salary_currency          TEXT,
            experience_level         TEXT,
            content_hash             TEXT          NOT NULL,
            ai_score                 NUMERIC(5, 2),
            ai_score_explanation     TEXT,
            scoring_status           TEXT          NOT NULL DEFAULT 'pending',
            last_updated_from_source TIMESTAMPTZ   NOT NULL DEFAULT now(),
            posted_at                TIMESTAMPTZ,
            created_at               TIMESTAMPTZ   NOT NULL DEFAULT now(),
            updated_at               TIMESTAMPTZ   NOT NULL DEFAULT now(),
            CONSTRAINT uq_jobs_content_hash UNIQUE (content_hash)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_jobs_dedup "
        "ON jobs (normalized_company_name, normalized_title)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_jobs_scoring_status ON jobs (scoring_status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_jobs_last_updated ON jobs (last_updated_from_source)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_jobs_ai_score ON jobs (ai_score DESC NULLS LAST)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_jobs_ai_score")
    op.execute("DROP INDEX IF EXISTS idx_jobs_last_updated")
    op.execute("DROP INDEX IF EXISTS idx_jobs_scoring_status")
    op.execute("DROP INDEX IF EXISTS idx_jobs_dedup")
    op.execute("DROP TABLE IF EXISTS jobs")
