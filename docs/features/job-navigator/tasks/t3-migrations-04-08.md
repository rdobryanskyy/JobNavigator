# T3 — Promote staged migrations 04-08 to Alembic; verify up and down (profiles + CVs + applications)

**Layer:** `migration`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** S (< 4 hours)
**Deps:** T2
**ACs:** [spec.md §5 AC-02](../spec.md), [AC-03](../spec.md), [AC-05](../spec.md), [AC-06](../spec.md), [AC-14](../spec.md)

## Goal

Promote staged SQL migrations 04-08 into Alembic. These cover `search_profiles`, `master_cvs`, `applications`, `tailored_cvs`, and `cover_letters`. Verify up and down. Confirm the schema matches [data-model.md](../data-model.md), including the partial UNIQUE index on `applications` for the duplicate Applied guard (AC-08).

## Implementation notes

1. Create five Alembic migration scripts from the staged SQL files, in order:
   - `04_create_search_profiles` → `search_profiles` table with TEXT[] columns.
   - `05_create_master_cvs` → `master_cvs` table (append-only versioning pattern).
   - `06_create_applications` → `applications` table with the partial UNIQUE index `idx_applications_job_applied ON (job_id) WHERE status = 'applied'` (enforces AC-08).
   - `07_create_tailored_cvs` → `tailored_cvs` table with JSONB columns `fact_sources` and `unverified_facts`.
   - `08_create_cover_letters` → `cover_letters` table.
2. Run `alembic upgrade head` and confirm all five tables are created.
3. Run `alembic downgrade base` and confirm all eight tables (from T2 and T3) are removed.
4. Run `alembic upgrade head` again to leave the full schema ready.

**Staged source files:**
- `docs/features/job-navigator/migrations/04_create_search_profiles.{up,down}.sql`
- `docs/features/job-navigator/migrations/05_create_master_cvs.{up,down}.sql`
- `docs/features/job-navigator/migrations/06_create_applications.{up,down}.sql`
- `docs/features/job-navigator/migrations/07_create_tailored_cvs.{up,down}.sql`
- `docs/features/job-navigator/migrations/08_create_cover_letters.{up,down}.sql`

## DoD

- `alembic upgrade head` completes without error for all 8 migrations.
- `alembic downgrade base` removes all 8 tables without error.
- The live schema matches [data-model.md](../data-model.md) for all 8 entities including all indexes and the partial UNIQUE constraint on `applications`.
- The JSONB columns `fact_sources` and `unverified_facts` exist on `tailored_cvs`.
