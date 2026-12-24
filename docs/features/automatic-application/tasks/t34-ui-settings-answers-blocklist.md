---
id: T34
title: "Створити налаштування Blocklist, Verified Answer і джерел"
layer: "ui"
deps: ["T30", "T31"]
acs: ["AC-02", "AC-07", "AC-17", "AC-18", "AC-32", "AC-35", "AC-36", "AC-40"]
files_hint: ["frontend/src/App.jsx", "frontend/src/screens/ApplySettings.jsx", "frontend/src/components/apply/BlocklistSettings.jsx", "frontend/src/components/apply/AnswerSettings.jsx", "frontend/src/components/apply/SourceSettings.jsx", "frontend/src/__tests__/applySettings.test.jsx"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T34 — Створити налаштування Blocklist, Verified Answer і джерел

## Why

Джерела: [spec.md](../spec.md) US-03, US-07; [sad.md](../sad.md) §5 `ApplySettings.jsx`.
Критерії: [AC-02, AC-07, AC-17, AC-18, AC-32, AC-35, AC-36, AC-40](../spec.md#5-acceptance-criteria).

## What

- Blocklist і поточний роботодавець, зокрема «роботодавця немає».
- Список Verified Answer з країною, датою та строком; додати, змінити, видалити.
- Підтвердження Master CV і компаній.

Файли:

- `frontend/src/App.jsx`
- `frontend/src/screens/ApplySettings.jsx`
- `frontend/src/components/apply/BlocklistSettings.jsx`
- `frontend/src/components/apply/AnswerSettings.jsx`
- `frontend/src/components/apply/SourceSettings.jsx`
- `frontend/src/__tests__/applySettings.test.jsx`

## Definition of Done

- [ ] Тест для кожної з трьох частин екрана.
- [ ] Тест доводить, що змінене CV або компанія показані як непідтверджені.
- [ ] `tests/tools/stylelint.py` дає 0.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Використати `Input`, `Select`, `Row`, `RemoveLink`, `ConfirmDialog`.
- Спільні файли: T31 (`App.jsx`); T35 (`ApplySettings.jsx`). `implement` виконує ці задачі по черзі.
