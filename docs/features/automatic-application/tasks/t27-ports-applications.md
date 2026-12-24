---
id: T27
title: "Додати маршрути списку, створення, перегляду та чернетки Application"
layer: "ports"
deps: ["T9", "T16"]
acs: ["AC-01", "AC-08", "AC-11", "AC-14", "AC-22", "AC-24", "AC-27", "AC-37"]
files_hint: ["backend/api/routes_apply.py", "backend/tests/test_apply_routes_applications.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T27 — Додати маршрути списку, створення, перегляду та чернетки Application

## Why

Джерела: [openapi.yaml](../contracts/openapi.yaml) `listApplications`, `createApplication`, `getApplication`, `updateApplicationDraft`, `prepareApplicationAgain`.
Критерії: [AC-01, AC-08, AC-11, AC-14, AC-22, AC-24, AC-27, AC-37](../spec.md#5-acceptance-criteria).

## What

- П'ять операцій, їхні схеми запиту й відповіді та коди помилок.
- Список зі сторінками за курсором; без PIN причина з Blocklist має значення `hidden`.
- `Idempotency-Key` для створення та повторної підготовки.

Файли:

- `backend/api/routes_apply.py`
- `backend/tests/test_apply_routes_applications.py`

## Definition of Done

- [ ] Тест для кожного коду відповіді з контракту.
- [ ] `test_mt_leaks.py` проходить із новими маршрутами.
- [ ] Вміст Application без PIN не повертається там, де контракт цього вимагає.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- `routes_apply.py` спільний із T28: одна смуга.
- Спільні файли: T9 (`routes_apply.py`); T28 (`routes_apply.py`). `implement` виконує ці задачі по черзі.
