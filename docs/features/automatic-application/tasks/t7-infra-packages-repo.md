---
id: T7
title: "Зберігати пакети, Submission і рядок трекера"
layer: "infra"
deps: ["T2", "T3", "T4"]
acs: ["AC-03", "AC-20", "AC-21", "AC-22", "AC-23", "AC-26"]
files_hint: ["backend/apply/repo.py", "backend/tests/test_apply_repo.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T7 — Зберігати пакети, Submission і рядок трекера

## Why

Джерела: [data-model.md](../data-model.md) `application_packages`, `submissions`, `role_confirmations`; [ADR-0002](../adr/0002-use-postgresql-table-as-submission-queue.md), [ADR-0009](../adr/0009-keep-application-packages-in-new-tables.md).
Критерії: [AC-03, AC-20, AC-21, AC-22, AC-23, AC-26](../spec.md#5-acceptance-criteria).

## What

- Створення пакета (один на вакансію), список зі сторінками, переходи станів через `domain/states.py`.
- Черга Submission: додати, скасувати, записати результат, прочитати останні результати режиму.
- Пошук тієї самої посади за 180 днів у пакетах і в старих рядках трекера.
- Одна функція створює рядок `applications` після підтвердженої або ручної подачі.

Файли:

- `backend/apply/repo.py`
- `backend/tests/test_apply_repo.py`

## Definition of Done

- [ ] Тести станів, трекера, сторінок списку та меж 180 днів проходять.
- [ ] Тест доводить, що рядок трекера створює тільки одна функція.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Непідтверджена Submission не створює рядка трекера, але враховується в пошуку посади.
