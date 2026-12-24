---
id: T19
title: "Описати контракт адаптера та читати форму Greenhouse"
layer: "infra"
deps: ["T3"]
acs: ["AC-01", "AC-10", "AC-24", "AC-28", "AC-39"]
files_hint: ["backend/apply/adapters/__init__.py", "backend/apply/adapters/base.py", "backend/apply/adapters/greenhouse.py", "backend/tests/fixtures/apply_forms/greenhouse/", "backend/tests/test_apply_adapter_greenhouse_read.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T19 — Описати контракт адаптера та читати форму Greenhouse

## Why

Джерела: [ADR-0005](../adr/0005-use-one-adapter-per-recruitment-system.md); [sad.md](../sad.md) §5 (адаптер).
Критерії: [AC-01, AC-10, AC-24, AC-28, AC-39](../spec.md#5-acceptance-criteria).

## What

- `base.py`: чотири дії — прочитати, заповнити, відправити, розпізнати підтвердження — і винятки з кодами AC-10.
- Реєстр адаптерів і список систем із підтвердженими умовами. Список порожній (AC-39).
- Greenhouse: прочитати питання, варіанти, обов'язковість і згоди.
- Збережені сторінки форм без персональних даних.

Файли:

- `backend/apply/adapters/__init__.py`
- `backend/apply/adapters/base.py`
- `backend/apply/adapters/greenhouse.py`
- `backend/tests/fixtures/apply_forms/greenhouse/`
- `backend/tests/test_apply_adapter_greenhouse_read.py`

## Definition of Done

- [ ] Тест для кожного коду причини AC-10 під час читання.
- [ ] Згода з незрозумілою обов'язковістю має `required = null`.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Перший адаптер містить контракт: окремої задачі тільки для інтерфейсу немає.
- Спершу перевірити публічні питання Greenhouse Job Board API; браузер потрібен тільки тоді, коли API їх не дає (ADR-0001, Neutral).
- Жоден тест не звертається до справжнього роботодавця.
- Спільні файли: T20 (`greenhouse.py`, `backend/tests/fixtures/apply_forms/greenhouse/`); T21 (`__init__.py`). `implement` виконує ці задачі по черзі.
