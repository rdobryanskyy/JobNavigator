---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
ticket: ""
---

# 0001 — Run submissions in a separate worker container

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Rostyslav Dobryanskyy

## Context

Система має відкрити Employer Form, заповнити її та відправити Application. Офіційні API Greenhouse, SmartRecruiters і Personio приймають заявки тільки з ключем роботодавця, тому потрібен браузер. Backend — один процес uvicorn: після його перезапуску всі фонові запуски отримують статус `failed`. Рішення визначає також target surfaces: `backend-service`, `web-frontend`, `worker`.

## Decision drivers

- Unattended Mode відправляє Application, коли Job Seeker зайнятий (US-05)
- 0 повторів після непідтвердженого результату (spec §6)
- ≤ 1 Submission одночасно (spec §6)
- Текст форми є недовіреним (AC-28)

## Considered options

1. **Окремий контейнер `submitter`** — той самий образ backend, інша команда запуску, власний Chromium.
2. **Усередині процесу backend** — APScheduler запускає браузер, як під час пошуку вакансій.
3. **Chrome-розширення** — заповнює, додає файли та натискає «відправити» у браузері Job Seeker.

## Decision outcome

**Chosen:** Option 1. Відправлення не залежить від відкритого браузера Job Seeker і від перезапуску backend. Ворожа сторінка форми працює окремо від API.

## Consequences

**Positive**
- Збій браузера не зупиняє dashboard
- Контейнер не отримує `.env`; йому потрібен тільки доступ до бази
- Можна зупинити тільки відправлення: `docker compose stop submitter`

**Negative**
- Ще один контейнер і більше пам'яті для другого Chromium
- Сайт може блокувати автоматизований браузер частіше, ніж звичайний; кожне блокування стає Handoff
- Компроміс коду worker дає доступ до бази разом із ключами в таблиці `settings`, бо окремої ролі бази в першій версії немає

**Neutral**
- Worker також читає питання форми, якщо система не публікує їх через API
- Worker запускає Chromium без `_STEALTH_ARGS` зі `scraper/_shared/browser.py`

## Links

- Spec: [spec.md](../spec.md)
- SAD: [sad.md](../sad.md) §4
- Related ADR: [ADR-0002](./0002-use-postgresql-table-as-submission-queue.md), [ADR-0005](./0005-use-one-adapter-per-recruitment-system.md)
