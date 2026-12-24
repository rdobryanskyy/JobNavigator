---
id: T1
title: "Додати таблиці налаштувань, Verified Answer, Blocklist і колонки підтвердження"
layer: "migration"
deps: []
acs: ["AC-07", "AC-09", "AC-12", "AC-15", "AC-17", "AC-18", "AC-25", "AC-32", "AC-35", "AC-36"]
files_hint: ["backend/models/db.py", "backend/seed.py", "backend/accounts/admin.py", "backend/tests/test_apply_models_settings.py", "docs/features/automatic-application/migrations/01_create_apply_settings.up.sql", "docs/features/automatic-application/migrations/01_create_apply_settings.down.sql", "docs/features/automatic-application/migrations/02_create_verified_answers.up.sql", "docs/features/automatic-application/migrations/02_create_verified_answers.down.sql", "docs/features/automatic-application/migrations/03_create_answer_phrasings.up.sql", "docs/features/automatic-application/migrations/03_create_answer_phrasings.down.sql", "docs/features/automatic-application/migrations/04_create_blocklist_entries.up.sql", "docs/features/automatic-application/migrations/04_create_blocklist_entries.down.sql", "docs/features/automatic-application/migrations/05_create_company_confirmations.up.sql", "docs/features/automatic-application/migrations/05_create_company_confirmations.down.sql", "docs/features/automatic-application/migrations/10_create_apply_worker_state.up.sql", "docs/features/automatic-application/migrations/10_create_apply_worker_state.down.sql", "docs/features/automatic-application/migrations/11_add_apply_confirmation_to_companies.up.sql", "docs/features/automatic-application/migrations/11_add_apply_confirmation_to_companies.down.sql", "docs/features/automatic-application/migrations/12_add_master_confirmation_to_resumes.up.sql", "docs/features/automatic-application/migrations/12_add_master_confirmation_to_resumes.down.sql", "docs/features/automatic-application/migrations/13_copy_us_answers_from_personas.up.sql", "docs/features/automatic-application/migrations/13_copy_us_answers_from_personas.down.sql"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T1 — Додати таблиці налаштувань, Verified Answer, Blocklist і колонки підтвердження

## Why

Джерела: [data-model.md](../data-model.md) Entities, Data rules і Seeds; [ADR-0004](../adr/0004-store-verified-answers-in-dedicated-tables.md), [ADR-0006](../adr/0006-require-pin-unlock-for-human-only-commands.md). Audit описує, як перенести міграції: [_audit](../_audit/data-model-2026-12-23.md).
Критерії: [AC-07, AC-09, AC-12, AC-15, AC-17, AC-18, AC-25, AC-32, AC-35, AC-36](../spec.md#5-acceptance-criteria).

## What

- ORM-класи для міграцій 01–05 і 10 у `backend/models/db.py`; таблиці створює `create_tables()`.
- Міграції 11–12: чотири `ALTER TABLE` у `run_migrations()` і колонки в моделях `Company` та `Resume`.
- Міграція 13: функція `migrate_us_answers(db)` у `backend/seed.py`; виклик у `run_seeds()` після `seed_persona()`.
- Нові моделі з `account_id` — у `_delete_plan()` (`backend/accounts/admin.py`).

Файли:

- `backend/models/db.py`
- `backend/seed.py`
- `backend/accounts/admin.py`
- `backend/tests/test_apply_models_settings.py`
- `docs/features/automatic-application/migrations/01_create_apply_settings.up.sql`
- `docs/features/automatic-application/migrations/01_create_apply_settings.down.sql`
- `docs/features/automatic-application/migrations/02_create_verified_answers.up.sql`
- `docs/features/automatic-application/migrations/02_create_verified_answers.down.sql`
- `docs/features/automatic-application/migrations/03_create_answer_phrasings.up.sql`
- `docs/features/automatic-application/migrations/03_create_answer_phrasings.down.sql`
- `docs/features/automatic-application/migrations/04_create_blocklist_entries.up.sql`
- `docs/features/automatic-application/migrations/04_create_blocklist_entries.down.sql`
- `docs/features/automatic-application/migrations/05_create_company_confirmations.up.sql`
- `docs/features/automatic-application/migrations/05_create_company_confirmations.down.sql`
- `docs/features/automatic-application/migrations/10_create_apply_worker_state.up.sql`
- `docs/features/automatic-application/migrations/10_create_apply_worker_state.down.sql`
- `docs/features/automatic-application/migrations/11_add_apply_confirmation_to_companies.up.sql`
- `docs/features/automatic-application/migrations/11_add_apply_confirmation_to_companies.down.sql`
- `docs/features/automatic-application/migrations/12_add_master_confirmation_to_resumes.up.sql`
- `docs/features/automatic-application/migrations/12_add_master_confirmation_to_resumes.down.sql`
- `docs/features/automatic-application/migrations/13_copy_us_answers_from_personas.up.sql`
- `docs/features/automatic-application/migrations/13_copy_us_answers_from_personas.down.sql`

## Definition of Done

- [ ] `backend/tests/test_apply_models_settings.py` проходить на SQLite: унікальні індекси, повторний `run_seeds()`, захист `persona_copied_at`, видалення акаунту.
- [ ] На тимчасовій PostgreSQL 16 схема з ORM збігається зі схемою з `.up.sql`; `.down.sql` повертає початкову схему.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Alembic і робочої теки `migrations/` немає: «перенести» означає ORM і `seed.py`.
- `.gitignore` приховує `*.sql`. SQL-файли потребують `git add -f`.
- Не запускати міграції на робочій базі під час тестів: вона містить справжні дані Job Seeker.
- Індекс для Verified Answer не охоплює `country IS NULL` (OQ-08); дублікат відхиляє код у T6.
- Спільні файли: T2 (`admin.py`, `db.py`). `implement` виконує ці задачі по черзі.
