---
id: T13
title: "Визначати Employer Form і надійні джерела"
layer: "app"
deps: ["T1", "T4"]
acs: ["AC-11", "AC-13", "AC-19", "AC-35", "AC-36", "AC-37"]
files_hint: ["backend/apply/sources.py", "backend/scraper/_shared/link_kinds.py", "backend/tests/test_apply_sources.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T13 — Визначати Employer Form і надійні джерела

## Why

Джерела: [sad.md](../sad.md) §5 Employer Form supply; [ADR-0006](../adr/0006-require-pin-unlock-for-human-only-commands.md), [ADR-0008](../adr/0008-link-facts-to-sources-and-check-them-in-code.md); [spec.md](../spec.md) AC-35, AC-36, AC-37.
Критерії: [AC-11, AC-13, AC-19, AC-35, AC-36, AC-37](../spec.md#5-acceptance-criteria).

## What

- Визначити форму: кар'єрна сторінка, вставлене посилання або відсутність форми.
- Відхилити посилання на job board і адреси, які не проходять `url_safety.py`.
- Оцінити джерело для Unattended Mode: підтверджена компанія, відомий роботодавець, справжній опис.
- Підтвердження Master CV і компанії через SHA-256 поточного вмісту.
- Додати німецькі job boards до `BOARD_HOSTS`.

Файли:

- `backend/apply/sources.py`
- `backend/scraper/_shared/link_kinds.py`
- `backend/tests/test_apply_sources.py`

## Definition of Done

- [ ] Тест для кожної причини `source_not_trusted` та `employer_unknown`.
- [ ] Тест доводить, що кожен німецький job board із `german_boards.py` має тип `board`.
- [ ] `test_link_kinds.py` проходить.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- `BOARD_HOSTS` впливає на `link_kind` наявних вакансій. Перерахунок старих записів належить до `/sdd:fix`, а не до цієї задачі.
- Не звертатися до `karrieresprung.de/jobs/*/apply`: `robots.txt` це забороняє.
