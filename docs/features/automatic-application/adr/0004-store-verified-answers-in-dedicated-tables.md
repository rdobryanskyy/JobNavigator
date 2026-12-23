---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
ticket: ""
---

# 0004 — Store Verified Answers in dedicated tables

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Rostyslav Dobryanskyy

## Context

Persona має поле `authorized_us` тільки для США. MCP-інструмент `update_persona` може змінити Persona, але Verified Answer змінює тільки Job Seeker (AC-28). Відповідь про дозвіл на роботу залежить від країни (AC-09, AC-32), а відповідь про зарплату діє 90 днів (AC-07).

## Decision drivers

- 100% Sensitive Answer мають Verified Answer (spec §6)
- Нова країна не потребує зміни системи (AC-32)
- Тільки Job Seeker змінює Verified Answer (AC-28)

## Considered options

1. **Окремі таблиці** — `verified_answers` (тип, країна, значення, дата) і `answer_phrasings` (німецькі та англійські формулювання).
2. **Розширити Persona** — нові ключі, наприклад `authorized_de`, у наявних полях JSON.

## Decision outcome

**Chosen:** Option 1. Кожна відповідь має країну, точний текст і дату підтвердження. Формулювання обома мовами ведуть до однієї відповіді.

## Consequences

**Positive**
- Нова країна — це новий рядок
- Строк 90 днів — це перевірка дати
- MCP не має доступу до цих таблиць

**Negative**
- Persona і Verified Answer містять подібні дані; екран Persona має посилатися на новий список

**Neutral**
- Міграція копіює наявні відповіді для США з країною `US`
- Розширення застосовує `authorized_us` тільки тоді, коли питання називає США; інакше поле лишається порожнім

## Links

- Spec: [spec.md](../spec.md)
- SAD: [sad.md](../sad.md) §4
- Related ADR: [ADR-0006](./0006-require-pin-unlock-for-human-only-commands.md), [ADR-0008](./0008-link-facts-to-sources-and-check-them-in-code.md)
