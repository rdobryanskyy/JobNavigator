---
id: T30
title: "Додати маршрути Blocklist, Verified Answer і джерел"
layer: "ports"
deps: ["T9", "T13", "T14"]
acs: ["AC-02", "AC-07", "AC-09", "AC-17", "AC-18", "AC-22", "AC-28", "AC-32", "AC-33", "AC-35", "AC-36", "AC-40"]
files_hint: ["backend/api/routes_apply_settings.py", "backend/tests/test_apply_routes_settings.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T30 — Додати маршрути Blocklist, Verified Answer і джерел

## Why

Джерела: [openapi.yaml](../contracts/openapi.yaml) теги `blocklist`, `verified-answers`, `sources`.
Критерії: [AC-02, AC-07, AC-09, AC-17, AC-18, AC-22, AC-28, AC-32, AC-33, AC-35, AC-36, AC-40](../spec.md#5-acceptance-criteria).

## What

- Чотири операції `blocklist`, чотири `verified-answers`, чотири `sources`.
- Усі операції потребують PIN там, де контракт має `x-requires-pin-unlock`.
- Підтвердження приймає `content_hash`, який бачив Job Seeker.

Файли:

- `backend/api/routes_apply_settings.py`
- `backend/tests/test_apply_routes_settings.py`

## Definition of Done

- [ ] Тест для кожного коду відповіді з контракту.
- [ ] Тест доводить, що MCP і наявні маршрути не можуть записати колонки підтвердження.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Перевірити `PATCH /api/companies/{id}` і `PATCH /api/resumes/{id}`: вони не мають приймати нові колонки.
- Спільні файли: T9 (`routes_apply_settings.py`). `implement` виконує ці задачі по черзі.
