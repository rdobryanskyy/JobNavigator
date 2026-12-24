---
id: T4
title: "Порівнювати текст, компанії та назви посад"
layer: "domain"
deps: []
acs: ["AC-05", "AC-17", "AC-23"]
files_hint: ["backend/apply/domain/text.py", "backend/apply/domain/companies.py", "backend/apply/domain/roles.py", "backend/tests/test_apply_domain_matching.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T4 — Порівнювати текст, компанії та назви посад

## Why

Джерела: [spec.md](../spec.md) AC-05, AC-17, AC-23; [sad.md](../sad.md) §8 Text comparison і Company matching.
Критерії: [AC-05, AC-17, AC-23](../spec.md#5-acceptance-criteria).

## What

- `text.py`: одна нормалізація для вакансії, питань і згод, SHA-256 і перелік відмінностей для екрана.
- `companies.py`: `company_key`, точний збіг і подібність ≥ 80%.
- `roles.py`: подібність назв посад ≥ 80%.
- Використати `difflib`; нової бібліотеки не додавати.

Файли:

- `backend/apply/domain/text.py`
- `backend/apply/domain/companies.py`
- `backend/apply/domain/roles.py`
- `backend/tests/test_apply_domain_matching.py`

## Definition of Done

- [ ] Табличні тести для правової форми, країни, регістру та умлаутів.
- [ ] Тести на межі подібності: 79% і 80%.
- [ ] Тест на кожну зміну, яку AC-05 враховує або не враховує.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Не викликати `same_role.company_words` напряму: його вираз `[a-z0-9]+` ділить «Müller» на частини, він не прибирає назву країни та не знає `SE` і `KG`.
- Назва, яка після нормалізації стала порожньою, — це невідомий роботодавець, а не збіг.
