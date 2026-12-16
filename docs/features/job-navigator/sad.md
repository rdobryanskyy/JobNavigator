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

Система використовує **шарову архітектуру** (layered), бо upstream JobNavigator v3.1 вже слідує цьому стилю, і fork-and-extend (ADR-0003) означає збереження upstream-конвенцій.

**Internal decomposition:**

```
backend/
├── sources/              # Job Source Adapters (ADR-0005)
│   ├── registry/         # Source Registry — config, enable/disable, health
│   ├── arbeitsagentur/   # Adapter per board
│   ├── indeed/
│   ├── stepstone/
│   └── ...               # 25+ adapters
├── jobs/                 # Job domain — normalization, deduplication, scoring
├── documents/            # CV & Cover Letter — Master CV, Tailored CV, generation
├── applications/         # Application workflow — states, approval (spec AC-03)
├── ai/                   # AI Provider abstraction — cloud + local (ADR-0004)
├── search/               # Search Profile management
└── common/               # Shared utilities

frontend/                 # React 18 SPA (Vite) (ADR-0002)
├── dashboard/            # Job listing + scoring
├── sources/              # Source Registry UI
├── documents/            # CV management UI
├── applications/         # Approval workflow UI
└── shared/               # Shared components
```

Worker та API спілкуються через спільну PostgreSQL базу. Worker читає розклад задач та записує результати scraping/scoring в ті самі таблиці, які API читає для dashboard. Немає окремої черги повідомлень — APScheduler керує розкладом.

**C4 Container (L2):**

```mermaid
C4Container
    title job-navigator — Containers

    Person(jobseeker, "Job Seeker")

    Container_Boundary(app, "JobNavigator DE") {
        Container(spa, "Web Dashboard", "React 18, Vite", "Job listing, Source Registry, CV management, Approval workflow")
        Container(api, "Backend API", "Python 3.12, FastAPI", "REST API — jobs, sources, documents, applications")
        Container(worker, "Background Worker", "Python 3.12, APScheduler", "Scheduled scraping, AI scoring queue, deduplication")
    }

    ContainerDb(db, "PostgreSQL", "PostgreSQL 16", "Jobs, Sources, Applications, Master CV, Tailored CVs")

    System_Ext(jobboards, "German Job Boards", "25+ external sources")
    System_Ext(cloudai, "Cloud AI Provider", "Scoring, classification")
    System_Ext(localai, "Local AI Provider", "CV/Cover Letter generation")

    Rel(jobseeker, spa, "Uses", "HTTPS localhost")
    Rel(spa, api, "Calls", "JSON/HTTPS")
    Rel(api, db, "Reads/writes", "SQLAlchemy")
    Rel(api, localai, "Generates documents", "HTTP API")
    Rel(worker, db, "Reads/writes", "SQLAlchemy")
    Rel(worker, jobboards, "Scrapes", "HTTP/HTML")
    Rel(worker, cloudai, "Scores", "HTTPS API")
    Rel(worker, localai, "Scores (fallback)", "HTTP API")
```

## 6. Runtime view

**Critical flow 1: Job scraping, scoring and search**

```mermaid
sequenceDiagram
    participant Worker as Background Worker
    participant Boards as German Job Boards
    participant DB as PostgreSQL
    participant CloudAI as Cloud AI Provider
    actor JobSeeker as Job Seeker
    participant SPA as Web Dashboard
    participant API as Backend API

    Note over Worker,Boards: Async: scheduled scraping
    Worker->>Boards: scrape jobs (per adapter schedule)
    Boards-->>Worker: raw job listings
    Worker->>Worker: normalize + deduplicate (Content Hash + fuzzy match)
    Worker->>DB: save new/updated jobs
    Worker->>CloudAI: score job (job text + skills)
    CloudAI-->>Worker: relevance score + explanation
    Worker->>DB: save score

    Note over JobSeeker,API: Sync: dashboard search
    JobSeeker->>SPA: open dashboard, set search filters
    SPA->>API: search with Search Profile filters
    API->>DB: query scored jobs with filters
    DB-->>API: filtered + scored jobs
    API-->>SPA: sorted job list with scores
    SPA-->>JobSeeker: show scored jobs with explanations
```

**Critical flow 2: CV generation, fact verification and approval**

