---
skill: data-model
feature: job-feedback
date: 2026-12-17
result: PASS
---

# Data-model Audit — job-feedback (2026-12-17)

## Staged migration files

| Ordinal | File | Action |
|---|---|---|
| 01 | `docs/features/job-feedback/migrations/01_create_job_feedback.up.sql` | CREATE TABLE job_feedback |
| 01 | `docs/features/job-feedback/migrations/01_create_job_feedback.down.sql` | DROP TABLE job_feedback |
| 02 | `docs/features/job-feedback/migrations/02_create_signals.up.sql` | CREATE TABLE signals |
| 02 | `docs/features/job-feedback/migrations/02_create_signals.down.sql` | DROP TABLE signals |
| 03 | `docs/features/job-feedback/migrations/03_create_job_signals.up.sql` | CREATE TABLE job_signals |
| 03 | `docs/features/job-feedback/migrations/03_create_job_signals.down.sql` | DROP TABLE job_signals |
| 04 | `docs/features/job-feedback/migrations/04_add_signal_penalty_to_jobs.up.sql` | ALTER TABLE jobs ADD COLUMN signal_penalty |
| 04 | `docs/features/job-feedback/migrations/04_add_signal_penalty_to_jobs.down.sql` | ALTER TABLE jobs DROP COLUMN signal_penalty |

These files are staged — they are NOT in the live migrations tree. `implement` promotes
them when it builds the feature.

## Promote-time convention hint

The repo uses **manual DDL** — no Alembic, no sequential versioned files.

- New tables → add ORM classes to `backend/models/db.py`. `create_tables()` creates them.
- Column addition → add `ALTER TABLE jobs ADD COLUMN IF NOT EXISTS signal_penalty INTEGER NOT NULL DEFAULT 0` to `seed.run_migrations()` in `backend/seed.py`.
- Rollback → run `.down.sql` files manually on the database, then revert code.

No live migration file sequence number exists. The `01_`–`04_` ordinals are local to this feature.

## Convention deviations

None. All choices follow the patterns found in `backend/models/db.py`:
- UUID4 primary keys via `gen_random_uuid()`
- `account_id` FK with `ON DELETE CASCADE`, indexed (AccountScoped pattern)
- `TIMESTAMPTZ NOT NULL DEFAULT now()` for timestamps
- `IF NOT EXISTS` on all DDL statements
- No `CHECK` constraints (repo does not use them)
- No soft-delete (repo does not use it)
- Named constraints with `uq_` prefix

## Drift findings

| Finding | Type | Action |
|---|---|---|
| `job_feedback` table does not exist in `db.py` | field-without-column | Add `JobFeedback` ORM class at implement time |
| `signals` table does not exist in `db.py` | field-without-column | Add `Signal` ORM class at implement time |
| `job_signals` table does not exist in `db.py` | field-without-column | Add `JobSignal` ORM class at implement time |
| `Job.signal_penalty` field not in `db.py` | field-without-column | Add column to `Job` model; add to `seed.run_migrations()` |

No `_drift/` auto-fix migrations. These are new additions, not conflicts.

## Breaking-change decompositions

`04_add_signal_penalty_to_jobs.up.sql` adds `NOT NULL DEFAULT 0` to an existing table.

This is **not** a 3-step expand/backfill/contract situation. On PostgreSQL 11+, `ADD COLUMN`
with a constant `NOT NULL DEFAULT` does not rewrite the table and does not block reads or writes.
Existing rows immediately see the default value `0`. Single-step DDL is correct here.

## Items marked TBD

None.

## Self-check results (4 mandatory checks)

| Check | Result |
|---|---|
| Naming agrees with repo convention | PASS |
| Down reversibility (each CREATE has DROP; each ADD COLUMN has DROP COLUMN) | PASS |
| FK indexes (each FK column has a dedicated index) | PASS |
| Convention adherence (UUID4, TIMESTAMPTZ, manual DDL, no house-style additions) | PASS |

## Next stage

Migrations are staged — not yet in the live `migrations/` tree. `implement` promotes them.

Next stage: `/sdd:api job-feedback`

If there is no new or changed endpoint or public signature, skip to `/sdd:tasks job-feedback`.
For this feature, new REST endpoints are required (feedback CRUD, signals CRUD, batch re-score
trigger), so run `/sdd:api job-feedback`.
