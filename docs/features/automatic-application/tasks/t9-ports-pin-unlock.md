---
id: T9
title: "Відкривати дії тільки для людини за PIN"
layer: "ports"
deps: []
acs: ["AC-15", "AC-22", "AC-28", "AC-33"]
files_hint: ["backend/accounts/auth.py", "backend/accounts/context.py", "backend/main.py", "backend/api/apply_guard.py", "backend/api/routes_apply_unlock.py", "backend/api/routes_apply.py", "backend/api/routes_apply_sending.py", "backend/api/routes_apply_settings.py", "backend/tests/test_apply_unlock.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T9 — Відкривати дії тільки для людини за PIN

## Why

Джерела: [ADR-0006](../adr/0006-require-pin-unlock-for-human-only-commands.md); [openapi.yaml](../contracts/openapi.yaml) `getUnlock`, `unlockWithPin`, `x-requires-pin-unlock`.
Критерії: [AC-15, AC-22, AC-28, AC-33](../spec.md#5-acceptance-criteria).

## What

- Маршрути `GET` і `POST /api/apply/unlock`.
- Залежність `require_human` в `apply_guard.py`: 403 `apply.human_only`, `apply.pin_required`, `apply.pin_not_set`.
- Дозвіл на 15 хв окремо для акаунту, за зразком `grant_unlock` та `owner_unlocked`.
- Порожні маршрутизатори `routes_apply*.py`, зареєстровані в `main.py`. Наступні задачі `main.py` не змінюють.

Файли:

- `backend/accounts/auth.py`
- `backend/accounts/context.py`
- `backend/main.py`
- `backend/api/apply_guard.py`
- `backend/api/routes_apply_unlock.py`
- `backend/api/routes_apply.py`
- `backend/api/routes_apply_sending.py`
- `backend/api/routes_apply_settings.py`
- `backend/tests/test_apply_unlock.py`

## Definition of Done

- [ ] Тест для кожного способу запиту: cookie, `X-API-Key`, `X-Account-Token`, MCP, без жодних даних.
- [ ] Тест доводить, що PIN власника інсталяції не відкриває дії іншого акаунту.
- [ ] `test_mt_*` і `test_qa_f3_auth.py` проходять без змін.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Без пароля інсталяції middleware пропускає запит без ключа й cookie. Тому дозвіл має вимагати дійсний cookie `jn_account`, а не лише відсутність ключа.
- Не використовувати `owner_unlocked_until` як цей дозвіл: `verify-owner-pin` видає його, навіть коли власник не має PIN.
- Спільні файли: T10 (`apply_guard.py`); T27 (`routes_apply.py`); T28 (`routes_apply.py`); T29 (`routes_apply_sending.py`); T30 (`routes_apply_settings.py`). `implement` виконує ці задачі по черзі.