```mermaid
sequenceDiagram
    actor JobSeeker as Job Seeker
    participant SPA as Web Dashboard
    participant API as Backend API
    participant DB as PostgreSQL
    participant LocalAI as Local AI Provider

    JobSeeker->>SPA: select job, request document generation
    SPA->>API: generate documents for job
    API->>DB: check Master CV exists
    DB-->>API: Master CV data

    alt Master CV is missing
        API-->>SPA: error — upload Master CV first
        SPA-->>JobSeeker: show error message
    else Master CV exists
        API->>API: detect job language (DE/EN)
        API->>LocalAI: generate Tailored CV + Cover Letter
        LocalAI-->>API: generated documents
        API->>API: verify facts vs Master CV (each fact must have a source)
        API->>DB: save Application (status: Documents Ready)
        API-->>SPA: documents ready for review
        SPA-->>JobSeeker: show documents with fact sources

        JobSeeker->>SPA: review and approve
        SPA->>API: approve Application
        API->>DB: update status to Approved
        API-->>SPA: confirmation
        SPA-->>JobSeeker: Application approved
    end
```

**Flow 3: Source management**

```mermaid
sequenceDiagram
    actor User as Job Seeker
    participant UI as Web Dashboard
    participant Service as Backend API
    participant Store as PostgreSQL

    Note over User,Store: Precondition: Job Seeker opens Source Registry

    User->>UI: open Source Registry
    UI->>Service: get all sources
    Service->>Store: query sources with health status
    Store-->>Service: source list
    Service-->>UI: source list with health status
    UI-->>User: show Source Registry with current statuses

    User->>UI: add, edit, enable, or disable a source
    UI->>Service: save source config

    alt config is invalid (empty URL or unsupported adapter type)
        Service-->>UI: validation error — field names and reasons
        UI-->>User: show what to fix; block save (AC-04)
    else config is valid
        Service->>Store: persist source config
        Note over Service,Store: persists Job Source
        Store-->>Service: saved
        Service-->>UI: updated source
        UI-->>User: show updated Source Registry (AC-13)
    end

    Note over User,Store: Postcondition: Source Registry shows the current state of all sources
```

**Flow 4: Two-stage deduplication**

```mermaid
sequenceDiagram
    participant Worker as Background Worker
    participant Store as PostgreSQL

    Note over Worker,Store: Async: triggered by scraping schedule
    Note over Worker,Store: Precondition: Worker has a raw job listing from a Job Source adapter

    Worker->>Worker: normalize raw job listing
    Worker->>Worker: compute Content Hash (SHA of normalized job text)
    Worker->>Store: check by Content Hash (idempotency key)

    alt exact Content Hash match
        Store-->>Worker: existing Job record
        Worker->>Store: add source to existing Job sources list
        Note over Worker,Store: persists Job (updated sources)
    else no exact match — stage 2
        Worker->>Store: query candidates by normalized company name and title
        Store-->>Worker: candidate Jobs

        alt fuzzy match found (similarity >= 80%)
            Worker->>Store: add source to matched Job
            Note over Worker,Store: persists Job (merged)
        else no match
            Worker->>Store: save new Job
            Note over Worker,Store: persists Job (new record)
        end
    end

    Note over Worker,Store: Retry: 3 attempts with exponential backoff on Store error
    Note over Worker,Store: Dead-letter: after 3 failures, log job as unprocessed for manual review (AC-09)
```

**Flow 5: Adapter health monitoring**

```mermaid
sequenceDiagram
    actor User as Job Seeker
    participant UI as Web Dashboard
    participant Service as Backend API
    participant Store as PostgreSQL

    Note over User,Store: Precondition: Worker scraping runs have recorded adapter results in the Store

    User->>UI: open Source Registry
    UI->>Service: get adapter health status
    Service->>Store: query sources with last run result, success rate, and last error
    Store-->>Service: source health records
    Service->>Service: classify status per adapter (working / error / rate-limited)
    Service-->>UI: source list with status, last success time, and error description
    UI-->>User: show adapter health per source (AC-12)

    Note over User,Store: Postcondition: Job Seeker sees each adapter status, the time of its last successful run, and the error description when it failed
```

**Flow 6: Master CV maintenance**

