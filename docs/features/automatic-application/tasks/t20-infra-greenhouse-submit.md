---
id: T20
title: "Заповнювати й відправляти форму Greenhouse"
layer: "infra"
deps: ["T5", "T19"]
acs: ["AC-03", "AC-10", "AC-24", "AC-30", "AC-39"]
files_hint: ["backend/apply/adapters/greenhouse.py", "backend/tests/fixtures/apply_forms/greenhouse/", "backend/tests/apply_form_server.py", "backend/tests/test_apply_adapter_greenhouse_submit.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T20 — Заповнювати й відправляти форму Greenhouse

## Why

Джерела: [ADR-0005](../adr/0005-use-one-adapter-per-recruitment-system.md), [ADR-0001](../adr/0001-run-submissions-in-separate-worker-container.md); [spec.md](../spec.md) AC-10, AC-30.
Критерії: [AC-03, AC-10, AC-24, AC-30, AC-39](../spec.md#5-acceptance-criteria).

## What

- Заповнити поля, вибрати варіанти за точним збігом, додати PDF із копії.
- Натискання «відправити» — окрема дія, щоб worker зберіг `clicking` перед нею.
- Розпізнати підтвердження, чітку помилку поля та незрозумілий результат.
- Локальний сервер форми для тестів рахує отримані заявки.

Файли:

- `backend/apply/adapters/greenhouse.py`
- `backend/tests/fixtures/apply_forms/greenhouse/`
- `backend/tests/apply_form_server.py`
- `backend/tests/test_apply_adapter_greenhouse_submit.py`

## Definition of Done

- [ ] Тест порівнює отримані байти з копією.
- [ ] Тест доводить, що виклик `submit` для системи поза списком дозволених неможливий.
- [ ] Тест доводить, що непозначена згода лишилася порожньою.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Chromium запускати без `_STEALTH_ARGS`, без зміни `navigator.webdriver` і без `_new_page` зі скрапера: SAD §4 забороняє приховувати автоматизацію.
- CI не має браузера. Тести з Chromium позначити маркером і запускати в контейнері backend.
- Спільні файли: T19 (`greenhouse.py`, `backend/tests/fixtures/apply_forms/greenhouse/`). `implement` виконує ці задачі по черзі.
