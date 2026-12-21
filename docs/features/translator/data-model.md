---
status: Draft
owner: "Tech Lead (Rostyslav Dobryanskyy)"
updated_at: "2026-12-21"
feature: translator
schema_change: false
staged_migrations: 0
---

# Data Model — translator

> **Result: zero schema changes.**
> The translator feature is stateless. It reads `jobs.description` (an existing
> column) and calls an external service. No new tables and no new columns are needed.
> This is a valid result. Zero staged migrations exist in `docs/features/translator/migrations/`.

## 1. Entities and ER diagram

The feature touches one existing entity: `Job`. The diagram shows only the
columns that the translator route reads or validates.

```mermaid
erDiagram
    Job {
        UUID id PK
        UUID account_id FK
        Text description
        String status
    }
```

The `description` column is the only column the translator route reads.
The `status` column is not read by the route, but it determines whether the
description is fully loaded (AC-06).

## 2. Entity detail

### Job (existing — read-only for translator)

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `UUID` | No | PK, used in `POST /jobs/{id}/translate` |
| `account_id` | `UUID` | Yes | FK → `accounts.id`; existing auth scoping applies |
| `description` | `Text` | Yes | The text the translator route reads and passes to deep-translator |
| `status` | `String` | Yes | Not read by the route; relevant to AC-06 (description loading) |

**No new columns. No schema change.**

The translator route validates `len(description) <= 5000` before it calls the
external service (spec §6 NFR, QG-4). This is application-level validation, not
a database constraint.

The existing `AccountScoped` mixin and `Depends(get_db)` DI pattern apply to
the new route in the same way as all other routes. No change to the ORM model.

## 3. Indexes

No new indexes. The existing primary-key index on `jobs.id` serves the
`SELECT description FROM jobs WHERE id = {id}` query that the route makes.

| Index | Table | Columns | Query it serves | Action |
|---|---|---|---|---|
| `jobs_pkey` | `jobs` | `id` | `SELECT description FROM jobs WHERE id = ?` | Existing — no change |

## 4. Seeds

No bootstrap seeds. No lookup-data seeds.
The feature adds no data to the database.

## 5. Test fixtures

No new database fixtures are needed. The existing `Job` factory used in
`backend/tests/` is enough. The translator tests create a `Job` row with a
`description` value and assert the route response.

The test pattern follows the existing convention:
```python
DATABASE_URL=sqlite:///:memory: pytest backend/tests/test_translator.py -v
```

## 6. Migration convention (for reference)

The repo uses **SQLAlchemy `create_all` + inline `seed.py` ALTER TABLE** for
schema changes. There is no Alembic and no golang-migrate.

| Convention item | Value found in repo |
|---|---|
| Migration tool | SQLAlchemy `Base.metadata.create_all` + `seed.py` raw SQL |
| Naming | No dedicated `migrations/` folder; DDL lives in `seed.py` `run_migrations()` |
| PK strategy | `UUID` v4 (`uuid.uuid4`) |
| Audit columns | `created_at` with `utcnow` default; no `updated_at` on most tables |
| Delete strategy | Hard delete; `ondelete="CASCADE"` or `ondelete="SET NULL"` on FKs |
| String types | `String` (VARCHAR), `Text` for long content, `JSON` for arrays/objects |
| Idempotency | `IF NOT EXISTS` or `column_exists()` check in `seed.py` |

Since the translator has zero schema changes, no staged migration files exist.
The `docs/features/translator/migrations/` folder stays empty.
If a future iteration adds translation caching (accepted debt, spec §3), one
`CREATE TABLE` migration will be staged at that time following the convention above.
