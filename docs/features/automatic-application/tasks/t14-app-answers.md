---
id: T14
title: "Знаходити, підтверджувати та видаляти Verified Answer"
layer: "app"
deps: ["T3", "T5", "T6", "T7"]
acs: ["AC-02", "AC-07", "AC-08", "AC-09", "AC-32", "AC-40"]
files_hint: ["backend/apply/answers.py", "backend/tests/test_apply_answers.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T14 — Знаходити, підтверджувати та видаляти Verified Answer

## Why

Джерела: [sad.md](../sad.md) §6 Flow 4; [data-model.md](../data-model.md) Data rules (видалення Verified Answer).
Критерії: [AC-02, AC-07, AC-08, AC-09, AC-32, AC-40](../spec.md#5-acceptance-criteria).

## What

- Для кожного питання форми: чинна відповідь, ймовірна відповідь для підтвердження або відкритий пункт.
- Зберегти відповідь разом із країною, датою та формулюванням.
- Перевірити строк 90 днів для зарплати, строку попередження та дати початку.
- Видалення або зміна відповіді скасовує Submission у черзі та переводить пакети в `needs_input` в одній транзакції.

Файли:

- `backend/apply/answers.py`
- `backend/tests/test_apply_answers.py`

## Definition of Done

- [ ] Для кожної гілки Flow 4 є тест.
- [ ] Тест доводить, що Submission у стані `running` не скасовано.
- [ ] Тест доводить, що Approval не перетворює Open Answer на Verified Answer.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Питання про дозвіл на роботу без країни не зберігається як формулювання.
