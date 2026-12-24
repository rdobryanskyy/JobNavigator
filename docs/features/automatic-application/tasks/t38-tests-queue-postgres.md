---
id: T38
title: "Перевірити чергу та зупинку на справжній PostgreSQL"
layer: "tests"
deps: ["T23", "T24"]
acs: ["AC-13", "AC-15", "AC-21", "AC-30"]
files_hint: ["backend/tests/integration/test_apply_queue_pg.py", ".github/workflows/ci.yml"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T38 — Перевірити чергу та зупинку на справжній PostgreSQL

## Why

Джерела: [sad.md](../sad.md) §10 QG-2, QG-3; [spec.md](../spec.md) §6 (зупинка, повтори, темп); [ADR-0002](../adr/0002-use-postgresql-table-as-submission-queue.md).
Критерії: [AC-13, AC-15, AC-21, AC-30](../spec.md#5-acceptance-criteria).

## What

- Два процеси worker, одне блокування.
- Примусова зупинка worker у стані `clicking` і перезапуск.
- Зупинка із заповненою чергою.
- Сервіс PostgreSQL 16 у CI для цих тестів.

Файли:

- `backend/tests/integration/test_apply_queue_pg.py`
- `.github/workflows/ci.yml`

## Definition of Done

- [ ] Тести проходять локально на тимчасовій базі та в CI.
- [ ] Без PostgreSQL тести пропущено з видимою причиною.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Не використовувати робочу базу. Тест має відмовитися від бази з назвою `jobnavigator`.
- Паузу 2 хв перевіряти підставленим годинником, а не очікуванням.
- CI запускається для `main`, а головна гілка цього репозиторію — `master`. Перевірити, чи CI взагалі працює.
