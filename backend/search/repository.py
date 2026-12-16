"""Search Profile repository: CRUD for search_profiles table."""
from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection


class SearchProfileNotFoundError(Exception):
    def __init__(self, profile_id: int) -> None:
        super().__init__(f"Search profile {profile_id} not found.")
        self.profile_id = profile_id


def _row_to_dict(row: Any) -> dict:
    return dict(row._mapping)


class SearchProfileRepository:
    """Data-access layer for the search_profiles table."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def list_all(self) -> list[dict]:
        """Return all search profiles ordered by id."""
        rows = self._conn.execute(
            text("SELECT * FROM search_profiles ORDER BY id")
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def get(self, profile_id: int) -> dict:
        """Return a single search profile by id."""
        row = self._conn.execute(
            text("SELECT * FROM search_profiles WHERE id = :id"),
            {"id": profile_id},
        ).fetchone()
        if row is None:
            raise SearchProfileNotFoundError(profile_id)
        return _row_to_dict(row)

    def create(
        self,
        *,
        name: str,
        job_titles: list[str],
        skills: list[str],
        locations: list[str],
        salary_min: float | None,
        salary_max: float | None,
        languages: list[str],
        experience_levels: list[str],
        is_active: bool = True,
    ) -> dict:
        """Insert a new search profile and return the full row."""
        row = self._conn.execute(
            text(
                """
                INSERT INTO search_profiles (
                    name, job_titles, skills, locations,
                    salary_min, salary_max, languages, experience_levels, is_active
                ) VALUES (
                    :name, :job_titles, :skills, :locations,
                    :salary_min, :salary_max, :languages, :experience_levels, :is_active
                )
                RETURNING *
                """
            ),
            {
                "name": name,
                "job_titles": job_titles,
                "skills": skills,
                "locations": locations,
                "salary_min": salary_min,
                "salary_max": salary_max,
                "languages": languages,
                "experience_levels": experience_levels,
                "is_active": is_active,
            },
        ).fetchone()
        return _row_to_dict(row)