```mermaid
sequenceDiagram
    actor User as Job Seeker
    participant UI as Web Dashboard
    participant Service as Backend API
    participant Store as PostgreSQL

    Note over User,Store: Precondition: Job Seeker opens the Master CV section

    User->>UI: open Master CV section
    UI->>Service: get current Master CV
    Service->>Store: query Master CV (latest version)
    Store-->>Service: Master CV data
    Service-->>UI: Master CV content
    UI-->>User: show current Master CV

    User->>UI: upload new file or edit content
    UI->>Service: save Master CV

    alt content is empty or file format is unsupported
        Service-->>UI: validation error
        UI-->>User: show what to fix; block save
    else content is valid
        Service->>Store: save new Master CV version
        Note over Service,Store: persists Master CV (new version)
        Store-->>Service: saved
        Service-->>UI: confirmation
        UI-->>User: show confirmation (AC-14)
    end

    Note over User,Store: Postcondition: Master CV is updated; all future document generation uses the new version
    Note over Service,Store: AC-06: Master CV is read-only for all automated processes. The service layer enforces this — AI code paths receive a read-only handle. No separate runtime flow is needed.
```

**Flow 7: Application tracking and duplicate guard**

```mermaid
sequenceDiagram
    actor User as Job Seeker
    participant UI as Web Dashboard
    participant Service as Backend API
    participant Store as PostgreSQL

    Note over User,Store: Precondition: Job Seeker opens the Applications section

    User->>UI: open Applications section
    UI->>Service: get all applications
    Service->>Store: query applications with job info, status, and submission date
    Store-->>Service: application list
    Service-->>UI: application list sorted by status and date
    UI-->>User: show application history with statuses (US-07)

    User->>UI: request new Application for a job
    UI->>Service: create Application for job
    Service->>Store: query existing Application for this job

    alt Applied Application already exists for this job
        Store-->>Service: existing Applied Application with submission date
        Service-->>UI: conflict — Application ID and submission date
        UI-->>User: show existing Applied Application; block creation (AC-08)
    else no Applied Application for this job
        Store-->>Service: no conflict
        Service->>Store: create Application (status: Draft)
        Note over Service,Store: persists Application (Draft)
        Store-->>Service: new Application
        Service-->>UI: Application created
        UI-->>User: show new Application in Draft state
    end

    Note over User,Store: Postcondition: application history is current; no duplicate Applied Applications exist for the same job
```

**Flow 8: Job listing — AI Provider unavailable**

```mermaid
sequenceDiagram
    participant Worker as Background Worker
    participant AIProvider as AI Provider
    participant Store as PostgreSQL
    actor User as Job Seeker
    participant UI as Web Dashboard
    participant Service as Backend API

    Note over Worker,AIProvider: Async background: Worker tries to score scraped jobs

    Worker->>AIProvider: score job (job text and skills)
    AIProvider-->>Worker: error (timeout or connection failure)
    Note over Worker,AIProvider: Retry: 3 attempts with exponential backoff
    Worker->>Store: save scoring_status = unavailable for affected jobs
    Note over Worker,Store: persists Job (scoring status)

    Note over User,Service: Sync: Job Seeker opens job list

    User->>UI: open job list
    UI->>Service: get jobs with Search Profile filters
    Service->>Store: query jobs (some with scores, some without)
    Store-->>Service: job list with scoring_status per job
    Service-->>UI: job list; flag AI scoring as temporarily unavailable
    UI-->>User: show jobs without AI scores; notify that AI scoring is temporarily unavailable (AC-11)

    Note over User,Store: Postcondition: Job Seeker can browse jobs; unscored jobs show no score until AI Provider recovers
```

**Flow 9: Document generation — stale job warning**

```mermaid
sequenceDiagram
    actor User as Job Seeker
    participant UI as Web Dashboard
    participant Service as Backend API
    participant Store as PostgreSQL

    Note over User,Store: Precondition: Job Seeker selects a job for document generation

    User->>UI: select job, request document generation
    UI->>Service: generate documents for job
    Service->>Store: query job with last_updated_from_source timestamp
    Store-->>Service: job data with last_updated_from_source

    alt job not updated from source for more than 7 days
        Service-->>UI: staleness warning — days since last update and source URL
        UI-->>User: warn that job may be outdated; suggest checking source; offer to proceed or cancel (AC-10)

        alt User cancels
            User->>UI: cancel
            UI-->>User: return to job list
        else User proceeds
            User->>UI: confirm and proceed
            UI->>Service: generate documents (confirmed stale)
            Note over Service,Store: continues as in Flow 2 (CV generation and approval)
        end
    else job updated within 7 days
        Service-->>UI: job is current; proceed to generation
        Note over Service,Store: continues as in Flow 2 (CV generation and approval)
    end

    Note over User,Store: Postcondition: Job Seeker either acknowledged the staleness warning or is working with a current job
```

**Flagged items (for design and data-model):**

