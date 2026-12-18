---
id: T1
layer: migration
deps: []
owner: Tech Lead
size: S
status: todo
---

# T1 — Add ORM models and seed migration

**Feature:** [job-feedback](../spec.md) | **Layer:** migration
**Data model:** [data-model.md §Entities](../data-model.md#entities) | [data-model.md §Promote-time convention](../data-model.md#promote-time-convention-note)

## What to do

Add three new SQLAlchemy ORM classes and one new column to `backend/models/db.py`.
Add the `signal_penalty` ALTER statement to `backend/seed.py`.

### 1. Add ORM classes to `backend/models/db.py`

Add `JobFeedback`, `Signal`, and `JobSignal` as AccountScoped ORM classes.
Follow the UUID4 PK and TIMESTAMPTZ conventions from [data-model.md](../data-model.md).

The staged reference DDL is in [migrations/](../migrations/):
- `01_create_job_feedback.up.sql` — `job_feedback` table with indexes
- `02_create_signals.up.sql` — `signals` table with UNIQUE constraint + indexes
- `03_create_job_signals.up.sql` — `job_signals` join table with UNIQUE constraint + indexes

Do NOT run the SQL files directly. `Base.metadata.create_all()` in `create_tables()` is the
promotion path. The SQL files are reference DDL and the source of truth for column definitions.

Add `signal_penalty = Column(Integer, nullable=False, default=0)` to the existing `Job` model.

### 2. Add ALTER statement to `backend/seed.py`

Add this line to the list in `run_migrations()`:

```python
"ALTER TABLE jobs ADD COLUMN IF NOT EXISTS signal_penalty INTEGER NOT NULL DEFAULT 0",
```

Reference: [04_add_signal_penalty_to_jobs.up.sql](../migrations/04_add_signal_penalty_to_jobs.up.sql).

## Acceptance criteria

Satisfies: [spec.md §5](../spec.md#5-acceptance-criteria) — structural pre-condition for all ACs.

## Definition of done

- `backend/models/db.py` defines `JobFeedback`, `Signal`, `JobSignal`, and `Job.signal_penalty`.
- `backend/seed.py` includes the `signal_penalty` ALTER statement.
- `pytest` passes with SQLite `:memory:` (all three tables create without error).
- Each new table matches the column definitions and constraints in [data-model.md](../data-model.md).

## Files touched

- `backend/models/db.py`
- `backend/seed.py`
- `docs/features/job-feedback/migrations/01_create_job_feedback.up.sql` (read-only reference)
- `docs/features/job-feedback/migrations/02_create_signals.up.sql` (read-only reference)
- `docs/features/job-feedback/migrations/03_create_job_signals.up.sql` (read-only reference)
- `docs/features/job-feedback/migrations/04_add_signal_penalty_to_jobs.up.sql` (read-only reference)
