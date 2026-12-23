---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
ticket: ""
---

# 0007 — Enforce a local-only mode in the shared LLM client

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** Rostyslav Dobryanskyy

## Context

Tailored CV, Cover Letter, Open Answer та відповіді обробляє тільки локальний AI Provider (spec §6.1). Спільна функція `call_llm` після помилок переходить на резервний провайдер, який може бути хмарним. Генератори CV, листа й відповідей не використовують `call_llm`: вони мають власний вибір провайдера і викликають `_dispatch` напряму. Цей провайдер теж може бути хмарним.

## Decision drivers

- Система не переходить на хмарний AI Provider (spec §6.1, AC-27)
- Підготовка Application p95 ≤ 5 хв з локальним AI Provider (spec §6)

## Considered options

1. **Режим local-only у спільному клієнті `llm_client.py`** — тільки LM Studio або Ollama за локальною адресою, без резервного провайдера.
2. **Окремий локальний клієнт** — новий модуль без хмарного коду.
3. **Перевірка налаштувань перед підготовкою** — система тільки дивиться, який провайдер вибрано.

## Decision outcome

**Chosen:** Option 1. Перевірка стоїть у `_dispatch` і в `call_autofill_llm_stream`, який викликає провайдерів сам. Тому вона захищає `call_llm` та всі наявні генератори. У цьому режимі резервний провайдер вимкнено. Якщо модель недоступна, підготовка чекає (AC-27).

## Consequences

**Positive**
- Генератори CV і листа не потрібно переписувати
- Job Seeker може й далі використовувати хмарну модель для скорингу

**Negative**
- Зміна у функції, яку використовують усі AI-функції, потребує регресійних тестів
- Новий код із прямим викликом провайдера обійшов би перевірку, тому окремий тест шукає такі виклики

**Neutral**
- Режим передається через `ContextVar`, як контекст акаунту
- Tailored CV, створений раніше хмарною моделлю, не використовується: система створює його знову локально

## Links

- Spec: [spec.md](../spec.md)
- SAD: [sad.md](../sad.md) §4
- Related ADR: [ADR-0008](./0008-link-facts-to-sources-and-check-them-in-code.md)
