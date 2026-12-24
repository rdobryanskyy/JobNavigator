---
id: T35
title: "Створити налаштування Unattended Mode і Send Limits"
layer: "ui"
deps: ["T29", "T34"]
acs: ["AC-12", "AC-14", "AC-16", "AC-25", "AC-38", "AC-39"]
files_hint: ["frontend/src/screens/ApplySettings.jsx", "frontend/src/components/apply/UnattendedSettings.jsx", "frontend/src/__tests__/applyUnattended.test.jsx"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "S"
status: "done"
---

# T35 — Створити налаштування Unattended Mode і Send Limits

## Why

Джерела: [spec.md](../spec.md) US-05; [sad.md](../sad.md) §6 Flow 6.
Критерії: [AC-12, AC-14, AC-16, AC-25, AC-38, AC-39](../spec.md#5-acceptance-criteria).

## What

- Прогрес Trial Run, оцінка, ліміт, системи, вмикання та вимикання.
- Причина останнього вимкнення.
- Пояснення, коли жодна система не має підтверджених умов.

Файли:

- `frontend/src/screens/ApplySettings.jsx`
- `frontend/src/components/apply/UnattendedSettings.jsx`
- `frontend/src/__tests__/applyUnattended.test.jsx`

## Definition of Done

- [ ] Тест для порожнього `supported_ats`.
- [ ] Тест для кожного `off_reason`.
- [ ] `tests/tools/stylelint.py` дає 0.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Використати `Meter`, `Switch`, `Check`, `Input`.
- `ApplySettings.jsx` спільний із T34: одна смуга.
- Спільні файли: T34 (`ApplySettings.jsx`). `implement` виконує ці задачі по черзі.
