---
id: T16
title: "Керувати підготовкою Application від запиту до копії"
layer: "app"
deps: ["T8", "T13", "T14", "T15", "T19"]
acs: ["AC-01", "AC-11", "AC-19", "AC-24", "AC-27", "AC-37", "AC-39"]
files_hint: ["backend/apply/preparation.py", "backend/tests/test_apply_preparation.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T16 — Керувати підготовкою Application від запиту до копії

## Why

Джерела: [sad.md](../sad.md) §6 Critical flow 1, Flow 3; [events.md](../contracts/events.md) `form_read_requested`, `form_read_finished`.
Критерії: [AC-01, AC-11, AC-19, AC-24, AC-27, AC-37, AC-39](../spec.md#5-acceptance-criteria).

## What

- Кроки: пакет, запит на читання форми, документи, відповіді, перевірка фактів, копія.
- Пауза, коли локальний AI недоступний, і продовження після відновлення.
- Handoff із готовими документами: немає форми, форму не прочитано, умови системи не підтверджено.
- Необов'язкові згоди лишаються порожніми.
- Після `content_changed` підготовка починається сама.

Файли:

- `backend/apply/preparation.py`
- `backend/tests/test_apply_preparation.py`

## Definition of Done

- [ ] Для кожної гілки Flow 3 є тест.
- [ ] Тест доводить, що повторний запит не створює другого пакета.
- [ ] Тест доводить, що стара копія не діє для Approval після нової підготовки.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Умови не підтверджено → `handoff` із кодом `channel_unsupported` і зрозумілим `reason_detail`; нового коду в контракті не потрібно.
- OQ-02 не має межі. Рішення цього етапу: не більше ніж 3 автоматичні підготовки на пакет, потім Handoff із `content_changed`. Рахувати скасовані Submission з цим кодом; нової колонки не потрібно.
