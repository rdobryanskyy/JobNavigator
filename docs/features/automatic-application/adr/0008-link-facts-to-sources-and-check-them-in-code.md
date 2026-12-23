---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
ticket: ""
---

# 0008 — Link facts to sources and check them in code

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Rostyslav Dobryanskyy

## Context

Генератор CV може додати досвід, якого немає в Master CV. В Unattended Mode ніхто не читає текст перед відправленням. job-navigator ADR-0007 вимагає відстеження джерел, але в коді його ще немає.

## Decision drivers

- Кожен факт має джерело в Master CV або у Verified Answer (AC-02)
- Правдивість — перша ціль якості (§1)
- Підготовка Application p95 ≤ 5 хв (spec §6)

## Considered options

1. **Посилання на джерело та перевірка кодом** — модель називає джерело, а код порівнює числа, дати, компанії, інструменти й посади.
2. **Тільки власні речення Job Seeker** — система вибирає речення з Master CV і підтверджених блоків.
3. **Друга перевірка моделлю** — локальна модель порівнює готовий текст із Master CV.

## Decision outcome

**Chosen:** Option 1. Перевірка дає однаковий результат щоразу. Master CV — це базове CV, яке Job Seeker підтвердив із PIN; система зберігає його SHA-256 і після зміни не використовує новий текст до нового підтвердження. Твердження без джерела блокує Approval і Unattended Mode, доки Job Seeker не підтвердить або не видалить його.

## Consequences

**Positive**
- Результат можна перевірити звичайними тестами
- Підтверджений факт стає Verified Answer для наступних Application

**Negative**
- Деякі правильні твердження система позначить помилково
- Змінений зміст із тими самими словами може пройти перевірку, тому перевірка людиною лишається важливою

**Neutral**
- Реалізує job-navigator ADR-0007 для Application

**Доповнення 2026-12-23:** код приймає твердження тільки тоді, коли воно відповідає відомій формі речення або точному тексту джерела. Невідоме речення не має джерела. Тому перефразоване або перекладене речення потребує підтвердження Job Seeker, навіть якщо воно правильне.

## Links

- Spec: [spec.md](../spec.md)
- SAD: [sad.md](../sad.md) §4
- Related ADR: [ADR-0004](./0004-store-verified-answers-in-dedicated-tables.md), [ADR-0007](./0007-enforce-local-only-mode-in-shared-llm-client.md)
