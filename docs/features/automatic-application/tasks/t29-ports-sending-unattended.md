---
id: T29
title: "Додати маршрути Submission, зупинки та Unattended Mode"
layer: "ports"
deps: ["T9", "T18", "T24"]
acs: ["AC-12", "AC-15", "AC-16", "AC-20", "AC-21", "AC-22", "AC-25", "AC-28", "AC-33", "AC-38"]
files_hint: ["backend/api/routes_apply_sending.py", "backend/tests/test_apply_routes_sending.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T29 — Додати маршрути Submission, зупинки та Unattended Mode

## Why

Джерела: [openapi.yaml](../contracts/openapi.yaml) теги `submissions`, `sending`, `unattended`.
Критерії: [AC-12, AC-15, AC-16, AC-20, AC-21, AC-22, AC-25, AC-28, AC-33, AC-38](../spec.md#5-acceptance-criteria).

## What

- П'ять операцій `submissions`, три `sending`, чотири `unattended`.
- «Зупинити все» працює без PIN; усе інше, що змінює дані, — з PIN.
- Стан worker і час наступної Submission у `getSending`.

Файли:

- `backend/api/routes_apply_sending.py`
- `backend/tests/test_apply_routes_sending.py`

## Definition of Done

- [ ] Тест для кожного коду відповіді з контракту.
- [ ] Тест доводить, що зупинка одного акаунту не зупиняє інший.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- SAD §5 має два файли маршрутів. Третій файл зберігає межу 800 рядків.
- Спільні файли: T9 (`routes_apply_sending.py`). `implement` виконує ці задачі по черзі.
