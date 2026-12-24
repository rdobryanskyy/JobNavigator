---
id: T12
title: "Перевіряти джерело кожного факту кодом"
layer: "app"
deps: ["T3", "T4"]
acs: ["AC-02", "AC-13"]
files_hint: ["backend/apply/facts.py", "backend/tests/test_apply_facts.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T12 — Перевіряти джерело кожного факту кодом

## Why

Джерела: [ADR-0008](../adr/0008-link-facts-to-sources-and-check-them-in-code.md); [spec.md](../spec.md) AC-02; [sad.md](../sad.md) §10 QG-1.
Критерії: [AC-02, AC-13](../spec.md#5-acceptance-criteria).

## What

- Порівняти числа, дати, компанії, посади й інструменти в тексті з Master CV та Verified Answer.
- Повернути список `Fact` з `source` і `source_ref`; факт без джерела має `source = null`.
- Посилання моделі є підказкою: рішення приймає код.

Файли:

- `backend/apply/facts.py`
- `backend/tests/test_apply_facts.py`

## Definition of Done

- [ ] Табличні тести для кожного типу вигаданого факту німецькою та англійською.
- [ ] Тест на хибне посилання моделі.
- [ ] Тест доводить, що результат однаковий після повтору.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Хибне спрацювання дозволене, пропущений факт — ні (ADR-0008).
- Уточнення під час реалізації (2026-12-23): перевірка — закрита граматика, а не порівняння слів. Джерело має тільки повне речення з Master CV чи підтвердженого факту або фіксована форма з полів CV. Вільне перефразування потребує одного підтвердження. Це звужує `dod` у `tasks.json`; рішення треба внести в ADR-0008 після згоди Job Seeker.
