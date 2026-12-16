"""Document repositories: MasterCV, TailoredCV, and CoverLetter.

AC-02: Store fact_sources and unverified_facts JSONB in tailored_cvs.
AC-05: get_current_master_cv raises when no Master CV exists.
AC-06: unverified_facts populated by the generation service.
AC-14: Each upload creates a new version row; get_current returns the latest by id.
"""
from __future__ import annotations

import datetime
import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection


class MasterCVNotFoundError(Exception):
    """Raised when no Master CV has been uploaded yet (AC-05)."""


def _row_to_dict(row: Any) -> dict:
    return dict(row._mapping)


class DocumentRepository:
    """Data-access layer for master_cvs, tailored_cvs, and cover_letters."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    # ------------------------------------------------------------------
    # Master CV (AC-05, AC-14)
    # ------------------------------------------------------------------

    def create_master_cv(
        self,
        *,
        content: str | None = None,
        file_path: str | None = None,
        format: str,
        file_name: str | None = None,
        version: int,
    ) -> dict:
        """Insert a new Master CV version (AC-14)."""
        row = self._conn.execute(
            text(
                """
                INSERT INTO master_cvs (content, file_path, format, file_name, version)
                VALUES (:content, :file_path, :format, :file_name, :version)
                RETURNING *
                """
            ),
            {
                "content": content,
                "file_path": file_path,
                "format": format,
                "file_name": file_name,
                "version": version,
            },
        ).fetchone()
        return _row_to_dict(row)

    def get_current_master_cv(self) -> dict:
        """Return the latest Master CV (highest id).

        Raises MasterCVNotFoundError when no row exists (AC-05).
        """
        row = self._conn.execute(
            text("SELECT * FROM master_cvs ORDER BY id DESC LIMIT 1")
        ).fetchone()
        if row is None:
            raise MasterCVNotFoundError("No Master CV has been uploaded yet.")
        return _row_to_dict(row)

    def list_master_cvs(self) -> list[dict]:
        """Return all Master CV versions in descending order (latest first)."""
        rows = self._conn.execute(
            text("SELECT * FROM master_cvs ORDER BY id DESC")
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Tailored CV (AC-02, AC-06)
    # ------------------------------------------------------------------

    def create_tailored_cv(
        self,
        *,
        application_id: int,
        master_cv_id: int,
        job_id: int,
        content: str | None = None,
        file_path: str | None = None,
        format: str,
        language: str,
        fact_sources: dict | None = None,
        unverified_facts: list | None = None,
    ) -> dict:
        """Insert a Tailored CV with fact tracing (AC-02, AC-06)."""
        row = self._conn.execute(
            text(
                """
                INSERT INTO tailored_cvs (
                    application_id, master_cv_id, job_id,
                    content, file_path, format, language,
                    fact_sources, unverified_facts
                ) VALUES (
                    :application_id, :master_cv_id, :job_id,
                    :content, :file_path, :format, :language,
                    :fact_sources::jsonb, :unverified_facts::jsonb
                )
                RETURNING *
                """
            ),
            {
                "application_id": application_id,
                "master_cv_id": master_cv_id,
                "job_id": job_id,
                "content": content,
                "file_path": file_path,
                "format": format,
                "language": language,
                "fact_sources": json.dumps(fact_sources) if fact_sources is not None else None,
                "unverified_facts": json.dumps(unverified_facts) if unverified_facts is not None else None,
            },
        ).fetchone()
        return _row_to_dict(row)

    def get_tailored_cv(self, application_id: int) -> dict | None:
        """Return the Tailored CV for an application, or None."""
        row = self._conn.execute(
            text("SELECT * FROM tailored_cvs WHERE application_id = :app_id"),
            {"app_id": application_id},
        ).fetchone()
        return _row_to_dict(row) if row else None

    # ------------------------------------------------------------------
    # Cover Letter (AC-02)
    # ------------------------------------------------------------------

    def create_cover_letter(
        self,
        *,
        application_id: int,
        job_id: int,
        content: str | None = None,
        file_path: str | None = None,
        format: str,
        language: str,
    ) -> dict:
        """Insert a Cover Letter."""
        row = self._conn.execute(
            text(
                """
                INSERT INTO cover_letters (
                    application_id, job_id, content, file_path, format, language
                ) VALUES (
                    :application_id, :job_id, :content, :file_path, :format, :language
                )
                RETURNING *
                """
            ),
            {
                "application_id": application_id,
                "job_id": job_id,
                "content": content,
                "file_path": file_path,
                "format": format,
                "language": language,
            },
        ).fetchone()
        return _row_to_dict(row)

    def get_cover_letter(self, application_id: int) -> dict | None:
        """Return the Cover Letter for an application, or None."""
        row = self._conn.execute(
            text("SELECT * FROM cover_letters WHERE application_id = :app_id"),
            {"app_id": application_id},
        ).fetchone()
        return _row_to_dict(row) if row else None
