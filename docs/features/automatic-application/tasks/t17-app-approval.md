---
id: T17
title: "Перевіряти Approval і ставити Submission у чергу"
layer: "app"
deps: ["T8", "T12", "T13", "T14"]
acs: ["AC-02", "AC-03", "AC-04", "AC-05", "AC-06", "AC-17", "AC-18", "AC-23"]
files_hint: ["backend/apply/approval.py", "backend/tests/test_apply_approval.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T17 — Перевіряти Approval і ставити Submission у чергу

## Why

Джерела: [sad.md](../sad.md) §6 Critical flow 1, Flow 10, Flow 12; [openapi.yaml](../contracts/openapi.yaml) `approveApplication`.
Критерії: [AC-02, AC-03, AC-04, AC-05, AC-06, AC-17, AC-18, AC-23](../spec.md#5-acceptance-criteria).

## What

- Перевірки: повнота, джерела, SHA-256 копії, поточний роботодавець, Blocklist, та сама посада, стан вакансії.
- Підтвердження іншої компанії або посади разом із Submission в одній транзакції.
- Одна функція перевірок для Approval і для Unattended Mode (T24).

Файли:

- `backend/apply/approval.py`
- `backend/tests/test_apply_approval.py`

## Definition of Done

- [ ] Для кожного коду 409 і 422 `approveApplication` є тест.
- [ ] Тест доводить, що невдача в транзакції не лишає підтвердження без Submission.
- [ ] Тест доводить, що дві однакові заявки на Approval дають одну Submission.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Стан вакансії перевіряє наявний `still_open.py`; `unknown` не означає `closed`.
