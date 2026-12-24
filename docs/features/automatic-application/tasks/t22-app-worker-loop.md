---
id: T22
title: "Запустити цикл worker і читання форм"
layer: "app"
deps: ["T7", "T19"]
acs: ["AC-01", "AC-10", "AC-15"]
files_hint: ["backend/apply/worker.py", "backend/apply/browser.py", "backend/tests/test_apply_worker_loop.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T22 — Запустити цикл worker і читання форм

## Why

Джерела: [ADR-0001](../adr/0001-run-submissions-in-separate-worker-container.md), [ADR-0002](../adr/0002-use-postgresql-table-as-submission-queue.md); [events.md](../contracts/events.md) `form_read_requested`; [sad.md](../sad.md) §7.
Критерії: [AC-01, AC-10, AC-15](../spec.md#5-acceptance-criteria).

## What

- `python -m backend.apply.worker`: чекати на таблиці, взяти advisory lock, опитувати базу кожні 1–2 с.
- Записувати `last_seen_at`.
- Читати форми за `form_requested_at` у контексті акаунту власника.
- Запускати Chromium тільки на час роботи та завжди закривати його.

Файли:

- `backend/apply/worker.py`
- `backend/apply/browser.py`
- `backend/tests/test_apply_worker_loop.py`

## Definition of Done

- [ ] Тест доводить, що кожен рядок обробляється в `use_account` його власника.
- [ ] Тест доводить, що журнал не містить компанії, відповідей і тексту.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- OQ-06 не має межі. Рішення цього етапу: 2 спроби читання, як в AC-30.
- Advisory lock є тільки в PostgreSQL. На SQLite тест підставляє блокування; справжнє перевіряє T38.
- Якщо з'єднання з блокуванням обірвалося, worker має зупинити роботу, а не продовжити з новим з'єднанням.
- Спільні файли: T23 (`worker.py`); T24 (`worker.py`). `implement` виконує ці задачі по черзі.
