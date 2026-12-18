---
status: Draft
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: ["Tech Lead"]
updated_at: "2026-12-17"
feature_size: "M"
target_surfaces: [backend-service, web-frontend]
---

# Software Architecture Document — job-feedback

<!-- 12 Arc42 sections. Empty section = <!-- N/A: <one-line reason> -->. -->
<!-- C4 Context (L1) is inline in §3. C4 Container (L2) is inline in §5. -->
<!-- Numbers in §10 come VERBATIM from spec.md §6 NFR. Do not invent or round numbers. -->

## 1. Introduction and goals

**Intent.** Система збирає зворотний зв'язок Job Seeker на вакансії у вигляді вільного тексту. Вона витягує з нього структуровані Signal за допомогою LLM та зберігає їх у Signal Store. Під час скорингу система штрафує вакансії, які відповідають активним Signal (20 балів за кожен, ліміт 40). Мета — зменшити кількість false-positive вакансій та скоротити час ручного перегляду.

**Top-3 quality goals (1-liners; full scenarios in §10):**

1. Latency: збереження відгуку (без LLM) ≤ 200 ms p95.
2. Throughput: batch re-score ≥ 100 вакансій/сек (арифметичний перерахунок, без LLM).
3. Reliability: graceful degradation при недоступності LLM — відгук зберігається як нотатка.

**Stakeholders.**

| Role | Interest | Sign-off owner? |
|---|---|---|
| Job Seeker | Пише відгуки, підтверджує Signal, керує Signal Store, переглядає фід | No |
| Tech Lead | SAD approval | Yes |

## 2. Constraints

**Technical.**
- Python 3.12, FastAPI 0.136.3
- SQLAlchemy 2.0.36, PostgreSQL 16
- React 18.3.1, Vite 6.0.7, react-router-dom 7.1.1
- LLM: unified client (`llm_client.py`) — LM Studio, Claude, OpenAI, Ollama, OpenRouter
- Docker Compose deployment

**Organisational.**
- Один розробник (Job Seeker = Tech Lead)
- Deadline: немає жорсткого дедлайну

