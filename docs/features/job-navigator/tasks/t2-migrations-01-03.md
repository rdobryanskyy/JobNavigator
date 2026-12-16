# T2 — Promote staged migrations 01-03 to Alembic; verify up and down (sources + jobs)

**Layer:** `migration`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** S (< 4 hours)
**Deps:** T1
**ACs:** [spec.md §5 AC-04](../spec.md), [AC-09](../spec.md), [AC-12](../spec.md), [AC-13](../spec.md)

## Goal

The staged SQL migration files for `job_sources`, `jobs`, and `job_source_jobs` already exist at `docs/features/job-navigator/migrations/01_*` through `03_*`. Promote them into Alembic as versioned migrations. Verify that `alembic upgrade head` and `alembic downgrade base` both run cleanly. Confirm the schema matches [data-model.md](../data-model.md).

## Implementation notes

1. Confirm that the upstream Stage 0 audit (T1) established the Alembic configuration (`backend/alembic/env.py`, `alembic.ini`).
2. Create three Alembic migration scripts from the staged SQL files:
   - `01_create_job_sources` → `job_sources` table with all columns from [data-model.md §job_sources](../data-model.md).
   - `02_create_jobs` → `jobs` table with all columns and indexes (`uq_jobs_content_hash`, `idx_jobs_dedup`, `idx_jobs_scoring_status`, `idx_jobs_last_updated`, `idx_jobs_ai_score`).
   - `03_create_job_source_jobs` → `job_source_jobs` junction table with composite PK and `idx_job_source_jobs_source`.
3. Run `alembic upgrade head` inside the Docker Compose postgres container.
4. Run `alembic downgrade base` and confirm all three tables are removed cleanly.
5. Run `alembic upgrade head` again to leave the schema in the final state for T3.

**Staged source files:**
- `docs/features/job-navigator/migrations/01_create_job_sources.up.sql`
- `docs/features/job-navigator/migrations/01_create_job_sources.down.sql`
- `docs/features/job-navigator/migrations/02_create_jobs.up.sql`
- `docs/features/job-navigator/migrations/02_create_jobs.down.sql`
- `docs/features/job-navigator/migrations/03_create_job_source_jobs.up.sql`
- `docs/features/job-navigator/migrations/03_create_job_source_jobs.down.sql`

## DoD

- `alembic upgrade head` completes without error for migrations 01-03.
- `alembic downgrade base` removes all three tables without error.
- `alembic upgrade head` again restores the schema.
- The live schema matches [data-model.md](../data-model.md) sections `job_sources`, `jobs`, and `job_source_jobs` including all indexes.
