---
id: T24
title: "Вибирати й відправляти вакансії в Unattended Mode"
layer: "app"
deps: ["T3", "T13", "T16", "T17", "T18", "T23"]
acs: ["AC-12", "AC-13", "AC-14", "AC-16", "AC-17", "AC-19", "AC-25", "AC-29", "AC-36"]
files_hint: ["backend/apply/unattended.py", "backend/apply/worker.py", "backend/tests/test_apply_unattended.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T24 — Вибирати й відправляти вакансії в Unattended Mode

## Why

Джерела: [sad.md](../sad.md) §6 Flow 6, Flow 7, Flow 9; [spec.md](../spec.md) AC-12–AC-14, AC-16, AC-25, AC-29.
Критерії: [AC-12, AC-13, AC-14, AC-16, AC-17, AC-19, AC-25, AC-29, AC-36](../spec.md#5-acceptance-criteria).

## What

- Увімкнути режим після Trial Run; перевірити межі та список систем.
- Вибрати вакансії, знайдені після ввімкнення, від вищої оцінки.
- Перевірити умови AC-13 і поставити Submission без Approval або зберегти причину.
- Вимкнути режим після трьох невдач поспіль; worker викликає цю перевірку після результату.

Файли:

- `backend/apply/unattended.py`
- `backend/apply/worker.py`
- `backend/tests/test_apply_unattended.py`

## Definition of Done

- [ ] Для кожної умови AC-13 і кожного винятку AC-14 є тест.
- [ ] Тест доводить, що вакансію, знайдену до ввімкнення, не взято.
- [ ] Тест доводить, що оцінка враховує штрафи Signal.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Використати ту саму функцію перевірок, що й T17.
- Оцінка після штрафів: наявна колонка `Job.signal_penalty`.
- Доки список систем із підтвердженими умовами порожній, режим увімкнути неможливо.
- Спільні файли: T22 (`worker.py`); T23 (`worker.py`). `implement` виконує ці задачі по черзі.