- Flow 4 needs a `last_processed_hash` column per Job Source to support idempotency across scraping runs. Flag for `data-model`.
- Flow 8 needs a `scoring_status` column on the Job entity. Flag for `data-model`.
- Flow 9 needs a `last_updated_from_source` timestamp column on the Job entity. Flag for `data-model`.
- AC-07 (US-06) — Browser Autofill (Chrome Extension) is not in MVP scope (spec §3). The five-state machine (ADR-0008) enforces the Approved guard as a structural invariant. No runtime flow for MVP.

## 7. Deployment view

Система працює локально на macOS через Docker Compose. Чотири контейнери: Backend API (FastAPI), Background Worker (APScheduler + Playwright), Web Dashboard (React SPA через nginx), PostgreSQL. LM Studio працює на хост-машині macOS, доступний через `host.docker.internal`. Один користувач, горизонтальне масштабування не потрібне.

**Monitoring:**
- Adapter health dashboard — статус кожного адаптера: працює / помилка / обмежений (spec AC-12)
- API response time logging — p95 latency per endpoint
- Cloud AI budget tracking — поточні витрати vs ліміт $50/місяць
- Worker scraping queue lag — затримка між запланованим та фактичним запуском

**Scaling thresholds:**
- PostgreSQL комфортно для ≤ 100 000 вакансій (роки даних для одного користувача)
- Якщо кількість вакансій перевищить 500 000, розглянути партиціонування за датою

## 8. Crosscutting concepts

| Concept | Convention | Where defined |
|---|---|---|
| Logging | Structured Python logging, fields `module=<name>`, level INFO/ERROR | Upstream conventions |
| Authentication | None — один користувач, доступ тільки через localhost | spec §3 Non-goals |
| Error handling | Python exceptions → FastAPI `HTTPException` → JSON error responses | Upstream conventions |
| ID strategy | Auto-increment integer IDs (PostgreSQL SERIAL) | Upstream conventions |
| Internationalization | Двомовні документи (DE/EN для CV/Cover Letter); UI англійською | spec AC-02 |
| Observability | Health check endpoint + adapter status dashboard | spec AC-12 |
| Rate limiting | Per-adapter rate limits з exponential backoff | spec §6.1 |
| Data boundary | Cloud AI отримує тільки тексти вакансій + ключові слова навичок; Master CV залишається локально | ADR-0004, spec §6.1 |

## 9. Architecture decisions

| # | Title | Status | Section |
|---|---|---|---|
| 0001 | Select backend-service, web-frontend and worker as target surfaces | Accepted | §4 |
| 0002 | Keep React SPA for the web-frontend surface | Accepted | §4 |
| 0003 | Fork and extend JobNavigator v3.1 | Accepted | §4 |
| 0004 | Use hybrid AI with cloud scoring and local generation | Accepted | §4 |
| 0005 | Use per-board adapters with uniform contract | Accepted | §4 |
| 0006 | Use two-stage deduplication with Content Hash and fuzzy match | Accepted | §10 |
| 0007 | Verify Tailored CV facts with automated source tracing | Accepted | §10 |
| 0008 | Use a five-state machine for Application lifecycle | Accepted | §11 |
| 0009 | Generate bilingual documents with auto-language-detection | Accepted | §11 |
| 0010 | Enforce Master CV read-only for automated processes | Accepted | §11 |

The ADR files are in `docs/features/job-navigator/adr/NNNN-<title>.md`.

## 10. Quality requirements

