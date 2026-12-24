---
id: T33
title: "Показати чергу, зупинку, запис і Handoff"
layer: "ui"
deps: ["T29", "T31"]
acs: ["AC-03", "AC-06", "AC-10", "AC-15", "AC-16", "AC-20", "AC-21", "AC-26", "AC-30", "AC-31"]
files_hint: ["frontend/src/screens/Apply.jsx", "frontend/src/components/apply/SendingBar.jsx", "frontend/src/components/apply/SubmissionQueue.jsx", "frontend/src/components/apply/SubmissionRecord.jsx", "frontend/src/components/apply/HandoffPanel.jsx", "frontend/src/__tests__/applySending.test.jsx"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T33 — Показати чергу, зупинку, запис і Handoff

## Why

Джерела: [spec.md](../spec.md) US-04, US-06, US-08; [sad.md](../sad.md) §6 Flow 5, Flow 8, Flow 11, §7 Monitoring.
Критерії: [AC-03, AC-06, AC-10, AC-15, AC-16, AC-20, AC-21, AC-26, AC-30, AC-31](../spec.md#5-acceptance-criteria).

## What

- «Зупинити все» завжди видно; відновлення показує чергу та старі Approval.
- Handoff: причина, посилання, документи й відповіді для копіювання, «я подав сам».
- Запис Submission і видалення копій із попередженням про резервні копії.
- Вибір результату для `unconfirmed`; попередження, якщо worker мовчить понад 60 с.

Файли:

- `frontend/src/screens/Apply.jsx`
- `frontend/src/components/apply/SendingBar.jsx`
- `frontend/src/components/apply/SubmissionQueue.jsx`
- `frontend/src/components/apply/SubmissionRecord.jsx`
- `frontend/src/components/apply/HandoffPanel.jsx`
- `frontend/src/__tests__/applySending.test.jsx`

## Definition of Done

- [ ] Тест для кожного стану Submission.
- [ ] Тест попередження про worker після 60 с.
- [ ] `tests/tools/stylelint.py` дає 0.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Використати `ConfirmDialog`, `CopyGlyph`, `Dot`, `Notice`; повідомлення — через `useToasts`.
- Видалення копій доступне через `deleteApplicationCopies` (T28); тест підставляє відповідь API.
- Спільні файли: T31 (`Apply.jsx`); T32 (`Apply.jsx`). `implement` виконує ці задачі по черзі.
