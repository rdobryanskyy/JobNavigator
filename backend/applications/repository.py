"""Application repository.

AC-03: Create Application in draft status; update status.
AC-08: find_applied_for_job checks for a duplicate Applied application.
"""
from __future__ import annotations

import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection


def _row_to_dict(row: Any) -> dict:
    return dict(row._mapping)


class ApplicationRepository:
    """Data-access layer for the applications table."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, application_id: int) -> dict:
        row = self._conn.execute(
            text("SELECT * FROM applications WHERE id = :id"),
            {"id": application_id},
        ).fetchone()
        if row is None:
            raise ValueError(f"Application {application_id} not found.")
        return _row_to_dict(row)

    def list_all(self) -> list[dict]:
        rows = self._conn.execute(
            text("SELECT * FROM applications ORDER BY status, created_at DESC")
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def create(self, *, job_id: int, notes: str | None = None) -> dict:
        """Insert a new Application in draft status (AC-03)."""
        row = self._conn.execute(
            text(
                """
                INSERT INTO applications (job_id, status, notes)
                VALUES (:job_id, 'draft', :notes)
                RETURNING *
                """
            ),
            {"job_id": job_id, "notes": notes},
        ).fetchone()
        return _row_to_dict(row)

    def update_status(
        self,
        application_id: int,
        *,
        status: str,
        submitted_at: datetime.datetime | None = None,
    ) -> dict:
        """Update the application status (AC-03)."""
        row = self._conn.execute(
            text(
                """
                UPDATE applications SET
                    status       = :status,
                    submitted_at = :submitted_at,
                    updated_at   = :updated_at
                WHERE id = :id
                RETURNING *
                """
            ),
            {
                "id": application_id,
                "status": status,
                "submitted_at": submitted_at,
                "updated_at": datetime.datetime.now(datetime.timezone.utc),
            },
        ).fetchone()
        if row is None:
            raise ValueError(f"Application {application_id} not found.")
        return _row_to_dict(row)

    def find_applied_for_job(self, job_id: int) -> dict | None:
        """Return the Applied application for a job, or None (AC-08)."""
        row = self._conn.execute(
            text(
                "SELECT * FROM applications WHERE job_id = :job_id AND status = 'applied'"
            ),
            {"job_id": job_id},
        ).fetchone()
        return _row_to_dict(row) if row else None
