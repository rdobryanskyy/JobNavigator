"""Create job_sources table (migration 01).

Revision ID: 20261216_120000
Revises:
Create Date: 2026-12-16 12:00:00

AC-04: Store job source configuration.
AC-12: Persist health_status, last_success_at, last_error per source.
AC-13: Enable or disable a source via is_enabled.
"""
from alembic import op

revision = "20261216_120000"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS job_sources (
            id                  SERIAL PRIMARY KEY,
            name                TEXT          NOT NULL,
            adapter_type        TEXT          NOT NULL,
            url                 TEXT          NOT NULL,
            schedule            TEXT,
            is_enabled          BOOLEAN       NOT NULL DEFAULT true,
            health_status       TEXT,
            last_run_at         TIMESTAMPTZ,
            last_success_at     TIMESTAMPTZ,
            last_error          TEXT,
            last_processed_hash TEXT,
            success_rate        NUMERIC(5, 2),
            created_at          TIMESTAMPTZ   NOT NULL DEFAULT now(),
            updated_at          TIMESTAMPTZ   NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS job_sources")
