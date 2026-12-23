---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
ticket: ""
---

# 0003 — Freeze approved content as a hashed snapshot in the database

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Rostyslav Dobryanskyy

## Context

Approval діє тільки для вмісту, який бачив Job Seeker (AC-05). Зараз PDF створюється під час кожного запиту, тому зміна шаблону змінила б уже схвалений документ. Запис про відправлене не може змінюватися після змін Master CV (AC-20).

## Decision drivers

- Система відправляє саме схвалений вміст (AC-03)
- 100% Submission мають копії документів, відповіді, згоди та результат (spec §6)
- Job Seeker може видалити копії (AC-31)

## Considered options

1. **Незмінна копія в базі** — PDF, відповіді, згоди й текст вакансії в одному рядку з SHA-256.
2. **Файли на диску, хеш у базі** — PDF у спільному Docker volume.
3. **Дані в базі, PDF під час відправлення** — зберігати JSON і створювати PDF знову.

## Decision outcome

**Chosen:** Option 1. Approval посилається на SHA-256 копії та діє 72 години (AC-05). Worker відправляє ті самі байти. Одна дія видаляє документи, відповіді та згоди.

## Consequences

**Positive**
- Повний доказ того, що отримав роботодавець
- Резервна копія бази містить весь запис

**Negative**
- PDF збільшують базу та резервні копії
- Старі резервні копії містять видалені дані до ротації

**Neutral**
- Нова версія Application створює нову копію; стара копія без Submission видаляється
- Нормалізований текст вакансії та форми зберігається поруч, щоб порівняти його перед відправленням

## Links

- Spec: [spec.md](../spec.md)
- SAD: [sad.md](../sad.md) §4
- Related ADR: [ADR-0002](./0002-use-postgresql-table-as-submission-queue.md), [ADR-0008](./0008-link-facts-to-sources-and-check-them-in-code.md)
