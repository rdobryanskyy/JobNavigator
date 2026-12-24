---
id: T10
title: "Закрити обхід PIN через API-ключ і через документи Application"
layer: "ports"
deps: ["T2", "T9"]
acs: ["AC-34"]
files_hint: ["backend/api/routes_accounts.py", "backend/api/routes_resumes.py", "backend/api/routes_cover_letters.py", "backend/api/apply_guard.py", "backend/tests/test_apply_pin_bypass.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "M"
status: "done"
---

# T10 — Закрити обхід PIN через API-ключ і через документи Application

## Why

Джерела: [spec.md](../spec.md) AC-34; [api-sync-report.md](../contracts/api-sync-report.md) OQ-09. Рішення Job Seeker, 2026-12-23: закрити обходи 1 і 3, прийняти 2.
Критерії: [AC-34](../spec.md#5-acceptance-criteria).

## What

- `PATCH /api/accounts/{id}`: поле `pin` приймає тільки запит із dashboard.
- Tailored CV і Cover Letter, на які посилається пакет, потребують PIN для всіх форматів і для JSON.
- Списки показують такий документ без вмісту.

Файли:

- `backend/api/routes_accounts.py`
- `backend/api/routes_resumes.py`
- `backend/api/routes_cover_letters.py`
- `backend/api/apply_guard.py`
- `backend/tests/test_apply_pin_bypass.py`

## Definition of Done

- [ ] Тест для кожного маршруту, який повертає вміст документа.
- [ ] Тест доводить, що власник і далі може скинути PIN іншого акаунту.
- [ ] Наявні тести документів і акаунтів проходять.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- OQ-09 називає тільки `/pdf`. Той самий вміст віддають `/{id}`, `/{id}/preview` і `/{id}/docx`, а також MCP.
- Залишковий ризик: людина в локальній мережі може встановити перший PIN у браузері, доки Job Seeker не встановив свій.
- Спільні файли: T9 (`apply_guard.py`). `implement` виконує ці задачі по черзі.