**Conventions.**
- FastAPI router -> service module -> SQLAlchemy model
- AccountScoped mixin для multi-tenancy (account_id FK)
- UUID4 primary keys
- Manual DDL (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ADD COLUMN IF NOT EXISTS`) — Alembic не використовується
- pytest + monkeypatch + SQLite `:memory:` для тестів
- Axios-based API client на фронтенді
- Input validation через `_input.py` str_field guards

**Regulatory / external.**
- N/A — single-user система, немає нового PII, немає регуляторних обмежень.
- Abuse controls зі spec §6.1: rate limit 10 відгуків/хв, ліміт 100 активних Signal на акаунт.

## 3. Context and scope

JobNavigator — платформа пошуку IT-вакансій в Німеччині. Система збирає вакансії з 14+ бордів, оцінює їх за CV та рубрикою через LLM. Feature job-feedback додає механізм зворотного зв'язку: Job Seeker пише, чому вакансія не підходить, система витягує Signal і використовує їх для арифметичної корекції оцінок.

<!-- brownfield: explored via sdd:explorer — Python 3.12 / FastAPI / SQLAlchemy / PostgreSQL 16 / React 18 SPA. No architecture-map.md exists; run /sdd:survey to create one. -->

**External systems (in / out):**

| Actor or system | Type | Interaction |
|---|---|---|
| Job Seeker | Person | Пише відгуки, керує Signal, переглядає фід |
| LLM Provider | System (external) | Витягнення Signal з тексту відгуку |
| PostgreSQL | System (internal) | Зберігання відгуків, Signal, job_signals, оцінок |

**C4 Context (L1):**

```mermaid
C4Context
    title job-feedback — System Context

    Person(jobseeker, "Job Seeker", "Writes feedback, manages signals, reviews feed")
    System(jn, "JobNavigator", "Job search platform with LLM scoring and signal-based penalties")
    System_Ext(llm, "LLM Provider", "Extracts structured signals from feedback text")
    SystemDb(pg, "PostgreSQL 16", "Stores jobs, signals, feedback, scores")

    Rel(jobseeker, jn, "Submits feedback, manages signals", "HTTPS")
    Rel(jn, llm, "Sends extraction prompt", "HTTP/API")
    Rel(jn, pg, "Reads/writes data", "psycopg2")
```

Job Seeker взаємодіє з JobNavigator через браузер (HTTPS). JobNavigator викликає LLM Provider для витягнення Signal з тексту відгуку. Всі дані зберігаються в PostgreSQL 16.

## 4. Solution strategy

**Top strategic choices (the seeds for ADRs):**

1. **Dedicated PostgreSQL tables for signal storage (ADR-0001)** — Signal зберігається як окрема сутність з власним lifecycle (CRUD, toggle, dedup). Таблиці: `signals`, `job_feedback`, `job_signals`. JSON на Job не підходить для per-entity CRUD та per-job matching. Це підтримує QG-2 (throughput) та забезпечує ефективний batch re-score через SQL-запити.

2. **Separate LLM call for signal extraction (ADR-0002)** — Витягнення Signal з тексту відгуку відбувається окремим LLM-викликом через існуючий `llm_client.py`. Це дає окремий prompt, окрему latency та незалежність від scorer lifecycle. Підтримує QG-3 (reliability) — при відмові LLM відгук все одно зберігається як нотатка.

3. **Text-based signal matching for batch re-score (ADR-0003)** — Batch re-score визначає відповідність Signal <-> Job через текстове порівняння `normalized_value` з `job.description`. Spec вимагає арифметичний перерахунок без LLM. Підтримує QG-2 (throughput ≥ 100 jobs/sec).

4. **Signal penalty as separate column on Job (ADR-0004)** — Нова колонка `signal_penalty` (Integer, default 0) на Job. `best_cv_score` залишається оригінальним LLM-балом. Фід сортується за `best_cv_score - signal_penalty`. Це підтримує QG-2 (throughput) та дозволяє batch re-score без втрати оригінального бала.

5. **Persist signals only after user confirmation (ADR-0005)** — Витягнуті Signal не зберігаються в БД до підтвердження Job Seeker. API повертає extracted signals in-memory. Тільки підтверджені Signal зберігаються. Немає "pending" стану в БД. Це підтримує простоту data model та усуває потребу в cleanup.

**Target surfaces: [backend-service, web-frontend].** Feature потребує REST API ендпоінтів (backend-service) та React UI змін (web-frontend): модальне вікно відгуку, екран "My Signals", бейдж на картці вакансії.

**UI architecture: SPA.** Проєкт використовує React 18 SPA з Vite. Feature розширює існуючий SPA — нових UI surfaces не додає. Нові screens і components використовують існуючу бібліотеку (`ui/`), hook-и та routing pattern.

Each tactical decision in later sections traces to one of these seeds.

## 5. Building block view

Layered architecture (router -> service -> model) — це існуючий патерн проєкту. Feature job-feedback додає нові модулі у кожному шарі, не змінює структуру.

**Internal decomposition:**

```
backend/
├── api/
│   └── routes_feedback.py     # REST endpoints: feedback CRUD, signals CRUD, batch re-score
├── analyzer/
│   ├── signal_extractor.py    # LLM-based signal extraction from feedback text
│   └── batch_rescore.py       # Arithmetic batch re-score (no LLM)
├── models/
│   └── db.py                  # +JobFeedback, Signal, JobSignal models

frontend/src/
├── screens/
│   ├── Signals.jsx            # "My Signals" management screen
│   └── JobFeed.jsx            # +feedback button, signal badge on card
```

**C4 Container (L2):**

```mermaid
C4Container
    title job-feedback — Containers

    Person(jobseeker, "Job Seeker")

    Container_Boundary(jn, "JobNavigator") {
        Container(spa, "React SPA", "React 18 / Vite", "Job feed, feedback modal, My Signals screen")
        Container(api, "FastAPI Backend", "Python 3.12 / FastAPI", "REST API for feedback, signals, batch re-score")
        Container(extractor, "Signal Extractor", "Python / llm_client", "Extracts structured signals from feedback text via LLM")
        Container(rescore, "Batch Re-scorer", "Python / APScheduler", "Arithmetic re-score with signal penalties")
    }

    ContainerDb(pg, "PostgreSQL 16", "psycopg2", "jobs, signals, job_feedback, job_signals")
    System_Ext(llm, "LLM Provider", "Signal extraction")

    Rel(jobseeker, spa, "Uses", "HTTPS")
    Rel(spa, api, "Calls", "JSON/HTTPS")
    Rel(api, extractor, "Calls for signal extraction")
    Rel(api, rescore, "Triggers manual re-score")
    Rel(extractor, llm, "Sends extraction prompt", "HTTP/API")
    Rel(api, pg, "Reads/writes", "psycopg2")
    Rel(rescore, pg, "Reads/writes", "psycopg2")
```

React SPA викликає FastAPI Backend через JSON/HTTPS. Backend делегує витягнення Signal до Signal Extractor, який викликає LLM Provider. Batch Re-scorer читає та записує в PostgreSQL без LLM. Обидва target surfaces (backend-service, web-frontend) представлені: SPA container та API container.

## 6. Runtime view

**Critical flow 1: Submit feedback and extract signals**

```mermaid
sequenceDiagram
    actor JobSeeker as Job Seeker
    participant SPA as React SPA
    participant API as FastAPI Backend
    participant Extractor as Signal Extractor
    participant LLM as LLM Provider
    participant DB as PostgreSQL 16

    JobSeeker->>SPA: writes feedback text on a job
    SPA->>API: saves feedback
    API->>DB: stores JobFeedback row
    DB-->>API: ok
    API->>Extractor: extract signals from text
    Extractor->>LLM: sends extraction prompt
    LLM-->>Extractor: structured signals JSON
    Extractor-->>API: extracted signals (in-memory)
    API-->>SPA: shows signals for confirmation
    JobSeeker->>SPA: confirms selected signals
    SPA->>API: saves confirmed signals
    API->>DB: stores Signal rows + job_signals
    DB-->>API: ok
    API-->>SPA: success
    SPA-->>JobSeeker: confirmation
```

**Critical flow 2: Batch Re-score**

```mermaid
sequenceDiagram
    participant Trigger as APScheduler / Manual
    participant Rescore as Batch Re-scorer
    participant DB as PostgreSQL 16

    Trigger->>Rescore: starts batch re-score
    Rescore->>DB: loads active signals for account
    DB-->>Rescore: signals list
    Rescore->>DB: loads jobs (new/saved, limit 1000)
    DB-->>Rescore: job batch
    loop For each job
        Rescore->>Rescore: matches signal values against job description
        Rescore->>Rescore: computes penalty (20 per match, cap 40)
    end
    Rescore->>DB: bulk updates job.signal_penalty + job_signals rows
    DB-->>Rescore: ok
```

**Flow 3: Feedback error branches (AC-02, AC-09, AC-15)**

```mermaid
sequenceDiagram
    participant user as <user>
    participant ui as <ui>
    participant service as <service>
    participant store as <data-store>
    participant llm as <external-system>

    Note over user,ui: Precondition: feedback modal is open
    user->>ui: submits feedback text
    alt text is empty
        ui-->>user: shows validation error "Enter feedback text"
    else text is present
        ui->>service: save feedback
        service->>store: persists JobFeedback row
        store-->>service: ok
        service->>llm: requests signal extraction
        alt LLM unavailable (timeout or connection error)
            llm-->>service: connection error
            service->>store: marks JobFeedback as note (note_only = true)
            Note over service,store: persists JobFeedback (note update)
            store-->>service: ok
            service-->>ui: feedback saved as note
            ui-->>user: shows "LLM unavailable, feedback saved as note"
        else LLM returns no structured signals
            llm-->>service: empty signal list
            service->>store: marks JobFeedback as note (note_only = true)
            Note over service,store: persists JobFeedback (note update)
            store-->>service: ok
            service-->>ui: feedback saved as note
            ui-->>user: shows "No specific signal found. Saved as note. Write more specific text."
        end
    end
    Note over user,store: Postcondition: JobFeedback row exists as note; no Signal rows created
```

**Flow 4: Confirm or discard extracted signals (AC-03, AC-07)**

```mermaid
sequenceDiagram
    participant user as <user>
    participant ui as <ui>
    participant service as <service>
    participant store as <data-store>

    Note over user,ui: Precondition: extracted signals shown in modal (from Flow 1)
    user->>ui: reviews extracted signals
    alt user closes modal without confirming
        ui->>service: discard unconfirmed signals
        Note over ui,service: signals were in-memory only (ADR-0005)
        service-->>ui: ok
        ui-->>user: modal closes; feedback text stays saved
    else user submits with duplicate signal in extracted list
        user->>ui: confirms signals
        ui->>service: save confirmed signals
        service->>store: checks for duplicate (category + normalized_value)
        store-->>service: duplicate found
        service-->>ui: signals saved (duplicate skipped)
        ui-->>user: shows "Signal already exists" notice; other signals saved
        Note over service,store: persists only non-duplicate Signal rows + job_signals
    end
    Note over user,store: Postcondition: only confirmed, non-duplicate Signal rows in store
```

**Flow 5: Manage signals — delete, toggle, edit (AC-04, AC-05, AC-12)**

```mermaid
sequenceDiagram
    participant user as <user>
    participant ui as <ui>
    participant service as <service>
    participant store as <data-store>

    Note over user,ui: Precondition: user is on My Signals screen
    user->>ui: performs signal action (delete / toggle / edit)
    alt delete signal
        ui->>service: delete signal
        service->>store: removes Signal row + job_signals rows
        Note over service,store: persists Signal deletion
        store-->>service: ok
        service-->>ui: signal removed
        ui-->>user: signal removed from list
    else toggle signal off (or on)
        ui->>service: update signal enabled = false (or true)
        service->>store: updates Signal.enabled
        Note over service,store: persists Signal (enabled flag update)
        store-->>service: ok
        service-->>ui: signal updated
        ui-->>user: signal shows as inactive (or active)
    else edit signal value or category
        ui->>service: update signal fields
        service->>store: updates Signal.normalized_value or Signal.category
        Note over service,store: persists Signal (field update)
        store-->>service: ok
        service-->>ui: signal updated
        ui-->>user: signal shows new value
    end
    Note over user,store: Postcondition: Signal row reflects the action; next scoring uses updated state
```

**Flow 6: View job feed with signal badges (AC-06, AC-10)**

```mermaid
sequenceDiagram
    participant user as <user>
    participant ui as <ui>
    participant service as <service>
    participant store as <data-store>

    Note over user,ui: Precondition: batch re-score has run; job.signal_penalty is set
    user->>ui: opens job feed
    ui->>service: get jobs (account-scoped, ordered by best_cv_score - signal_penalty)
    service->>store: loads jobs with signal_penalty and job_signals for account
    store-->>service: job list with penalty and triggered signal IDs
    service-->>ui: job list (adjusted score = best_cv_score - signal_penalty)
    ui-->>user: renders feed sorted by adjusted score
    user->>ui: hovers over signal badge on a job card
    ui->>service: get triggered signals for job
    service->>store: loads job_signals + Signal rows for this job and account
    store-->>service: triggered signal list (category, normalized_value)
    service-->>ui: triggered signals
    ui-->>user: shows badge with signal count and category tooltip
    Note over user,store: Postcondition: user sees why a score was reduced
```

**Flow 7: Batch Re-score error and penalty cap (AC-13, AC-14)**

```mermaid
sequenceDiagram
    participant client as <client>
    participant service as <service>
    participant store as <data-store>

    Note over client,service: Precondition: active signals exist; re-score triggered manually or by scheduler
    client->>service: trigger batch re-score
    service->>store: loads active signals for account
    store-->>service: signal list
    service->>store: loads jobs (new/saved, limit 1000)
    store-->>service: job batch
    loop for each job
        service->>service: matches signal values against job description
        service->>service: sums penalties (20 per match)
        alt total penalty exceeds 40
            service->>service: caps penalty at 40
        end
        service->>store: writes job.signal_penalty + job_signals rows
        Note over service,store: persists Job (signal_penalty update) + job_signals
        alt write error or job limit reached
            store-->>service: error or batch limit hit
            service->>store: commits progress so far
            service-->>client: partial result (processed N, remaining M)
        end
    end
    store-->>service: all writes ok
    service-->>client: re-score complete
    Note over client,store: Postcondition: processed jobs have updated signal_penalty; partial progress is not lost
```

**§6 notes — flags for design and data-model**

- **Ordering note:** Flows 1 and 2 were drawn by `design`. New flows 3–7 follow §4 US order. Flows 1–2 cannot be reordered per skill rules (only-add).
- **Persist notes for data-model:** `JobFeedback` (note_only flag update), `Signal` (delete cascade to job_signals, enabled flag, field update), `Job` (signal_penalty), `job_signals` (write per match).
- **AC-11 non-runtime N/A:** All signal operations are filtered by `account_id` through the AccountScoped ORM mixin. No separate runtime flow is needed.
- **No new ADR flagged:** Penalty cap (40) and partial-save-on-error are already specified in spec §5. No new architecture decision is required.

## 7. Deployment view

Feature job-feedback не додає нових контейнерів та не змінює інфраструктуру. Всі компоненти працюють у складі існуючого Docker Compose: backend-контейнер обслуговує API та scheduler, frontend-контейнер обслуговує SPA через Caddy.

Batch Re-scorer працює in-process як APScheduler cron job. Це той самий патерн, що існуючий scrape scheduler в `scheduler.py`. Розклад: щодня о 02:00 UTC + ручний запуск.

**Monitoring:**
- Logging: `batch_rescore` events через existing `activity.py`
- LLM calls: через existing `llm_logger.py` (purpose = "signal_extraction")
- Errors: batch failure -> log error + повідомлення у UI

**Scaling thresholds:**
- Signal Store: до 100 активних Signal на акаунт (spec limit)
- Batch Re-score: до 1000 вакансій за один запуск (spec limit)
- При поточному об'ємі (< 500 вакансій) ці ліміти достатні

## 8. Crosscutting concepts

| Concept | Convention | Where defined |
|---|---|---|
| Logging | Structured, `logger = getLogger("jobnavigator.feedback")` | Repo convention |
| Authentication | Account-scoped via AccountScoped mixin, account_id FK | backend/accounts/scoping.py |
| Error handling | HTTPException in routes, ValueError in services | Repo convention |
| ID strategy | UUID4 primary keys | Repo convention (db.py) |
| Rate limiting | 10 feedback/min per account, 100 active signals max | spec §6.1 / routes_feedback.py |
| LLM observability | log_llm_call() for extraction calls | backend/analyzer/llm_logger.py |
| Input validation | str_field() guard for feedback text | backend/api/_input.py |
| Prompt injection | Prompt fence for user-authored text in LLM calls | cv_scorer.py pattern |
| Internationalisation | N/A — single language (mixed uk/en UI) | — |

## 9. Architecture decisions

| # | Title | Status | Section |
|---|---|---|---|
| 0001 | Use dedicated PostgreSQL tables for signal storage | Accepted | §4 |
| 0002 | Extract signals via separate LLM call | Accepted | §4 |
| 0003 | Match signals to jobs via text search for batch re-score | Accepted | §4 |
| 0004 | Store signal penalty as separate column on Job | Accepted | §4 |
| 0005 | Persist extracted signals only after user confirmation | Accepted | §4 |

The ADR files are in `docs/features/job-feedback/adr/NNNN-<title>.md`.

## 10. Quality requirements

**QG-1. Latency — feedback save**
- **When:** Job Seeker saves feedback (HTTP round-trip, without LLM extraction)
- **Then:** p95 response time ≤ 200 ms
- **How verify:** Unit test on route handler with timing assertion; production logging of response time

**QG-2. Throughput — batch re-score**
- **When:** Batch re-score runs on up to 1000 jobs (arithmetic, without LLM)
- **Then:** throughput ≥ 100 jobs/sec
- **How verify:** Integration test with 1000 synthetic jobs; measure wall-clock time; must complete in ≤ 10 sec

**QG-3. Reliability — LLM graceful degradation**
- **When:** LLM Provider is not available (timeout or connection error) during signal extraction
- **Then:** System saves feedback as a text note on the job (AC-09/AC-15). No data loss. Job Seeker sees a clear message
- **How verify:** Integration test: mock LLM to return timeout; assert feedback row exists with note; assert no Signal rows created

**QG-4. Latency — signal extraction (LLM)**
- **When:** System extracts signals from feedback text via LLM
- **Then:** p95 response time ≤ 30 s
- **How verify:** Logging via llm_logger.py; monitor LLM call duration in production

**QG-5. Latency — My Signals screen load**
- **When:** Job Seeker opens the "My Signals" screen
- **Then:** p95 response time ≤ 300 ms
- **How verify:** Unit test on route handler with timing assertion; production logging of response time

## 11. Risks and technical debt

| Risk / debt | Severity | Mitigation | Owner |
|---|---|---|---|
| LLM extraction accuracy may be low for vague feedback | Medium | AC-09: save as note when extraction fails; prompt engineering over time | Tech Lead |
| Text-based signal matching may produce false positives | Medium | User can disable inaccurate signals via My Signals screen | Tech Lead |
| Prompt injection via user-authored feedback text | Medium | Reuse cv_scorer.py prompt fence; pass feedback as user message, not system prompt | Tech Lead |
| Resolved: batch re-score frequency = daily 02:00 UTC + manual trigger | Low | Resolved during design (spec §8 default accepted). Re-evaluate after 30 days of use | Tech Lead |
| Resolved: extract only from new feedback, not Application.notes | Low | Resolved during design (spec §8 default accepted). Revisit if users request | Tech Lead |

**Accepted debt (acceptable in v1, plan to fix later):**
- Dedup via exact match only on (category, normalized_value) — no fuzzy matching in v1.
- No positive feedback ("this job is a perfect match") — only negative signals (hard-blockers).
- No feedback text editing after save — only delete and rewrite.

## 12. Glossary

| Term | Meaning |
|---|---|
| Job Feedback | Вільний текст, який Job Seeker пише на конкретну вакансію. Пояснює, чому вакансія не підходить |
| Signal | Структурований хард-блокер, який LLM витягує з Job Feedback. Має category та normalized_value |
| Signal Store | Колекція всіх Signal для одного акаунту. Використовується під час скорингу для штрафу |
| Signal Category | Тип сигналу: language_gap, domain_mismatch, seniority_mismatch, location_mismatch, certification_missing, other |
| Batch Re-score | Арифметичний перерахунок оцінок вакансій (new/saved) на основі активних Signal. Без виклику LLM |
| Active Signal | Signal з enabled = true. Тільки активні Signal впливають на скоринг |
| Signal Penalty | Фіксований штраф 20 балів за кожен спрацьований Signal, ліміт 40 на вакансію |
| Prompt Fence | Техніка захисту від injection у LLM-промпті. Існує в cv_scorer.py |
