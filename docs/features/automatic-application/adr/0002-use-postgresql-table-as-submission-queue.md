---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
ticket: ""
---

# 0002 — Use a PostgreSQL table as the submission queue

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Rostyslav Dobryanskyy

## Context

Backend передає схвалену Application до worker (ADR-0001). Збій може статися одразу після натискання «відправити». Після перезапуску система має знати, що натискання могло відбутися.

## Decision drivers

- 0 повторів після непідтвердженого результату (spec §6)
- Нових Submission немає через ≤ 5 с після зупинки (spec §6)
- ≤ 1 Submission одночасно; пауза ≥ 2 хв між ними (spec §6)
- 100% Submission мають повний запис (spec §6)

## Considered options

1. **Таблиця `submissions` у PostgreSQL** — worker бере один рядок із блокуванням рядка та тримає одне блокування на всю інсталяцію.
2. **Redis із бібліотекою черг** — окреме сховище з готовими затримками та повторами.
3. **Прямий HTTP-виклик worker** — backend викликає worker, як зараз викликає `runner-manager`.

## Decision outcome

**Chosen:** Option 1. Черга і запис — це одні дані, тому вони не можуть розійтися. Worker зберігає стан `clicking` до натискання. Якщо після перезапуску він знаходить `clicking`, то ставить `unconfirmed` і не повторює спробу. Для `running` діє збережений номер спроби: один повтор, потім `failed`. Worker тримає advisory lock PostgreSQL на всю інсталяцію й зберігає `clicking` через те саме з'єднання, тому другий worker не може ні відправити, ні змінити чужий рядок.

## Consequences

**Positive**
- Нової інфраструктури немає; наявне резервне копіювання охоплює чергу
- Частковий унікальний індекс не дає створити другу активну Submission для однієї Application

**Negative**
- Worker опитує базу кожні 1–2 с
- Паузу, зупинку й один дозволений повтор (AC-30) пишемо самі

**Neutral**
- Перед відправленням worker знову перевіряє Blocklist і 72 години Approval; скасована Submission отримує стан `cancelled`
- Worker перевіряє прапорець зупинки перед кожним новим рядком; Submission, яка вже виконується, завершується (AC-15)
- SQLite не має advisory lock, тому тести черги потребують PostgreSQL

## Links

- Spec: [spec.md](../spec.md)
- SAD: [sad.md](../sad.md) §4
- Related ADR: [ADR-0001](./0001-run-submissions-in-separate-worker-container.md), [ADR-0009](./0009-keep-application-packages-in-new-tables.md)
