---
id: T5
title: "Розпізнавати тип питання, країну та варіант відповіді німецькою й англійською"
layer: "domain"
deps: ["T4"]
acs: ["AC-07", "AC-08", "AC-09", "AC-32"]
files_hint: ["backend/apply/domain/questions.py", "backend/tests/test_apply_domain_questions.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T5 — Розпізнавати тип питання, країну та варіант відповіді німецькою й англійською

## Why

Джерела: [spec.md](../spec.md) AC-07, AC-09, AC-32; [ADR-0004](../adr/0004-store-verified-answers-in-dedicated-tables.md), [ADR-0005](../adr/0005-use-one-adapter-per-recruitment-system.md).
Критерії: [AC-07, AC-08, AC-09, AC-32](../spec.md#5-acceptance-criteria).

## What

- Визначити тип питання (`kind`), зокрема всі типи Sensitive Answer, для німецьких і англійських назв.
- Визначити країну з назви в питанні. Список країн — з `backend/countries.py`.
- Порівняти формулювання без регістру та пунктуації (`text_hash`).
- Вибрати варіант відповіді тільки за точним збігом після нормалізації.

Файли:

- `backend/apply/domain/questions.py`
- `backend/tests/test_apply_domain_questions.py`

## Definition of Done

- [ ] Табличні тести для кожного типу обома мовами, для Німеччини, США та третьої країни.
- [ ] Тест на варіант «Yes, from now on» і на питання без країни.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Невідомий тип — це відкритий пункт, а не здогадка.
- Мовні вимоги мають кілька мов: тип `language_level` потребує назви мови в питанні (OQ-08).
