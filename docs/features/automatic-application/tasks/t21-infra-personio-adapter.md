---
id: T21
title: "Читати, заповнювати й відправляти форму Personio"
layer: "infra"
deps: ["T20"]
acs: ["AC-03", "AC-10", "AC-24", "AC-32", "AC-39"]
files_hint: ["backend/apply/adapters/personio.py", "backend/apply/adapters/__init__.py", "backend/tests/fixtures/apply_forms/personio/", "backend/tests/test_apply_adapter_personio.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T21 — Читати, заповнювати й відправляти форму Personio

## Why

Джерела: [ADR-0005](../adr/0005-use-one-adapter-per-recruitment-system.md); [sad.md](../sad.md) §1 Decision overrides (дві системи).
Критерії: [AC-03, AC-10, AC-24, AC-32, AC-39](../spec.md#5-acceptance-criteria).

## What

- Ті самі чотири дії контракту для Personio, зокрема німецькі назви полів.
- Зв'язати адаптер зі значенням `personio`, яке `link_kinds.py` уже записує в `apply_ats`.
- Система лишається поза списком дозволених для відправлення.

Файли:

- `backend/apply/adapters/personio.py`
- `backend/apply/adapters/__init__.py`
- `backend/tests/fixtures/apply_forms/personio/`
- `backend/tests/test_apply_adapter_personio.py`

## Definition of Done

- [ ] Спільний набір тестів контракту проходить для обох адаптерів.
- [ ] Тест доводить, що німецьке питання про дозвіл на роботу має країну `DE`.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- У репозиторії немає скрапера Personio: посилання надходить тільки як вставлене або з кар'єрної сторінки.
- Спільні файли: T19 (`__init__.py`). `implement` виконує ці задачі по черзі.
