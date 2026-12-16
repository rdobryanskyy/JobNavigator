"""Create cover_letters table (migration 08).

Revision ID: 20261216_120700
Revises: 20261216_120600
Create Date: 2026-12-16 12:07:00

AC-02: One cover letter per application; linked to a job for context.
AC-05: Cover letter generation requires a Master CV (enforced in the service layer).
"""
from alembic import op

revision = "20261216_120700"
down_revision = "20261216_120600"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS cover_letters (
            id             SERIAL      PRIMARY KEY,
            application_id INTEGER     NOT NULL REFERENCES applications(id),
            job_id         INTEGER     NOT NULL REFERENCES jobs(id),
            content        TEXT,
            file_path      TEXT,
            format         TEXT        NOT NULL,
            language       TEXT        NOT NULL,
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_cover_letters_application UNIQUE (application_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_cover_letters_job ON cover_letters (job_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_cover_letters_job")
    op.execute("DROP TABLE IF EXISTS cover_letters")
