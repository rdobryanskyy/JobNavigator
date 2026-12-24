---
id: T2
title: "Додати таблиці пакетів, копій, Submission і підтверджень посади"
layer: "migration"
deps: ["T1"]
acs: ["AC-01", "AC-03", "AC-05", "AC-20", "AC-21", "AC-23", "AC-26", "AC-30", "AC-31"]
files_hint: ["backend/models/db.py", "backend/accounts/admin.py", "backend/tests/test_apply_models_packages.py", "docs/features/automatic-application/migrations/06_create_application_packages.up.sql", "docs/features/automatic-application/migrations/06_create_application_packages.down.sql", "docs/features/automatic-application/migrations/07_create_package_snapshots.up.sql", "docs/features/automatic-application/migrations/07_create_package_snapshots.down.sql", "docs/features/automatic-application/migrations/08_create_submissions.up.sql", "docs/features/automatic-application/migrations/08_create_submissions.down.sql", "docs/features/automatic-application/migrations/09_create_role_confirmations.up.sql", "docs/features/automatic-application/migrations/09_create_role_confirmations.down.sql"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T2 — Додати таблиці пакетів, копій, Submission і підтверджень посади

## Why

Джерела: [data-model.md](../data-model.md) Aggregate: Application та Indexes; [ADR-0002](../adr/0002-use-postgresql-table-as-submission-queue.md), [ADR-0003](../adr/0003-freeze-approved-content-as-hashed-snapshot-in-database.md), [ADR-0009](../adr/0009-keep-application-packages-in-new-tables.md).
Критерії: [AC-01, AC-03, AC-05, AC-20, AC-21, AC-23, AC-26, AC-30, AC-31](../spec.md#5-acceptance-criteria).

## What

- ORM-класи `ApplicationPackage`, `PackageSnapshot`, `Submission`, `RoleConfirmation` та їхні індекси.
- PDF-колонки мають `deferred`, щоб список не читав їх.
- Фікстури `make_package`, `make_snapshot`, `make_submission` та інші з data-model §Test fixtures.
- Нові моделі — у `_delete_plan()`, дочірні перед батьківськими.

Файли:

- `backend/models/db.py`
- `backend/accounts/admin.py`
- `backend/tests/test_apply_models_packages.py`
- `docs/features/automatic-application/migrations/06_create_application_packages.up.sql`
- `docs/features/automatic-application/migrations/06_create_application_packages.down.sql`
- `docs/features/automatic-application/migrations/07_create_package_snapshots.up.sql`
- `docs/features/automatic-application/migrations/07_create_package_snapshots.down.sql`
- `docs/features/automatic-application/migrations/08_create_submissions.up.sql`
- `docs/features/automatic-application/migrations/08_create_submissions.down.sql`
- `docs/features/automatic-application/migrations/09_create_role_confirmations.up.sql`
- `docs/features/automatic-application/migrations/09_create_role_confirmations.down.sql`

## Definition of Done

- [ ] `backend/tests/test_apply_models_packages.py`: `uq_application_packages_job` і `uq_submissions_package_live` працюють на SQLite та PostgreSQL.
- [ ] Тест доводить, що запит списку не вибирає `cv_pdf` і `cover_letter_pdf`.
- [ ] Up і down проходять на тимчасовій PostgreSQL 16.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Частковий індекс потребує і `postgresql_where`, і `sqlite_where`; інакше тест на SQLite нічого не доводить.
- Таблиця `applications` не змінюється (ADR-0009).
- Спільні файли: T1 (`admin.py`, `db.py`). `implement` виконує ці задачі по черзі.
