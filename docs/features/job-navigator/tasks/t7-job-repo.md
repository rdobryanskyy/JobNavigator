# T7 — Implement Job repository: dedup lookups, search filter queries, and score update

**Layer:** `infra`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T2, T4
**ACs:** [spec.md §5 AC-01](../spec.md), [AC-08](../spec.md), [AC-09](../spec.md), [AC-11](../spec.md)

## Goal

Implement the SQLAlchemy model and repository for `jobs` and `job_source_jobs`. The repository supports:
- Exact deduplication lookup by `content_hash` (AC-09, Flow 4 stage 1).
- Fuzzy dedup candidate query by `normalized_company_name` and `normalized_title` (AC-09, Flow 4 stage 2).
- Filtered search with Search Profile values, sorted by `ai_score` (AC-01).
- Scoring status update for the AI scoring queue (AC-11).
- Source merge (add a job_source_id to `job_source_jobs` for an existing job).

## Implementation notes

1. Create SQLAlchemy models `Job` and `JobSourceJob` from [data-model.md §jobs and §job_source_jobs](../data-model.md).
2. Create `JobRepository` with these methods:
   - `get_by_content_hash(hash: str) -> Job | None` — uses the UNIQUE index; returns None if not found.
   - `get_fuzzy_dedup_candidates(normalized_company: str, normalized_title: str) -> list[Job]` — uses `idx_jobs_dedup`; returns jobs where both columns match.
   - `create(data: CreateJobData) -> Job`
   - `add_source(job_id: int, source_id: int, source_url: str) -> None` — inserts into `job_source_jobs`; ignores conflict on `(job_id, job_source_id)`.
   - `search(filters: SearchFilters, sort: str, limit: int, offset: int) -> tuple[list[Job], int]` — applies job_titles, skills, locations, salary_min, salary_max, languages, experience_levels filters; sorts by `ai_score DESC` or `created_at DESC`.
   - `update_score(job_id: int, score: float, explanation: str, status: ScoringStatus) -> None`
   - `update_scoring_status(job_id: int, status: ScoringStatus) -> None`
   - `get_unscored(limit: int) -> list[Job]` — returns jobs with `scoring_status = 'pending'`.

Write integration tests using `JobFactory` and `JobSourceFactory` from [data-model.md §Test fixtures](../data-model.md).

## DoD

- `get_by_content_hash` returns the existing job for a known hash and None for an unknown hash.
- `get_fuzzy_dedup_candidates` returns candidate jobs by normalized company and title.
- `search` with filter values returns only jobs that match all active filters, sorted correctly.
- `update_score` and `update_scoring_status` update the correct columns.
- `add_source` inserts the junction row and does not raise on a duplicate source for the same job.
- All integration tests in `backend/jobs/tests/test_repository.py` pass with `pytest -x`.
