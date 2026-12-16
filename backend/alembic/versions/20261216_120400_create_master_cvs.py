"""Create master_cvs table (migration 05).

Revision ID: 20261216_120400
Revises: 20261216_120300
Create Date: 2026-12-16 12:04:00

AC-05: Master CV must exist before document generation is allowed.
AC-14: Each upload creates a new version row; the service reads the latest by id DESC.
ADR-0010: Master CV is read-only for automated processes — enforced in the service layer.
"""
from alembic import op

revision = "20261216_120400"
down_revision = "20261216_120300"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS master_cvs (
            id         SERIAL      PRIMARY KEY,
            content    TEXT,
            file_path  TEXT,
            format     TEXT        NOT NULL,
            file_name  TEXT,
            version    INTEGER     NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS master_cvs")
