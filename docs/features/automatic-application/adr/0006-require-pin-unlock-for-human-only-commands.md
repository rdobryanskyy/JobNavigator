---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
ticket: ""
---

# 0006 — Require a PIN unlock for human-only commands

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Rostyslav Dobryanskyy

## Context

Approval, Send Limits, Blocklist, Verified Answer і список дозволених систем може змінити тільки Job Seeker (AC-28). MCP-інструменти діють із правами того, хто їх викликає. На поточній інсталяції немає ні пароля, ні PIN, а Caddy відкриває порт 80 для локальної мережі.

## Decision drivers

- Модель і текст вакансії не можуть змінити жодне з цих налаштувань (spec §6.1)
- Дозволи має тільки власник акаунту (spec §6.1)
- Медіана часу на одну Application ≤ 3 хв (spec §7)

## Considered options

1. **PIN відкриває дії на 15 хв** — наявний PIN акаунту; запити MCP та API-ключа відхиляються.
2. **Відхиляти тільки MCP та API-ключ** — без PIN і без пароля.
3. **Вимагати пароль інсталяції** — функція працює тільки після встановлення пароля.

## Decision outcome

**Chosen:** Option 1. PIN доводить, що діє людина. Після одного введення кожен Approval — це одне натискання протягом 15 хв.

Повний список дій, які потребують PIN:

- схвалити Application; відновити відправлення; прибрати Application з черги;
- увімкнути Unattended Mode; змінити Send Limits, Blocklist, поточного роботодавця або список дозволених систем;
- додати, змінити, підтвердити або видалити Verified Answer; підтвердити факт без джерела;
- підтвердити, що це інша компанія (AC-17) або інша посада (AC-23);
- указати фактичний результат, позначити Submission як помилкову або Handoff як подану;
- переглянути або видалити копії; переглянути Verified Answer;
- підтвердити Master CV або компанію як джерело для Unattended Mode.

Без PIN працює тільки «зупинити все».

## Consequences

**Positive**
- Програма або інший пристрій у мережі не може схвалити Application
- Дія «зупинити все» PIN не потребує, тому ціль 3 не страждає

**Negative**
- Job Seeker має встановити PIN перед першим Approval і вводити його в кожній сесії перевірки
- Читання даних без пароля інсталяції лишається відкритим у локальній мережі, тому перегляд відповідей і копій теж потребує PIN

**Neutral**
- Дозвіл на 15 хв створюється за зразком наявного `owner_unlocked` у `backend/accounts/context.py`
- MCP не отримує інструментів для цієї функції в першій версії
- MCP може й далі змінювати базове CV та компанії, але зміна скасовує їхнє підтвердження

## Links

- Spec: [spec.md](../spec.md)
- SAD: [sad.md](../sad.md) §4
- Related ADR: [ADR-0004](./0004-store-verified-answers-in-dedicated-tables.md)
