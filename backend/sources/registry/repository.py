"""Source Registry repository: CRUD and health persistence for job sources.

AC-04: Create, read, update, delete job sources; validate required fields.
AC-12: Persist health_status, last_run_at, last_success_at, last_error,
       success_rate, and last_processed_hash after each adapter run.
AC-13: Enable or disable a source via set_enabled().
"""
from __future__ import annotations

import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection


class JobSourceNotFoundError(Exception):
    """Raised when a job source with the given ID does not exist."""

    def __init__(self, source_id: int) -> None:
        super().__init__(f"Job source {source_id} not found.")
        self.source_id = source_id


def _row_to_dict(row: Any) -> dict:
    """Convert a SQLAlchemy Row to a plain dict."""
    return dict(row._mapping)


class SourceRepository:
    """Data-access layer for the job_sources table.

    Accepts a SQLAlchemy Connection (or Session) so the caller controls
    the transaction boundary.
    """

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get(self, source_id: int) -> dict:
        """Return the job source with the given ID.

        Raises JobSourceNotFoundError when the row does not exist.
        """
        row = self._conn.execute(
            text("SELECT * FROM job_sources WHERE id = :id"),
            {"id": source_id},
        ).fetchone()
        if row is None:
            raise JobSourceNotFoundError(source_id)
        return _row_to_dict(row)

    def list_all(self) -> list[dict]:
        """Return all job sources ordered by id."""
        rows = self._conn.execute(
            text("SELECT * FROM job_sources ORDER BY id")
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def list_enabled(self) -> list[dict]:
        """Return all enabled job sources ordered by id."""
        rows = self._conn.execute(
            text("SELECT * FROM job_sources WHERE is_enabled = true ORDER BY id")
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def create(
        self,
        *,
        name: str,
        adapter_type: str,
        url: str,
        schedule: str | None = None,
        is_enabled: bool = True,
    ) -> dict:
        """Insert a new job source and return the full row."""
        if not url:
            raise ValueError("url must not be empty (AC-04)")
        if not adapter_type:
            raise ValueError("adapter_type must not be empty (AC-04)")

        row = self._conn.execute(
            text(
                """
                INSERT INTO job_sources (name, adapter_type, url, schedule, is_enabled)
                VALUES (:name, :adapter_type, :url, :schedule, :is_enabled)
                RETURNING *
                """
            ),
            {
                "name": name,
                "adapter_type": adapter_type,
                "url": url,
                "schedule": schedule,
                "is_enabled": is_enabled,
            },
        ).fetchone()
        return _row_to_dict(row)

    def update(self, source_id: int, **fields: Any) -> dict:
        """Update one or more fields of an existing job source.

        Raises JobSourceNotFoundError when the row does not exist.
        Only the keys provided in *fields* are changed.
        """
        self.get(source_id)  # raises if missing

        allowed = {
            "name", "adapter_type", "url", "schedule", "is_enabled",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get(source_id)

        set_clause = ", ".join(f"{k} = :{k}" for k in updates)
        updates["id"] = source_id
        updates["updated_at"] = datetime.datetime.now(datetime.timezone.utc)
        row = self._conn.execute(
            text(
                f"UPDATE job_sources SET {set_clause}, updated_at = :updated_at "
                f"WHERE id = :id RETURNING *"
            ),
            updates,
        ).fetchone()
        return _row_to_dict(row)

    def delete(self, source_id: int) -> None:
        """Delete a job source.

        Raises JobSourceNotFoundError when the row does not exist.
        """
        self.get(source_id)  # raises if missing
        self._conn.execute(
            text("DELETE FROM job_sources WHERE id = :id"),
            {"id": source_id},
        )

    def set_enabled(self, source_id: int, *, enabled: bool) -> dict:
        """Enable or disable a job source (AC-13)."""
        self.get(source_id)  # raises if missing
        row = self._conn.execute(
            text(
                "UPDATE job_sources SET is_enabled = :enabled, updated_at = :updated_at "
                "WHERE id = :id RETURNING *"
            ),
            {
                "id": source_id,
                "enabled": enabled,
                "updated_at": datetime.datetime.now(datetime.timezone.utc),
            },
        ).fetchone()
        return _row_to_dict(row)

    def update_health(
        self,
        source_id: int,
        *,
        health_status: str,
        last_run_at: datetime.datetime,
        last_success_at: datetime.datetime | None,
        last_error: str | None,
        success_rate: float | None,
        last_processed_hash: str | None,
    ) -> dict:
        """Write health metrics after an adapter run (AC-12)."""
        row = self._conn.execute(
            text(
                """
                UPDATE job_sources SET
                    health_status       = :health_status,
                    last_run_at         = :last_run_at,
                    last_success_at     = :last_success_at,
                    last_error          = :last_error,
                    success_rate        = :success_rate,
                    last_processed_hash = :last_processed_hash,
                    updated_at          = :updated_at
                WHERE id = :id
                RETURNING *
                """
            ),
            {
                "id": source_id,
                "health_status": health_status,
                "last_run_at": last_run_at,
                "last_success_at": last_success_at,
                "last_error": last_error,
                "success_rate": success_rate,
                "last_processed_hash": last_processed_hash,
                "updated_at": datetime.datetime.now(datetime.timezone.utc),
            },
        ).fetchone()
        if row is None:
            raise JobSourceNotFoundError(source_id)
        return _row_to_dict(row)

    def update_health_error(
        self,
        source_id: int,
        *,
        last_run_at: datetime.datetime,
        last_error: str,
    ) -> dict:
        """Write error health metrics; keep last_success_at unchanged (AC-12, finding #17)."""
        row = self._conn.execute(
            text(
                """
                UPDATE job_sources SET
                    health_status = 'error',
                    last_run_at   = :last_run_at,
                    last_error    = :last_error,
                    updated_at    = :updated_at
                WHERE id = :id
                RETURNING *
                """
            ),
            {
                "id": source_id,
                "last_run_at": last_run_at,
                "last_error": last_error,
                "updated_at": datetime.datetime.now(datetime.timezone.utc),
            },
        ).fetchone()
        if row is None:
            raise JobSourceNotFoundError(source_id)
        return _row_to_dict(row)
