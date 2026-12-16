---
stage: data-model
date: "2026-12-16"
slug: job-navigator
result: PASS
---

# Data model audit — job-navigator — 2026-12-16

## Staged migration files

The following 16 files are staged under `docs/features/job-navigator/migrations/`.
They are **not yet in the live `migrations/` tree**. The `implement` stage promotes them.

| Ordinal | Up file | Down file | Tables / indexes created |
|---|---|---|---|
| 01 | `01_create_job_sources.up.sql` | `01_create_job_sources.down.sql` | `job_sources` |
| 02 | `02_create_jobs.up.sql` | `02_create_jobs.down.sql` | `jobs` + 4 indexes |
| 03 | `03_create_job_source_jobs.up.sql` | `03_create_job_source_jobs.down.sql` | `job_source_jobs` + 1 FK index |
| 04 | `04_create_search_profiles.up.sql` | `04_create_search_profiles.down.sql` | `search_profiles` |
| 05 | `05_create_master_cvs.up.sql` | `05_create_master_cvs.down.sql` | `master_cvs` |
| 06 | `06_create_applications.up.sql` | `06_create_applications.down.sql` | `applications` + 2 indexes + 1 partial UNIQUE |
| 07 | `07_create_tailored_cvs.up.sql` | `07_create_tailored_cvs.down.sql` | `tailored_cvs` + 1 UNIQUE + 2 FK indexes |
| 08 | `08_create_cover_letters.up.sql` | `08_create_cover_letters.down.sql` | `cover_letters` + 1 UNIQUE + 1 FK index |

**Promote-time convention hint:** Alembic with timestamp IDs. The `implement` stage assigns a real
timestamp at promotion. Example: `20261216_120000_create_job_sources.py`. The order of ordinals
(01–08) is the required promotion order — FK dependencies constrain it.

**Down order for a full rollback:** 08, 07, 06, 05, 04, 03, 02, 01.

---

## Convention decisions

This is a greenfield repo (no prior `migrations/`, no `architecture-map.md`). The convention source
is the `sad.md` for items that it states, and direct user confirmation for all other items.

| Topic | Decision | Source |
|---|---|---|
| PK strategy | `SERIAL` | `sad.md` §8 crosscutting — "Auto-increment integer IDs (PostgreSQL SERIAL)" |
| Table naming | Plural `snake_case` | Confirmed by user |
| Audit columns | `created_at` + `updated_at` `TIMESTAMPTZ NOT NULL DEFAULT now()` | Confirmed by user |
| Delete strategy | Hard delete | Confirmed by user |
| String type | `TEXT` for all variable-length strings | Confirmed by user |
| Migration tool | Alembic (timestamp IDs) | Confirmed by user |
| DB | PostgreSQL 16 | `sad.md` §2 |
| ORM | SQLAlchemy | `sad.md` §2 |
| CHECK constraints | None — no repo precedent; validation stays in Pydantic | Greenfield default |

---

## Convention deviations

None. All decisions follow the conventions confirmed above. No house-style additions.

---

## Drift detection

**Result: N/A — greenfield.**

No Python domain layer exists (no `backend/` source tree, no SQLAlchemy models). The Stage 0 audit
of upstream JobNavigator v3.1 (spec §8 OQ, risk §11) will produce the first domain layer. At that
point, re-run `data-model --drift-only` to map existing upstream models to these staged migrations
and identify any mismatches.

No `_drift/` files are created.

---

## Breaking-change decompositions

None — all migrations are greenfield `CREATE TABLE` statements. No existing tables are changed.

---

## Open items (<!-- TBD --> from the design doc)

| # | Location | Decision needed |
|---|---|---|
| 1 | `master_cvs` | Add `CHECK (content IS NOT NULL OR file_path IS NOT NULL)` if the repo adopts CHECK constraints after the Stage 0 audit of upstream JobNavigator v3.1. |

---

## Self-check results

| Check | Result | Notes |
|---|---|---|
| Naming agrees with the repo convention | PASS | Plural snake_case throughout |
| Down reversibility | PASS | Each CREATE TABLE has DROP TABLE; each CREATE INDEX has DROP INDEX in reverse order |
| FK indexes | PASS | Every REFERENCES column has a covering UNIQUE or B-tree index |
| Convention adherence | PASS | SERIAL PKs, TEXT strings, created_at + updated_at, hard delete, no CHECK |

---

## Notes for the promote step

1. Run `alembic revision --autogenerate` for each staged `.up.sql` or write the Alembic migration
   manually in the `upgrade()` / `downgrade()` Python functions that call `op.execute(sql)`.
2. Use timestamp IDs generated at promotion time, not the ordinal prefixes.
3. Promote in ordinal order (01 → 08) so FK dependencies are satisfied.
4. After promotion, delete the staged files from `docs/features/job-navigator/migrations/`.

---

## Next stage

Run `/sdd:api job-navigator`.
