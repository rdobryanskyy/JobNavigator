---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
ticket: ""
---

# 0009 — Keep application packages in new tables

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Rostyslav Dobryanskyy

## Context

Таблиця `applications` — це трекер: рядок означає «заявку подано», і так її читають статистика, перевірка пошти, дайджест та MCP. Нова Application існує до відправлення й має власні стани. job-navigator ADR-0008 описує стани до подачі, але в коді їх немає.

## Decision drivers

- 100% Submission мають повний запис (spec §6)
- Система знаходить попередню заявку на ту саму посаду протягом 180 днів (AC-23)
- Наявні функції трекера не змінюються (§2)

## Considered options

1. **Нові таблиці, рядок трекера наприкінці** — `application_packages`, `package_snapshots`, `submissions`.
2. **Розширити `applications`** — додати стани на зразок `draft` та `approved`.

## Decision outcome

**Chosen:** Option 1. Наявний код і далі розуміє рядок трекера як подану заявку. Рядок виникає після підтвердженої Submission або після ручної позначки (AC-26).

## Consequences

**Positive**
- Статистика, пошта, дайджест і MCP працюють без змін
- Видалення копій (AC-31) не зачіпає трекер

**Negative**
- Одна назва для двох речей: у коді пакет називається `ApplicationPackage`, а на екрані — Application
- Зв'язок між пакетом і трекером створює тільки одна функція, інакше дані розійдуться

**Neutral**
- Запит на читання форми — це поле `application_packages`, а не рядок `submissions`
- Непідтверджена Submission не створює рядка трекера, але враховується в пошуку тієї самої посади
- Для Employer Form замінює місце зберігання з job-navigator ADR-0008; його стани лишаються

## Links

- Spec: [spec.md](../spec.md)
- SAD: [sad.md](../sad.md) §4
- Related ADR: [ADR-0002](./0002-use-postgresql-table-as-submission-queue.md), [ADR-0003](./0003-freeze-approved-content-as-hashed-snapshot-in-database.md)
