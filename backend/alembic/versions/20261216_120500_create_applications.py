"""Create applications table (migration 06).

Revision ID: 20261216_120500
Revises: 20261216_120400
Create Date: 2026-12-16 12:05:00

AC-03: Application lifecycle — draft, documents_ready, approved, applied, withdrawn.
AC-07: Transition guards are enforced in the service layer (ADR-0008).
AC-08: Partial UNIQUE index prevents duplicate Applied applications for one job.
"""
from alembic import op

revision = "20261216_120500"
down_revision = "20261216_120400"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS applications (
            id                     SERIAL      PRIMARY KEY,
            job_id                 INTEGER     NOT NULL REFERENCES jobs(id),
            status                 TEXT        NOT NULL DEFAULT 'draft',
            notes                  TEXT,
            stale_job_acknowledged BOOLEAN     NOT NULL DEFAULT false,
            submitted_at           TIMESTAMPTZ,
            created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_applications_job_id ON applications (job_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_applications_status ON applications (status)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_applications_job_applied "
        "ON applications (job_id) WHERE status = 'applied'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_applications_job_applied")
    op.execute("DROP INDEX IF EXISTS idx_applications_status")
    op.execute("DROP INDEX IF EXISTS idx_applications_job_id")
    op.execute("DROP TABLE IF EXISTS applications")
