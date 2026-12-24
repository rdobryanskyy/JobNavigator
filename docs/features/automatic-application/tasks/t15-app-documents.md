---
id: T15
title: "Створювати документи та чернетки тільки локальною моделлю"
layer: "app"
deps: ["T11", "T12"]
acs: ["AC-01", "AC-02", "AC-08", "AC-27", "AC-28"]
files_hint: ["backend/apply/documents.py", "backend/tests/test_apply_documents.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T15 — Створювати документи та чернетки тільки локальною моделлю

## Why

Джерела: [ADR-0007](../adr/0007-enforce-local-only-mode-in-shared-llm-client.md), [ADR-0008](../adr/0008-link-facts-to-sources-and-check-them-in-code.md); [sad.md](../sad.md) §8 Untrusted text; [spec.md](../spec.md) AC-01, AC-08, AC-28.
Критерії: [AC-01, AC-02, AC-08, AC-27, AC-28](../spec.md#5-acceptance-criteria).

## What

- Tailored CV і Cover Letter через наявні генератори в режимі local-only, мовою вакансії.
- Чернетки Open Answer без нових фактів.
- Модель називає джерело кожного факту; `facts.py` перевіряє його.
- Текст вакансії та форми — тільки всередині `prompt_fence.fence()`.

Файли:

- `backend/apply/documents.py`
- `backend/tests/test_apply_documents.py`

## Definition of Done

- [ ] Тест доводить, що раніше створений хмарний Tailored CV не використано.
- [ ] Тест з інструкцією у вакансії порівнює Send Limits, Blocklist та Verified Answer до і після.
- [ ] Тест доводить, що `grounding_rules` не дозволяє вигаданих пунктів для Application.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Наявний `tailor_grounding(notes)` дозволяє пропонувати нові пункти. Для Application це заборонено.
- Якщо локальна модель повертає зіпсований JSON, використати `model_json.py`.
