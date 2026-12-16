"""Create tailored_cvs table (migration 07).

Revision ID: 20261216_120600
Revises: 20261216_120500
Create Date: 2026-12-16 12:06:00

AC-02: fact_sources JSONB maps every CV fact to its source in Master CV.
AC-06: unverified_facts JSONB lists facts the AI added that are not in Master CV.
"""
from alembic import op

revision = "20261216_120600"
down_revision = "20261216_120500"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS tailored_cvs (
            id               SERIAL      PRIMARY KEY,
            application_id   INTEGER     NOT NULL REFERENCES applications(id),
            master_cv_id     INTEGER     NOT NULL REFERENCES master_cvs(id),
            job_id           INTEGER     NOT NULL REFERENCES jobs(id),
            content          TEXT,
            file_path        TEXT,
            format           TEXT        NOT NULL,
            language         TEXT        NOT NULL,
            fact_sources     JSONB,
            unverified_facts JSONB,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_tailored_cvs_application UNIQUE (application_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_tailored_cvs_master_cv "
        "ON tailored_cvs (master_cv_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_tailored_cvs_job ON tailored_cvs (job_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_tailored_cvs_job")
    op.execute("DROP INDEX IF EXISTS idx_tailored_cvs_master_cv")
    op.execute("DROP TABLE IF EXISTS tailored_cvs")
