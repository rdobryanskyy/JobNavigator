---
id: T36
title: "Додати вхід до Application з екранів Jobs, Companies і Persona"
layer: "ui"
deps: ["T27", "T30", "T31"]
acs: ["AC-01", "AC-11", "AC-32", "AC-36", "AC-37"]
files_hint: ["frontend/src/screens/JobFeed.jsx", "frontend/src/screens/Companies.jsx", "frontend/src/screens/Persona.jsx", "frontend/src/components/apply/PrepareButton.jsx", "frontend/src/__tests__/applyEntry.test.jsx"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "S"
status: "done"
---

# T36 — Додати вхід до Application з екранів Jobs, Companies і Persona

## Why

Джерела: [sad.md](../sad.md) §5 Employer Form supply; [ADR-0004](../adr/0004-store-verified-answers-in-dedicated-tables.md) (Persona посилається на новий список).
Критерії: [AC-01, AC-11, AC-32, AC-36, AC-37](../spec.md#5-acceptance-criteria).

## What

- Кнопка підготовки у вакансії; для job board — поля «посилання на форму» та «роботодавець».
- Стан підтвердження компанії на екрані Companies.
- Посилання з Persona на Verified Answer.

Файли:

- `frontend/src/screens/JobFeed.jsx`
- `frontend/src/screens/Companies.jsx`
- `frontend/src/screens/Persona.jsx`
- `frontend/src/components/apply/PrepareButton.jsx`
- `frontend/src/__tests__/applyEntry.test.jsx`

## Definition of Done

- [ ] Тест для `apply.form_url_not_allowed` і `apply.master_cv_not_confirmed`.
- [ ] Наявні тести цих екранів проходять.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- `JobFeed.jsx` має понад 2000 рядків: уся логіка — в `PrepareButton.jsx`.
