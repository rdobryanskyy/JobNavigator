---
id: T6
title: "Зберігати налаштування, Verified Answer і Blocklist"
layer: "infra"
deps: ["T1", "T4"]
acs: ["AC-07", "AC-15", "AC-17", "AC-18", "AC-22", "AC-25", "AC-32"]
files_hint: ["backend/apply/repo_settings.py", "backend/tests/test_apply_repo_settings.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T6 — Зберігати налаштування, Verified Answer і Blocklist

## Why

Джерела: [data-model.md](../data-model.md) Aggregate: Verified Answer, Blocklist, Sending control; [sad.md](../sad.md) §8 Authorization.
Критерії: [AC-07, AC-15, AC-17, AC-18, AC-22, AC-25, AC-32](../spec.md#5-acceptance-criteria).

## What

- Читання та запис `apply_settings`, `verified_answers`, `answer_phrasings`, `blocklist_entries`, `company_confirmations`.
- Поточний роботодавець — запис `current_employer`; його відсутність — `no_current_employer_confirmed_at`.
- Код відхиляє другу відповідь того самого типу без країни (`apply.answer_exists`, OQ-08), крім типів `fact` і `other`. Для `language_level` ключем є також мова з формулювання.

Файли:

- `backend/apply/repo_settings.py`
- `backend/tests/test_apply_repo_settings.py`

## Definition of Done

- [ ] Тести CRUD і дублікатів проходять.
- [ ] Кожна функція читання має тест із двома акаунтами: чужий рядок виглядає як відсутній.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- SAD §5 називає один `repo.py`. Два файли зберігають межу 800 рядків і дають T6 та T7 різні смуги.
- SQLite не перевіряє FK, тому каскад у тесті потребує явного видалення.
