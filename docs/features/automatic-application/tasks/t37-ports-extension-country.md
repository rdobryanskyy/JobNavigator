---
id: T37
title: "Зробити заповнення форм у розширенні точним для країни й варіанта"
layer: "ports"
deps: []
acs: ["AC-09", "AC-32"]
files_hint: ["backend/autofill_schema.py", "extension/lib/autofill_match.js", "extension/content_autofill_fill.js", "backend/tests/test_autofill_schema.py", "frontend/src/__tests__/autofillMatch.test.js"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "S"
status: "done"
---

# T37 — Зробити заповнення форм у розширенні точним для країни й варіанта

## Why

Джерела: [ADR-0004](../adr/0004-store-verified-answers-in-dedicated-tables.md) (Neutral); [spec.md](../spec.md) §1 (факти про поточний стан), AC-09, AC-32.
Критерії: [AC-09, AC-32](../spec.md#5-acceptance-criteria).

## What

- Поля дозволу на роботу та візової підтримки — тільки коли питання називає США.
- Варіант відповіді — за точним збігом, а не за частиною слова.

Файли:

- `backend/autofill_schema.py`
- `extension/lib/autofill_match.js`
- `extension/content_autofill_fill.js`
- `backend/tests/test_autofill_schema.py`
- `frontend/src/__tests__/autofillMatch.test.js`

## Definition of Done

- [ ] Тести для США, Німеччини та питання без країни.
- [ ] Наявні відповіді для США працюють, коли питання називає США.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Розширення не відправляє Application (SAD §4). Ця задача не залежить від решти.
- `autofill_match.js` прибирає всі символи поза `a-z0-9`, тому німецькі назви втрачають умлаути.
