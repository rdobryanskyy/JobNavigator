---
id: T11
title: "Заборонити хмарний AI Provider під час підготовки"
layer: "app"
deps: []
acs: ["AC-27"]
files_hint: ["backend/analyzer/llm_client.py", "backend/tests/test_llm_local_only.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "S"
status: "done"
---

# T11 — Заборонити хмарний AI Provider під час підготовки

## Why

Джерела: [ADR-0007](../adr/0007-enforce-local-only-mode-in-shared-llm-client.md); [spec.md](../spec.md) AC-27 і §6.1 Data boundary.
Критерії: [AC-27](../spec.md#5-acceptance-criteria).

## What

- `ContextVar` із режимом local-only за зразком контексту акаунту.
- Перевірка в `_dispatch` і на початку `call_autofill_llm_stream`; резервний провайдер вимкнено.
- Дозволено тільки `lmstudio` та `ollama` з адресою цієї машини або `host.docker.internal`.
- Окремий виняток «локальний AI недоступний», щоб підготовка стала на паузу.

Файли:

- `backend/analyzer/llm_client.py`
- `backend/tests/test_llm_local_only.py`

## Definition of Done

- [ ] Параметризований тест для всіх провайдерів і для обох точок входу.
- [ ] Окремий тест шукає в `backend/` прямі виклики провайдерів в обхід перевірки.
- [ ] Наявні тести `test_llm_*` проходять.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- `ContextVar` не переходить у новий потік сам. Перевірити фонові запуски.
- «Локальна» адреса, яку Job Seeker змінив на адресу в інтернеті, не є локальною.
