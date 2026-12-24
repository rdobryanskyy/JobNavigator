---
id: T3
title: "Описати стани, причини, структури даних та умови Unattended Mode"
layer: "domain"
deps: []
acs: ["AC-05", "AC-07", "AC-12", "AC-13", "AC-14", "AC-16", "AC-25", "AC-29"]
files_hint: ["backend/apply/__init__.py", "backend/apply/domain/__init__.py", "backend/apply/domain/states.py", "backend/apply/domain/shapes.py", "backend/apply/domain/timing.py", "backend/apply/domain/conditions.py", "backend/tests/test_apply_domain_states.py", "backend/tests/test_apply_domain_conditions.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T3 — Описати стани, причини, структури даних та умови Unattended Mode

## Why

Джерела: [sad.md](../sad.md) §5 (стани Application і Submission), §8 (час); [openapi.yaml](../contracts/openapi.yaml) `ReasonCode`, `Question`, `Consent`, `Fact`, `OpenItem`.
Критерії: [AC-05, AC-07, AC-12, AC-13, AC-14, AC-16, AC-25, AC-29](../spec.md#5-acceptance-criteria).

## What

- `states.py`: дозволені переходи та коди причин. Таблиця наслідків `submission_finished` з [events.md](../contracts/events.md).
- `shapes.py`: структура форми та елементи JSON. Назви полів — як у контракті (OQ-07: пропозицію контракту прийнято).
- `timing.py`: 72 години Approval, 90 днів відповіді, день `Europe/Berlin`, пауза 2 хв.
- `conditions.py`: умови AC-13, відлік Trial Run, серія з трьох невдач, межі Send Limits. Функції отримують значення, а не сесію бази.

Файли:

- `backend/apply/__init__.py`
- `backend/apply/domain/__init__.py`
- `backend/apply/domain/states.py`
- `backend/apply/domain/shapes.py`
- `backend/apply/domain/timing.py`
- `backend/apply/domain/conditions.py`
- `backend/tests/test_apply_domain_states.py`
- `backend/tests/test_apply_domain_conditions.py`

## Definition of Done

- [ ] Таблиця переходів перевірена повністю, зокрема заборонені переходи.
- [ ] Для кожної умови AC-13 є тест, у якому не виконано тільки її.
- [ ] Тест доводить, що `backend/apply/domain/` не імпортує SQLAlchemy, Playwright і `llm_client`.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Якщо незрозуміло, чи згода обов'язкова, умова не виконана (AC-13).
