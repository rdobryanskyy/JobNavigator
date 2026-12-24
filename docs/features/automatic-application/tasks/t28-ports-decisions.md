---
id: T28
title: "Додати маршрути рішень Job Seeker щодо Application"
layer: "ports"
deps: ["T17", "T18", "T27"]
acs: ["AC-02", "AC-03", "AC-04", "AC-05", "AC-07", "AC-17", "AC-18", "AC-20", "AC-22", "AC-23", "AC-26", "AC-28", "AC-31", "AC-33", "AC-38"]
files_hint: ["backend/api/routes_apply.py", "backend/tests/test_apply_routes_decisions.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T28 — Додати маршрути рішень Job Seeker щодо Application

## Why

Джерела: [openapi.yaml](../contracts/openapi.yaml) `approveApplication`, `answerQuestion`, `confirmFact`, `withdrawApplication`, `markSubmittedManually`, `deleteApplicationCopies`, `getSnapshotDocument`.
Критерії: [AC-02, AC-03, AC-04, AC-05, AC-07, AC-17, AC-18, AC-20, AC-22, AC-23, AC-26, AC-28, AC-31, AC-33, AC-38](../spec.md#5-acceptance-criteria).

## What

- Сім операцій; усі потребують PIN.
- `Idempotency-Key` для Approval.
- PDF віддавати з копії, а не створювати знову.

Файли:

- `backend/api/routes_apply.py`
- `backend/tests/test_apply_routes_decisions.py`

## Definition of Done

- [ ] Тест для кожного коду відповіді з контракту.
- [ ] Параметризований тест PIN для всіх семи операцій.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- `routes_apply.py` спільний із T27: одна смуга.
- Спільні файли: T9 (`routes_apply.py`); T27 (`routes_apply.py`). `implement` виконує ці задачі по черзі.
