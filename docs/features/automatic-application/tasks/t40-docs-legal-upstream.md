---
id: T40
title: "Узгодити правові та проєктні документи з рішеннями"
layer: "docs"
deps: []
acs: ["AC-28", "AC-33", "AC-34", "AC-39"]
files_hint: ["LEGAL_DISCLAIMER.md", "docs/GETTING-STARTED.md", "docs/features/job-navigator/spec.md", "docs/features/automatic-application/sad.md", "docs/features/automatic-application/adr/0006-require-pin-unlock-for-human-only-commands.md", "docs/features/automatic-application/contracts/openapi.yaml", "docs/features/automatic-application/contracts/api-sync-report.md"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "S"
status: "todo"
---

# T40 — Узгодити правові та проєктні документи з рішеннями

## Why

Джерела: [spec.md](../spec.md) §8; [sad.md](../sad.md) §11; [api-sync-report.md](../contracts/api-sync-report.md) Open questions.
Критерії: [AC-28, AC-33, AC-34, AC-39](../spec.md#5-acceptance-criteria).

## What

- `LEGAL_DISCLAIMER.md` §5: умови, за яких подача без перевірки людиною дозволена.
- job-navigator: п'ять правил, які замінює spec §1.
- ADR-0006: перегляд Blocklist і значення `hidden` (OQ-01), прийнятий ризик із PIN власника (OQ-09).
- Таблиці покриття в SAD §6 і звіті API: AC-33–AC-40; прибрати `x-unresolved` для OQ-03 та OQ-04.
- Записати рішення для OQ-02, OQ-06, OQ-07, OQ-08.
- `GETTING-STARTED.md`: PIN, підтвердження Master CV, контейнер `submitter`.

Файли:

- `LEGAL_DISCLAIMER.md`
- `docs/GETTING-STARTED.md`
- `docs/features/job-navigator/spec.md`
- `docs/features/automatic-application/sad.md`
- `docs/features/automatic-application/adr/0006-require-pin-unlock-for-human-only-commands.md`
- `docs/features/automatic-application/contracts/openapi.yaml`
- `docs/features/automatic-application/contracts/api-sync-report.md`

## Definition of Done

- [ ] Перевірки з `dod` у `tasks.json` проходять.
- [ ] Job Seeker прочитав і затвердив текст `LEGAL_DISCLAIMER.md`.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Текст `LEGAL_DISCLAIMER.md` змінює тільки Job Seeker або хтось після його згоди. Агент готує чернетку.
- Unattended Mode не випускати до затвердження цього тексту (SAD §11).
