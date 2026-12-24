---
id: T26
title: "Додати запуски за розкладом, сповіщення та щоденну звірку"
layer: "wiring"
deps: ["T16", "T24"]
acs: ["AC-10", "AC-13", "AC-16", "AC-20", "AC-21", "AC-27", "AC-29"]
files_hint: ["backend/scheduler.py", "backend/notifier/telegram.py", "backend/apply/reconcile.py", "backend/apply/notifications.py", "backend/tests/test_apply_scheduler.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T26 — Додати запуски за розкладом, сповіщення та щоденну звірку

## Why

Джерела: [sad.md](../sad.md) §7 Monitoring; [events.md](../contracts/events.md) `notification_sent`, `submission_finished`; [spec.md](../spec.md) §6 Повнота запису.
Критерії: [AC-10, AC-13, AC-16, AC-20, AC-21, AC-27, AC-29](../spec.md#5-acceptance-criteria).

## What

- Запуск Unattended Mode, продовження підготовки після паузи й перезапуску.
- Обробка завершених Submission: нова підготовка після `content_changed`.
- Чотири нейтральні сповіщення в Telegram.
- Щоденна звірка записів із результатом у `JobRun`.

Файли:

- `backend/scheduler.py`
- `backend/notifier/telegram.py`
- `backend/apply/reconcile.py`
- `backend/apply/notifications.py`
- `backend/tests/test_apply_scheduler.py`

## Definition of Done

- [ ] Тест тексту для кожного `kind` зі справжньою на вигляд компанією та посадою у даних.
- [ ] Тест звірки: без копії — помилка; з `copies_purged_at` — ні.
- [ ] Помилка Telegram не змінює стан Submission.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Worker не має доступу до Telegram: сповіщення надсилає тільки backend.
