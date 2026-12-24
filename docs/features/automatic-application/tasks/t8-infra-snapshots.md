---
id: T8
title: "Створювати, перевіряти та видаляти незмінні копії"
layer: "infra"
deps: ["T7"]
acs: ["AC-03", "AC-05", "AC-20", "AC-31"]
files_hint: ["backend/apply/snapshots.py", "backend/tests/test_apply_snapshots.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T8 — Створювати, перевіряти та видаляти незмінні копії

## Why

Джерела: [ADR-0003](../adr/0003-freeze-approved-content-as-hashed-snapshot-in-database.md); [data-model.md](../data-model.md) Data rules (видалення копій, старі копії).
Критерії: [AC-03, AC-05, AC-20, AC-31](../spec.md#5-acceptance-criteria).

## What

- Створити PDF один раз і зберегти байти, відповіді, згоди, факти, текст вакансії та форми.
- SHA-256 охоплює всі колонки вмісту, зокрема `form_url`.
- Нова версія видаляє попередні версії без Submission.
- Видалення копій за AC-31 — одна транзакція, п'ять кроків із data-model.

Файли:

- `backend/apply/snapshots.py`
- `backend/tests/test_apply_snapshots.py`

## Definition of Done

- [ ] Тест змінює кожне поле вмісту окремо і бачить новий хеш.
- [ ] Тест видалення перевіряє пакет, усі Submission, Tailored CV і Cover Letter; Master CV лишається.
- [ ] Тест доводить, що код не робить UPDATE копії.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Використати `_render_html` і `_render_pdf` з наявних маршрутів, але не `_rewrite_urls_with_tracers`: SAD §8 забороняє tracer links.
- Колонтитул Tailored CV теж може містити tracer або службовий текст; перевірити `_resume_footer_text`.
