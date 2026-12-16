"""Job repository: dedup lookups, search filter queries, and score update.

AC-01: Search with Search Profile filter parameters; sort by ai_score DESC.
AC-08: Exact content_hash lookup for deduplication stage 1.
AC-09: Fuzzy dedup candidate query by normalized_company_name and normalized_title.
AC-11: Update ai_score, ai_score_explanation, and scoring_status.
"""
from __future__ import annotations

import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from backend.jobs.domain import ScoringStatus


class JobNotFoundError(Exception):
    def __init__(self, job_id: int) -> None:
        super().__init__(f"Job {job_id} not found.")
        self.job_id = job_id


def _row_to_dict(row: Any) -> dict:
    return dict(row._mapping)


class JobRepository:
    """Data-access layer for the jobs table."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get(self, job_id: int) -> dict:
        """Return the job with the given ID."""
        row = self._conn.execute(
            text("SELECT * FROM jobs WHERE id = :id"),
            {"id": job_id},
        ).fetchone()
        if row is None:
            raise JobNotFoundError(job_id)
        return _row_to_dict(row)

    def find_by_content_hash(self, content_hash: str) -> dict | None:
        """Stage 1 dedup: exact content_hash match (AC-09)."""
        row = self._conn.execute(
            text("SELECT * FROM jobs WHERE content_hash = :hash"),
            {"hash": content_hash},
        ).fetchone()
        return _row_to_dict(row) if row else None

    def find_fuzzy_candidates(
        self,
        normalized_company_name: str,
        normalized_title: str,
    ) -> list[dict]:
        """Stage 2 dedup: return candidates with matching company name and title (AC-09).

        Uses the idx_jobs_dedup index (normalized_company_name, normalized_title).
        """
        rows = self._conn.execute(
            text(
                """
                SELECT * FROM jobs
                WHERE normalized_company_name = :company
                  AND normalized_title = :title
                """
            ),
            {"company": normalized_company_name, "title": normalized_title},
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def search(self, filters: dict) -> list[dict]:
        """Return jobs filtered by Search Profile values, sorted by ai_score DESC (AC-01).

        Supported filters (all optional):
            job_titles      list[str] — any normalized_title contains one of these tokens
            skills          list[str] — description contains one of these tokens
            locations       list[str] — location contains one of these tokens
            languages       list[str] — language in list
            experience_levels list[str] — experience_level in list
            salary_min      float — salary_max >= salary_min
            salary_max      float — salary_min <= salary_max
        """
        conditions = ["1 = 1"]
        params: dict[str, Any] = {}

        job_titles = filters.get("job_titles") or []
        if job_titles:
            title_clauses = " OR ".join(
                f"normalized_title ILIKE :title_{i}" for i in range(len(job_titles))
            )
            conditions.append(f"({title_clauses})")
            for i, t in enumerate(job_titles):
                params[f"title_{i}"] = f"%{t.lower()}%"

        locations = filters.get("locations") or []
        if locations:
            loc_clauses = " OR ".join(
                f"location ILIKE :loc_{i}" for i in range(len(locations))
            )
            conditions.append(f"({loc_clauses})")
            for i, loc in enumerate(locations):
                params[f"loc_{i}"] = f"%{loc}%"

        languages = filters.get("languages") or []
        if languages:
            lang_params = {f"lang_{i}": lang for i, lang in enumerate(languages)}
            lang_in = ", ".join(f":lang_{i}" for i in range(len(languages)))
            conditions.append(f"language IN ({lang_in})")
            params.update(lang_params)

        experience_levels = filters.get("experience_levels") or []
        if experience_levels:
            lvl_params = {f"lvl_{i}": lvl for i, lvl in enumerate(experience_levels)}
            lvl_in = ", ".join(f":lvl_{i}" for i in range(len(experience_levels)))
            conditions.append(f"experience_level IN ({lvl_in})")
            params.update(lvl_params)

        salary_min = filters.get("salary_min")
        if salary_min is not None:
            conditions.append("salary_max >= :salary_min")
            params["salary_min"] = salary_min

        salary_max = filters.get("salary_max")
        if salary_max is not None:
            conditions.append("salary_min <= :salary_max")
            params["salary_max"] = salary_max

        where = " AND ".join(conditions)
        rows = self._conn.execute(
            text(f"SELECT * FROM jobs WHERE {where} ORDER BY ai_score DESC NULLS LAST"),
            params,
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def create(self, **fields: Any) -> dict:
        """Insert a new job and return the full row."""
        row = self._conn.execute(
            text(
                """
                INSERT INTO jobs (
                    title, normalized_title, company_name, normalized_company_name,
                    location, description, url, language,
                    salary_min, salary_max, salary_currency, experience_level,
                    content_hash, scoring_status,
                    last_updated_from_source
                ) VALUES (
                    :title, :normalized_title, :company_name, :normalized_company_name,
                    :location, :description, :url, :language,
                    :salary_min, :salary_max, :salary_currency, :experience_level,
                    :content_hash, :scoring_status,
                    :last_updated_from_source
                )
                RETURNING *
                """
            ),
            {
                "title": fields["title"],
                "normalized_title": fields["normalized_title"],
                "company_name": fields["company_name"],
                "normalized_company_name": fields["normalized_company_name"],
                "location": fields.get("location"),
                "description": fields.get("description"),
                "url": fields.get("url"),
                "language": fields.get("language"),
                "salary_min": fields.get("salary_min"),
                "salary_max": fields.get("salary_max"),
                "salary_currency": fields.get("salary_currency"),
                "experience_level": fields.get("experience_level"),
                "content_hash": fields["content_hash"],
                "scoring_status": fields.get("scoring_status", ScoringStatus.PENDING.value),
                "last_updated_from_source": fields.get(
                    "last_updated_from_source",
                    datetime.datetime.now(datetime.timezone.utc),
                ),
            },
        ).fetchone()
        return _row_to_dict(row)

    def update_score(
        self,
        job_id: int,
        *,
        ai_score: float | None,
        scoring_status: ScoringStatus,
        explanation: str | None = None,
    ) -> dict:
        """Write the AI score and status back to the job row (AC-11)."""
        row = self._conn.execute(
            text(
                """
                UPDATE jobs SET
                    ai_score             = :ai_score,
                    ai_score_explanation = :explanation,
                    scoring_status       = :scoring_status,
                    updated_at           = :updated_at
                WHERE id = :id
                RETURNING *
                """
            ),
            {
                "id": job_id,
                "ai_score": ai_score,
                "explanation": explanation,
                "scoring_status": scoring_status.value,
                "updated_at": datetime.datetime.now(datetime.timezone.utc),
            },
        ).fetchone()
        if row is None:
            raise JobNotFoundError(job_id)
        return _row_to_dict(row)

    def update_last_seen(self, job_id: int) -> None:
        """Mark the job as still visible from a source (AC-10)."""
        self._conn.execute(
            text(
                "UPDATE jobs SET last_updated_from_source = :now, updated_at = :now "
                "WHERE id = :id"
            ),
            {"id": job_id, "now": datetime.datetime.now(datetime.timezone.utc)},
        )
