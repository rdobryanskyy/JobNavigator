---
feature: job-feedback
status: Draft
date: 2026-12-17
---

# Data Model — job-feedback

## ER Diagram

```mermaid
erDiagram
    accounts {
        UUID id PK
    }
    jobs {
        UUID id PK
        UUID account_id FK
        float best_cv_score
        int signal_penalty
        string status
    }
    job_feedback {
        UUID id PK
        UUID account_id FK
        UUID job_id FK
        text text
        boolean note_only
        timestamptz created_at
    }
    signals {
        UUID id PK
        UUID account_id FK
        UUID source_feedback_id FK
        varchar category
        text normalized_value
        boolean enabled
        timestamptz created_at
        timestamptz updated_at
    }
    job_signals {
        UUID id PK
        UUID job_id FK
        UUID signal_id FK
        timestamptz created_at
    }

    accounts ||--o{ job_feedback : "owns"
    accounts ||--o{ signals : "owns"
    jobs ||--o{ job_feedback : "has"
    jobs ||--o{ job_signals : "has"
    signals ||--o{ job_signals : "triggers"
    job_feedback ||--o{ signals : "source-for"
```

## Entities

### job_feedback (aggregate root: JobFeedback)

Stores one feedback submission that a Job Seeker writes for a job. Multiple submissions
per job are allowed. The `note_only` flag is `true` when the LLM fails to extract
structured signals (AC-09, AC-15).

| Column | Type | Nullable | Default | Notes |
|---|---|---|---|---|
| `id` | UUID | NOT NULL | gen_random_uuid() | PK |
| `account_id` | UUID | NULL | — | FK → accounts(id) ON DELETE CASCADE; indexed |
| `job_id` | UUID | NOT NULL | — | FK → jobs(id) ON DELETE CASCADE |
| `text` | TEXT | NOT NULL | — | The free-text feedback from the Job Seeker |
| `note_only` | BOOLEAN | NOT NULL | false | Set to true when LLM cannot extract signals |
| `created_at` | TIMESTAMPTZ | NOT NULL | now() | Submission time |

No `updated_at` column. The spec does not allow editing feedback text — only delete and rewrite (spec §8).

### signals (aggregate root: Signal)

The Signal Store — one row per confirmed, non-duplicate hard-blocker per account.
Only confirmed signals are stored (ADR-0005). The `enabled` flag controls whether
a signal is active during scoring (AC-05).

| Column | Type | Nullable | Default | Notes |
|---|---|---|---|---|
| `id` | UUID | NOT NULL | gen_random_uuid() | PK |
| `account_id` | UUID | NULL | — | FK → accounts(id) ON DELETE CASCADE; indexed |
| `category` | VARCHAR(32) | NOT NULL | — | One of: language_gap, domain_mismatch, seniority_mismatch, location_mismatch, certification_missing, other |
| `normalized_value` | TEXT | NOT NULL | — | The extracted and normalized signal value |
| `source_feedback_id` | UUID | NULL | — | FK → job_feedback(id) ON DELETE SET NULL; the feedback that produced this signal |
| `enabled` | BOOLEAN | NOT NULL | true | Active signals participate in scoring |
| `created_at` | TIMESTAMPTZ | NOT NULL | now() | |
| `updated_at` | TIMESTAMPTZ | NOT NULL | now() | Updated on edit (category or normalized_value) |

UNIQUE constraint on `(account_id, category, normalized_value)` enforces the dedup rule (AC-07).

Limit of 100 active signals per account (spec §6.1) is enforced in the application layer, not the database.

### job_signals (join table: JobSignal)

Records which signals fired against which job during batch re-score. The batch re-score
writes these rows on each run; the UNIQUE constraint makes the writes idempotent
(ON CONFLICT DO NOTHING).

| Column | Type | Nullable | Default | Notes |
|---|---|---|---|---|
| `id` | UUID | NOT NULL | gen_random_uuid() | PK |
| `job_id` | UUID | NOT NULL | — | FK → jobs(id) ON DELETE CASCADE |
| `signal_id` | UUID | NOT NULL | — | FK → signals(id) ON DELETE CASCADE |
| `created_at` | TIMESTAMPTZ | NOT NULL | now() | Time of the batch re-score run that wrote this row |

UNIQUE constraint on `(job_id, signal_id)` prevents duplicate records per batch run.

No `account_id` column. Account scoping reaches this table through the `signal_id → signals.account_id` join.

### jobs — existing table, modified

One new column. No other columns change.

| Column | Type | Nullable | Default | Notes |
|---|---|---|---|---|
| `signal_penalty` | INTEGER | NOT NULL | 0 | Sum of penalties for triggered active signals, capped at 40 (AC-14). The feed sorts by `best_cv_score - signal_penalty` |

The original `best_cv_score` column stays unchanged (ADR-0004). This design lets batch
re-score recalculate the penalty without losing the LLM score.

## Indexes