**QG-1. Factual accuracy**
- **When:** AI генерує Tailored CV для вакансії
- **Then:** 100% фактів мають джерело в Master CV (spec §6 NFR verbatim)
- **How verify:** автоматична звірка (кожен факт у Tailored CV зв'язаний з секцією Master CV) + людська перевірка під час Approval. Факти без джерела позначаються. → ADR-0007

**QG-2. Search latency**
- **When:** Job Seeker шукає з фільтрами Search Profile
- **Then:** p95 ≤ 5000 ms (пошук з кешу); генерація CV p95 ≤ 60 s (хмарний) / ≤ 120 s (локальний); AI-скоринг p95 ≤ 10 s (хмарний) / ≤ 30 s (локальний) (spec §6 NFR verbatim)
- **How verify:** логування часу відповіді per endpoint, load test на локальному інстансі

**QG-3. Adapter reliability**
- **When:** адаптери працюють за розкладом протягом тижня
- **Then:** ≥ 95% адаптерів працюють без помилок. Якщо адаптер падає нижче 95%, Source Registry показує попередження (spec §6 NFR verbatim)
- **How verify:** health check dashboard, тижнева метрика success-rate per adapter, alerting на послідовні помилки

**QG-4. Deduplication accuracy**
- **When:** система отримує вакансію з нового Job Source
- **Then:** ≥ 90% дублікатів розпізнано (spec §6 NFR verbatim). Два етапи: (1) точний збіг за Content Hash; (2) нечіткий збіг за нормалізованою назвою компанії та назвою посади (≥80% подібності) (spec AC-09 verbatim)
- **How verify:** ручна перевірка вибірки з 100 вакансій. → ADR-0006

## 11. Risks and technical debt

| Risk / debt | Severity | Mitigation | Owner |
|---|---|---|---|
| Upstream fork viability — функції upstream JobNavigator v3.1 можуть не працювати як заявлено | High | Stage 0 аудит перед implementation; fallback: побудувати з нуля з тим самим стеком | Job Seeker |
| Job board anti-scraping — CAPTCHA, IP-бан, rate limiting на зовнішніх сайтах | High | Per-adapter rate limits, exponential backoff, health reporting; ніколи не обходити захист | Job Seeker |
| Cloud AI budget overrun — витрати > $50/місяць | Medium | Моніторинг витрат, local AI fallback для скорингу, batch scoring | Job Seeker |
| AI hallucination у Tailored CV — AI додає факти, яких немає в Master CV | Medium | Автоматична звірка фактів (ADR-0007) + обов'язкове людське Approval | Job Seeker |
| Upstream breaking changes — зміни в upstream ламають наші розширення | Medium | Зафіксувати версію upstream, selective cherry-pick, integration tests | Job Seeker |
| Local LLM quality — локальні моделі можуть не генерувати достатньо якісні CV/Cover Letter | Medium | Тестування різних моделей під час Stage 0; fallback: cloud AI для генерації (з розширенням data boundary) | Job Seeker |
| Open architectural decision: які функції upstream реально працюють? | Open question | Resolve before sdd:implement (Stage 0 audit); default: всі заявлені функції працюють | Job Seeker |
| Open architectural decision: які локальні LLM використовувати? | Open question | Resolve before sdd:implement; default: визначити під час Stage 0 тестування | Job Seeker |

**Accepted debt (acceptable in v1, plan to fix later):**
- Немає багатокористувацької підтримки (spec §3 — by design, персональний інструмент)
- Немає автоматичної подачі заявок (spec §3 — by design, людське схвалення обов'язкове)
- Browser Autofill (Chrome Extension) не в MVP (spec §3 — потребує окремого релізного циклу)
- Немає event-schema versioning (Worker та API використовують спільну БД, немає формального контракту між ними)

## 12. Glossary

| Term | Meaning |
|---|---|
| Job Seeker | Єдиний користувач системи. IT-фахівець рівня Technical Lead / Solution Architect, який шукає роботу в Німеччині |
| Job Source | Зовнішня платформа з вакансіями (job board або агрегатор). Приклади: Arbeitsagentur, Indeed, StepStone |
| Job Source Adapter | Модуль коду, який збирає або запитує вакансії з одного Job Source. Єдиний контракт: search / fetch_details / health_check / normalize |
| Source Registry | Сховище конфігурації всіх Job Source: URL, тип адаптера, розклад, статус |
| Job | Нормалізована вакансія з будь-якого джерела. Єдина структура незалежно від джерела |
| Search Profile | Структурований набір фільтрів пошуку: назви посад, навички, географія, зарплата, мова, рівень |
| Master CV | Канонічний резюме-документ, який підтримує тільки Job Seeker. AI ніколи не редагує Master CV (ADR-0010) |
| Tailored CV | Копія Master CV, адаптована AI для конкретної вакансії. Зберігає джерело кожного факту (ADR-0007) |
| Cover Letter | Супровідний лист (Anschreiben), згенерований AI для конкретної вакансії |
| Application | Пакет документів (Tailored CV + Cover Letter + відповіді на питання), підготовлений для однієї вакансії. Стани: Draft → Documents Ready → Approved → Applied + Withdrawn (ADR-0008) |
| Approval | Людська перевірка Application перед подачею. Автоматичне відправлення вимкнене |
| Content Hash | SHA-хеш тексту вакансії для визначення дублікатів та відстеження змін (ADR-0006) |
| AI Provider | Сервіс для обробки тексту: хмарний (Claude, ChatGPT, Gemini) для скорингу або локальний (LM Studio, Ollama) для генерації (ADR-0004) |
| Browser Autofill | Chrome-розширення, яке заповнює форми на зовнішніх job-board сайтах даними зі схваленої Application. Не є частиною MVP |
