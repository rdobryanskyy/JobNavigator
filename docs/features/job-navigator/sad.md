---
status: Draft
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
target_surfaces: [backend-service, web-frontend, worker]
---

# Software Architecture Document — job-navigator

<!-- 12 Arc42 sections. Empty section → <!-- N/A: <one-line reason> -->. -->
<!-- C4 Context (L1) is inline in §3. C4 Container (L2) is inline in §5. -->
<!-- Numbers in §10 come VERBATIM from spec.md §6 NFR. Do not invent or round numbers. -->

## 1. Introduction and goals

**Intent.** Система агрегує IT-вакансії з 25+ німецьких job-бордів в єдиний dashboard, генерує адаптовані CV та супровідні листи (німецькою та англійською), і забезпечує людське схвалення перед кожною подачею заявки. Це форк та розширення open-source платформи JobNavigator v3.1 (Python/FastAPI + React), розрахований на одного Job Seeker.

**Top-3 quality goals (1-liners; full scenarios in §10):**

1. **Factual accuracy** — 100% фактів у Tailored CV мають джерело в Master CV
2. **Search latency** — пошук вакансій з кешу ≤ 5000 ms p95; генерація CV ≤ 60 s (хмарний) / ≤ 120 s (локальний) p95
3. **Adapter reliability** — ≥ 95% адаптерів працюють без помилок протягом тижня

**Stakeholders.**

| Role | Interest | Sign-off? |
|---|---|---|
| Job Seeker | Єдиний користувач. Шукає IT-вакансії, переглядає та схвалює заявки, підтримує Master CV | No |
| Tech Lead | Затвердження SAD | Yes |

## 2. Constraints

**Technical.**
- Python 3.12, FastAPI (upstream JobNavigator v3.1)
- SQLAlchemy ORM
- PostgreSQL 16
- React 18, Vite (frontend)
- Playwright (browser automation for scraping)
- Docker Compose (local deployment)
- LM Studio / Ollama (локальні LLM) + Claude / ChatGPT / Gemini (хмарні AI)

**Organisational.**
- Team: one developer (Job Seeker)
- Deadline: MVP ASAP — IT-ринок має цикли найму 2–4 тижні
- Effort: без обмежень по годинах, але мінімізувати час до першої робочої версії

**Conventions.**
- Upstream JobNavigator v3.1 conventions (аудит під час Stage 0)
- Adapter contract: `search` / `fetch_details` / `health_check` / `normalize`
- Master CV є read-only для всіх автоматизованих процесів (spec AC-06)

**Regulatory / external.**
- Data classification: confidential (PII — ім'я, адреса, телефон, досвід)
- Персональні дані залишаються локально (localhost only, spec §6.1)
- API keys в змінних середовища, `.env` не потрапляє в git
- German DIN 5008 формат для Lebenslauf (spec §8 OQ, default: так)

## 3. Context and scope

Job Seeker — IT-фахівець рівня Technical Lead / Solution Architect, який шукає роботу в Німеччині. Система збирає вакансії з 25+ німецьких job-бордів через адаптери, оцінює їх за допомогою AI, генерує адаптовані CV та супровідні листи, і контролює заявки через обов'язкове людське схвалення.

<!-- brownfield: N/A — greenfield repo -->

**External systems (in / out):**

| Actor / system | Type | Interaction |
|---|---|---|
| Job Seeker | Person | Шукає вакансії, переглядає та схвалює заявки, підтримує Master CV |
| German Job Boards (25+) | System (external) | HTTP/HTML scraping або API — система збирає вакансії |
| Cloud AI Provider | System (external) | HTTPS API — скоринг вакансій та класифікація |
| Local AI Provider | System (external) | HTTP API — генерація CV, Cover Letter, скоринг (fallback) |

**C4 Context (L1):**

```mermaid
C4Context
    title job-navigator — System Context

    Person(jobseeker, "Job Seeker", "IT-фахівець, шукає роботу в Німеччині")

    System(jobnavigator, "JobNavigator DE", "Агрегує вакансії, оцінює AI, генерує документи, контролює заявки")

    System_Ext(jobboards, "German Job Boards (25+)", "Arbeitsagentur, Indeed, StepStone, Jobware та інші")
    System_Ext(cloudai, "Cloud AI Provider", "Claude, ChatGPT, Gemini — скоринг та класифікація")
    System_Ext(localai, "Local AI Provider", "LM Studio, Ollama — генерація CV та Cover Letter")

    Rel(jobseeker, jobnavigator, "Шукає вакансії, схвалює заявки", "HTTPS localhost")
    Rel(jobnavigator, jobboards, "Збирає вакансії", "HTTP/HTML")
    Rel(jobnavigator, cloudai, "Скоринг та класифікація", "HTTPS API")
    Rel(jobnavigator, localai, "Генерація CV та Cover Letter", "HTTP API")
```

## 4. Solution strategy

**Top strategic choices (the seeds for ADRs):**

1. **Three target surfaces: backend-service + web-frontend + worker** — система складається з REST API (FastAPI), SPA dashboard (React 18 + Vite) і фонового worker (APScheduler). Worker відокремлений від API, щоб scraping та AI-скоринг не впливали на доступність dashboard. → ADR-0001

2. **SPA для web-frontend** — зберігаємо upstream React SPA. Для localhost-інструменту одного користувача SEO та початковий час завантаження не є критичними. SPA дає плавний app-like досвід. → ADR-0002

3. **Fork-and-extend upstream JobNavigator v3.1** — використовуємо upstream як фундамент. Не будуємо з нуля. Upstream вже має dashboard, PostgreSQL storage, AI scoring, CV tailoring та application tracking. Ризик: Stage 0 аудит може показати, що upstream не працює як заявлено. → ADR-0003

4. **Гібридний AI: хмарний скоринг + локальна генерація** — Cloud AI (Claude/ChatGPT/Gemini) обробляє скоринг та класифікацію вакансій (отримує тільки текст вакансії + ключові слова навичок, без PII). Local AI (LM Studio/Ollama) генерує CV та Cover Letter (отримує Master CV, PII залишається локально). Бюджет хмарного AI: ≤ $50/місяць. → ADR-0004

5. **Per-board адаптери з єдиним контрактом** — кожен job board має власний адаптер з контрактом `search` / `fetch_details` / `health_check` / `normalize`. Новий борд = новий адаптер без змін у core. Rate limits, error handling та health status — per-adapter. → ADR-0005

## 5. Building block view

## 6. Runtime view

## 7. Deployment view

## 8. Crosscutting concepts

## 9. Architecture decisions

## 10. Quality requirements

## 11. Risks and technical debt

## 12. Glossary
