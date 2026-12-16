"""Create search_profiles table (migration 04).

Revision ID: 20261216_120300
Revises: 20261216_120200
Create Date: 2026-12-16 12:03:00

AC-01: Search profiles hold the filter values used in job search queries.
"""
from alembic import op

revision = "20261216_120300"
down_revision = "20261216_120200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS search_profiles (
            id                SERIAL      PRIMARY KEY,
            name              TEXT        NOT NULL,
            job_titles        TEXT[]      NOT NULL DEFAULT '{}',
            skills            TEXT[]      NOT NULL DEFAULT '{}',
            locations         TEXT[]      NOT NULL DEFAULT '{}',
            salary_min        NUMERIC,
            salary_max        NUMERIC,
            languages         TEXT[]      NOT NULL DEFAULT '{}',
            experience_levels TEXT[]      NOT NULL DEFAULT '{}',
            is_active         BOOLEAN     NOT NULL DEFAULT true,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS search_profiles")
