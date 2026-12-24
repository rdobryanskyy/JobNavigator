---
id: T23
title: "Виконувати Submission без повтору після натискання"
layer: "app"
deps: ["T4", "T6", "T8", "T20", "T22"]
acs: ["AC-03", "AC-05", "AC-06", "AC-10", "AC-15", "AC-17", "AC-21", "AC-30"]
files_hint: ["backend/apply/submit_run.py", "backend/apply/worker.py", "backend/tests/test_apply_submit_run.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T23 — Виконувати Submission без повтору після натискання

## Why

Джерела: [ADR-0002](../adr/0002-use-postgresql-table-as-submission-queue.md); [sad.md](../sad.md) §6 Critical flow 1, Critical flow 2; [events.md](../contracts/events.md) `submission_finished`.
Критерії: [AC-03, AC-05, AC-06, AC-10, AC-15, AC-17, AC-21, AC-30](../spec.md#5-acceptance-criteria).

## What

- Перед стартом: зупинка, пауза 2 хв, Blocklist, 72 години, збіг хешу; для Unattended Mode також режим і ліміт.
- Порівняти вакансію, питання та згоди з копією.
- Зберегти номер спроби до відкриття форми та `clicking` до натискання.
- Один повтор до натискання; після натискання — тільки `unconfirmed`.
- Відновлення після перезапуску для `running` і `clicking`.

Файли:

- `backend/apply/submit_run.py`
- `backend/apply/worker.py`
- `backend/tests/test_apply_submit_run.py`

## Definition of Done

- [ ] Тест збою для кожного кроку до і після натискання з лічильником заявок.
- [ ] Тест доводить, що Blocklist перевірено вдруге безпосередньо перед натисканням.
- [ ] Тест доводить, що стан Application відповідає таблиці з `events.md`.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Найважливіша задача для цілі 2. Рев'ю має перевірити порядок «commit `clicking` → натискання».
- `clicking` зберігати через те саме з'єднання, яке тримає блокування (ADR-0002).
- Спільні файли: T22 (`worker.py`); T24 (`worker.py`). `implement` виконує ці задачі по черзі.