| Index name | Table | Columns | Type | Query it serves |
|---|---|---|---|---|
| `ix_job_feedback_account_id` | job_feedback | account_id | B-tree | AccountScoped filter on all feedback queries |
| `ix_job_feedback_account_job` | job_feedback | (account_id, job_id) | B-tree | "Get feedback for job" — Flow 1 save, Flow 6 feed view |
| `ix_signals_account_id` | signals | account_id | B-tree | AccountScoped filter on all signal queries |
| `ix_signals_account_enabled` | signals | (account_id, enabled) | B-tree | "Load active signals for account" — batch re-score (Flow 2, Flow 7) |
| `ix_signals_source_feedback_id` | signals | source_feedback_id | B-tree | FK index; find signals created from a feedback row |
| `uq_signals_account_category_value` | signals | (account_id, category, normalized_value) | UNIQUE | Dedup check (AC-07); also serves as an index |
| `ix_job_signals_job_id` | job_signals | job_id | B-tree | FK index; "get triggered signals for job" — Flow 6 badge |
| `ix_job_signals_signal_id` | job_signals | signal_id | B-tree | FK index; cascade deletes when a signal is removed |
| `uq_job_signals_job_signal` | job_signals | (job_id, signal_id) | UNIQUE | Idempotent batch writes; also serves as an index |

No new index on `jobs.signal_penalty`. The feed sort expression `best_cv_score - signal_penalty`
cannot use a simple column index. At the current volume (< 500 jobs) a sequential scan of the
account's jobs is fast enough.

## Seeds

### Bootstrap seeds

None. The feature has no mandatory bootstrap data.

### Lookup seeds

None.

### Test fixtures

Do not put fixtures in migrations. Use pytest factory functions consistent with the
existing `backend/tests/` pattern:

```python
# Example factory — not a live migration.

def make_job_feedback(db, job_id, account_id, text="test feedback", note_only=False):
    from backend.models.db import JobFeedback
    import uuid
    fb = JobFeedback(
        id=uuid.uuid4(),
        account_id=account_id,
        job_id=job_id,
        text=text,
        note_only=note_only,
    )
    db.add(fb)
    db.commit()
    return fb


def make_signal(db, account_id, category="language_gap", value="German C1 required, have B1"):
    from backend.models.db import Signal
    import uuid
    sig = Signal(
        id=uuid.uuid4(),
        account_id=account_id,
        category=category,
        normalized_value=value,
        enabled=True,
    )
    db.add(sig)
    db.commit()
    return sig
```

PII guard: use `admin@example.test` or `Test User` in any fixture that includes personal data.
No real names, emails, or phone numbers in fixtures.

## Drift Detection

The domain layer (`backend/models/db.py`) does not yet define `JobFeedback`, `Signal`, or
`JobSignal` ORM models. The `Job` model does not yet have a `signal_penalty` field.

| Finding | Type | Action |
|---|---|---|
| `job_feedback` table | field-without-column | Add ORM class `JobFeedback` to `db.py` at implement time |
| `signals` table | field-without-column | Add ORM class `Signal` to `db.py` at implement time |
| `job_signals` table | field-without-column | Add ORM class `JobSignal` to `db.py` at implement time |
| `Job.signal_penalty` field | field-without-column | Add column to `Job` model in `db.py`; add to `seed.run_migrations()` |

No `_drift/` fix migrations are needed. These are new additions, not conflicts with
existing live columns.

## Self-check

| Check | Result |
|---|---|
| Naming agrees with repo convention (snake_case, plural nouns) | PASS |
| Each CREATE TABLE has a matching DROP TABLE in the down migration | PASS |
| Each ADD COLUMN has a matching DROP COLUMN in the down migration | PASS |
| Each FK column has a dedicated index | PASS — see index table above |
| Convention adherence: UUID4 PK, TIMESTAMPTZ, AccountScoped pattern, manual DDL | PASS |
| No house-style changes (no Alembic numbering, no soft-delete, no CHECK constraints) | PASS |
| No PII in seeds | PASS — no seed data |

## Promote-time convention note

This repo uses **manual DDL**, not Alembic or any versioned migration tool.
`create_tables()` calls `Base.metadata.create_all()`, and `seed.run_migrations()`
runs `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` statements.

At promotion (`implement`):

1. **New tables** (`job_feedback`, `signals`, `job_signals`): Add ORM classes to
   `backend/models/db.py`. `create_tables()` creates them on the next restart.
   The `.up.sql` files in this folder are reference DDL and the source for the
   `create_tables()` call. Do NOT run them directly — `Base.metadata.create_all()`
   is the actual promotion path.

2. **Column addition** (`jobs.signal_penalty`): Add this statement to the
   `run_migrations()` list in `backend/seed.py`:
   ```python
   "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS signal_penalty INTEGER NOT NULL DEFAULT 0",
   ```
   The `.up.sql` file documents the equivalent statement.

3. **Down migration**: The `.down.sql` files document the rollback SQL. To roll back,
   run the SQL manually on the database before reverting the code.

There is no sequential file number in the live repo. The `01_`, `02_`, `03_`, `04_`
ordinals in this feature folder only show the order in which the objects depend on
each other within the feature.
