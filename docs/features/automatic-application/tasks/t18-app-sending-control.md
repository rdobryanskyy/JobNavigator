---
id: T18
title: "Зупиняти, відновлювати та завершувати Submission рішенням Job Seeker"
layer: "app"
deps: ["T6", "T7"]
acs: ["AC-15", "AC-16", "AC-21", "AC-26", "AC-38"]
files_hint: ["backend/apply/sending.py", "backend/tests/test_apply_sending.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T18 — Зупиняти, відновлювати та завершувати Submission рішенням Job Seeker

## Why

Джерела: [sad.md](../sad.md) §6 Flow 5, Flow 8, Flow 9, Critical flow 2; [spec.md](../spec.md) AC-38.
Критерії: [AC-15, AC-16, AC-21, AC-26, AC-38](../spec.md#5-acceptance-criteria).

## What

- Зупинити все, відновити, прибрати з черги, відмовитися від Application.
- Вимкнути тільки Unattended Mode.
- Указати фактичний результат, позначити помилку, позначити Handoff як поданий вручну.

Файли:

- `backend/apply/sending.py`
- `backend/tests/test_apply_sending.py`

## Definition of Done

- [ ] Для кожної дії є тест успіху та тест неправильного стану.
- [ ] Тест доводить, що повторна зупинка нічого не змінює.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Відповідь «не надійшла» дає `failed`, а Application повертається до `ready` (OQ-05).
- Ручна подача не входить до Trial Run.
