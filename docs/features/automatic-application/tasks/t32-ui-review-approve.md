---
id: T32
title: "Показати Application для перевірки та Approval"
layer: "ui"
deps: ["T28", "T31"]
acs: ["AC-01", "AC-02", "AC-04", "AC-05", "AC-07", "AC-08", "AC-17", "AC-18", "AC-19", "AC-23", "AC-24", "AC-38"]
files_hint: ["frontend/src/screens/Apply.jsx", "frontend/src/components/apply/ApplicationReview.jsx", "frontend/src/components/apply/QuestionList.jsx", "frontend/src/components/apply/FactList.jsx", "frontend/src/components/apply/ApproveBar.jsx", "frontend/src/__tests__/applyReview.test.jsx"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T32 — Показати Application для перевірки та Approval

## Why

Джерела: [spec.md](../spec.md) US-01, US-02, US-03; [sad.md](../sad.md) §6 Critical flow 1, Flow 4, Flow 10, Flow 12.
Критерії: [AC-01, AC-02, AC-04, AC-05, AC-07, AC-08, AC-17, AC-18, AC-19, AC-23, AC-24, AC-38](../spec.md#5-acceptance-criteria).

## What

- Документи, питання з джерелом відповіді, факти та згоди в одному місці.
- Відповідь на питання, підтвердження або видалення факту, зміна чернетки, вибір згоди.
- Approval одним натисканням із хешем показаної копії.
- Вікна для подібної компанії, подібної посади та поточного роботодавця.

Файли:

- `frontend/src/screens/Apply.jsx`
- `frontend/src/components/apply/ApplicationReview.jsx`
- `frontend/src/components/apply/QuestionList.jsx`
- `frontend/src/components/apply/FactList.jsx`
- `frontend/src/components/apply/ApproveBar.jsx`
- `frontend/src/__tests__/applyReview.test.jsx`

## Definition of Done

- [ ] Тест для кожного коду помилки `approveApplication`.
- [ ] Тест доводить, що необов'язкова згода спочатку порожня.
- [ ] `tests/tools/stylelint.py` дає 0.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Використати `Card`, `SectionHead`, `Check`, `Textarea`, `Notice`, `ChoiceModal` з `ui.jsx`.
- Текст форми та вакансії показувати тільки як текст, ніколи як HTML.
- Спільні файли: T31 (`Apply.jsx`); T33 (`Apply.jsx`). `implement` виконує ці задачі по черзі.
