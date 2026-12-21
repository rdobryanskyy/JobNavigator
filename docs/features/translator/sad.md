---
status: Draft
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: ["Tech Lead"]
updated_at: "2026-12-21"
feature_size: "S"
target_surfaces: ["backend-service", "web-frontend"]
---

# Software Architecture Document — translator

<!-- Numbers in §10 come VERBATIM from spec.md §6 NFR. -->

## 1. Introduction and goals

**Intent.** Job Seeker переглядає вакансії з 28 німецьких job boards. Більшість описів — німецькою. Функція translator дає змогу прочитати опис вакансії на бажаній мові одним натисканням кнопки "Translate", без зовнішнього перекладача. Переклад виконується через безкоштовний сервіс (deep-translator + Google Translate) без API-ключа.

**Top-3 quality goals (full scenarios in §10):**

1. **Latency** — p95 ≤ 3000 ms на запит перекладу
2. **Availability** — ≥ 80% запитів на переклад завершуються успішно
3. **Security** — 0 XSS-вразливостей у перекладеному HTML

**Stakeholders.**

| Role | Interest | Sign-off owner? |
|---|---|---|
| Job Seeker | Читає описи вакансій на бажаній мові без зовнішнього перекладача | No |
| Tech Lead | Затвердження SAD, вибір бібліотеки перекладу | Yes |

## 2. Constraints

**Technical.**
- Python 3.12, FastAPI
- React 18, Vite
- PostgreSQL 16
- Docker Compose (backend, frontend, caddy, db)
- deep-translator 1.x (GoogleTranslator backend)

**Organisational.**
- 1 розробник (Tech Lead)
- S feature — орієнтовно 2–3 дні
- Немає зовнішніх залежностей від інших команд

**Conventions.**
- Вертикальне нарізання: `backend/analyzer/<module>.py` + `backend/api/routes_<module>.py`
- AccountScoped ORM, `Depends(get_db)` для DI сесій
- Input validation через `str_field()` helper у `backend/api/_input.py`
- HTTPException для помилок з detail-повідомленням
- Тести: `backend/tests/test_<module>.py`, `DATABASE_URL=sqlite:///:memory:`

**Regulatory / external.**
- N/A — публічні дані (описи вакансій зі скрапінгу), жодних PII у запитах на переклад

## 3. Context and scope

JobNavigator збирає вакансії з 28 німецьких job boards (Arbeitsagentur, StepStone, Kimeta та інших). Більшість описів — німецькою. Job Seeker, який не володіє німецькою на достатньому рівні, мусить копіювати текст у зовнішній перекладач. Функція translator дає вбудований переклад на обрану мову прямо у фіді вакансій.

<!-- brownfield: existing JobNavigator fullstack app (FastAPI + React + PostgreSQL + Caddy). Explorer scan 2026-12-21. -->

**External systems (in / out):**

| Actor or system | Type | Interaction |
|---|---|---|
| Job Seeker | Person | Натискає "Translate", обирає цільову мову, читає переклад |
| Google Translate (via deep-translator) | System (external) | Отримує текст опису вакансії, повертає переклад на цільову мову |
| PostgreSQL | System (internal) | Зберігає описи вакансій (Job.description) |

**C4 Context (L1):**

```mermaid
C4Context
    title translator — System Context

    Person(jobSeeker, "Job Seeker", "Шукає роботу через JobNavigator")
    System(jobNav, "JobNavigator", "Платформа пошуку роботи з 28 німецьких job boards")
    System_Ext(googleTranslate, "Google Translate", "Безкоштовний сервіс перекладу тексту")

    Rel(jobSeeker, jobNav, "Переглядає вакансії, запитує переклад", "HTTPS")
    Rel(jobNav, googleTranslate, "Надсилає текст для перекладу", "HTTPS")
```

Job Seeker взаємодіє з JobNavigator через браузер. JobNavigator надсилає текст опису вакансії до Google Translate через бібліотеку deep-translator і повертає переклад у браузер.

## 4. Solution strategy

**Top strategic choices:**

1. **Безкоштовний зовнішній переклад через deep-translator** — Бібліотека deep-translator з GoogleTranslator backend дає безкоштовний переклад 100+ мов без API-ключа. Це задовольняє вимогу spec §3 (без платного API) і NFR latency (p95 ~500–1500 ms від Google). Ризик throttling компенсується NFR floor ≥ 80 %. → ADR-0001.

2. **Stateless переклад без кешування** — Кожен запит на переклад — окремий виклик до зовнішнього сервісу. Spec §3 явно виключає кешування і збереження мовних налаштувань. MVP без зайвої складності. Якщо навантаження зростає, кешування можна додати пізніше (адитивна зміна).

3. **Клієнтський toggle original / translated** — Frontend зберігає оригінальний текст у стані компонента. Кнопка "Show original" перемикає між оригіналом і перекладом без повторного запиту до API. Переклад на іншу мову завжди з оригіналу (AC-08), не з поточного перекладу.

## 5. Building block view

Layered architecture за існуючим патерном вертикального нарізання. Новий модуль translator слідує структурі існуючих модулів (analyzer/signal_domain.py, api/routes_feedback.py).

**Internal decomposition:**

```
backend/analyzer/
└── translator.py          # translate(text, target_lang) → translated text + sanitize

backend/api/
└── routes_translator.py   # POST /jobs/{id}/translate — route handler

frontend/src/
├── components/
│   └── TranslateButton.jsx  # Кнопка Translate + dropdown мов + toggle original
└── screens/
    └── JobFeed.jsx            # Інтеграція TranslateButton у detail panel
```

**C4 Container (L2):**

```mermaid
C4Container
    title translator — Containers

    Person(jobSeeker, "Job Seeker")

    Container_Boundary(jobNav, "JobNavigator") {
        Container(web, "Frontend SPA", "React 18, Vite", "UI фіду вакансій з кнопкою Translate")
        Container(api, "Backend API", "Python 3.12, FastAPI", "REST endpoint для перекладу")
        ContainerDb(db, "PostgreSQL", "PostgreSQL 16", "Описи вакансій (Job.description)")
    }

    System_Ext(googleTranslate, "Google Translate", "Безкоштовний переклад тексту")

    Rel(jobSeeker, web, "Натискає Translate, обирає мову", "HTTPS")
    Rel(web, api, "POST /jobs/{id}/translate", "JSON/HTTPS")
    Rel(api, db, "Читає Job.description", "SQLAlchemy")
    Rel(api, googleTranslate, "Надсилає текст для перекладу", "HTTPS")
```

Frontend SPA показує кнопку "Translate" у detail panel вакансії. При натисканні надсилає запит до Backend API. Backend читає опис з PostgreSQL, надсилає до Google Translate через deep-translator, санітизує відповідь і повертає переклад.

## 6. Runtime view

**Critical flow 1: Translate job description (happy path)**

```mermaid
sequenceDiagram
    actor JobSeeker as Job Seeker
    participant Web as Frontend SPA
    participant API as Backend API
    participant DB as PostgreSQL
    participant GT as Google Translate

    JobSeeker->>Web: Натискає "Translate", обирає мову
    Web->>Web: Показує loading, блокує повторне натискання
    Web->>API: POST /jobs/{id}/translate {target_lang}
    API->>DB: SELECT description FROM jobs WHERE id = {id}
    DB-->>API: job.description (HTML)
    API->>API: Перевіряє довжину (≤ 5000 символів)
    API->>GT: GoogleTranslator(source="auto", target=target_lang).translate(text)
    GT-->>API: Перекладений текст (HTML)
    API->>API: nh3.clean(translated_html)
    API-->>Web: {translated_text, target_lang}
    Web-->>JobSeeker: Замінює опис перекладом, показує мітку мови
```

**Critical flow 2: Show original**

```mermaid
sequenceDiagram
    actor JobSeeker as Job Seeker
    participant Web as Frontend SPA

    JobSeeker->>Web: Натискає "Show original"
    Web->>Web: Повертає збережений оригінал зі стану компонента
    Web-->>JobSeeker: Показує оригінальний опис
```

## 7. Deployment view

<!-- N/A: reuses existing deployment unit, no infra change. deep-translator is a pip dependency inside the existing backend container. -->

## 8. Crosscutting concepts

| Concept | Convention | Where defined |
|---|---|---|
| HTML sanitization | `nh3.clean()` на кожній відповіді перекладу перед поверненням до frontend. Видаляє `<script>`, `<iframe>`, event handlers. | ADR-0002 |
| Authentication | Існуючий token-based middleware. Жодних нових дозволів. Неавтентифіковані запити відхиляються (AC-04). | Існуючий middleware |
| Error handling | `HTTPException(503, detail="Переклад тимчасово недоступний")` при збої зовнішнього сервісу (AC-03) | backend/api convention |
| Input validation | ≤ 5000 символів на запит (spec §6 NFR). Перевірка `len(description)` перед викликом перекладу. | backend/api/_input.py pattern |
| Logging | Structured logs: `module=translator`, `target_lang`, `duration_ms`, `success` | backend convention |

## 9. Architecture decisions

| # | Title | Status | Section |
|---|---|---|---|
| 0001 | Use deep-translator with Google Translate as free translation backend | Accepted | §4 |
| 0002 | Sanitize translated HTML with nh3 before returning to frontend | Accepted | §8 |

The ADR files are in `docs/features/translator/adr/NNNN-<title>.md`.

## 10. Quality requirements

**QG-1. Latency**
- **When:** Job Seeker натискає "Translate" і обирає цільову мову
- **Then:** Переклад повертається за p95 ≤ 3000 ms (spec §6 NFR)
- **How verify:** Backend logs `duration_ms` на route `/jobs/{id}/translate`. Load test: 50 одночасних запитів.

**QG-2. Availability**
- **When:** Job Seeker запитує переклад
- **Then:** ≥ 80 % запитів завершуються успішно (spec §6 NFR, hard SLO floor). KPI target — 90 % (aspirational).
- **How verify:** Error rate на route перекладу, 14-денне rolling window. Алерт при падінні нижче 80 %.

**QG-3. Security — XSS**
- **When:** Backend повертає перекладений HTML
- **Then:** 0 XSS-вразливостей у відповіді (spec §6 NFR)
- **How verify:** `nh3.clean()` на кожній відповіді. Unit test з payload `<script>alert(1)</script>` — на виході немає `<script>`.

**QG-4. Input size limit**
- **When:** Job Seeker запитує переклад опису вакансії
- **Then:** Backend приймає тільки описи ≤ 5000 characters per request (spec §6 NFR). Запити з довшим текстом отримують HTTP 422.
- **How verify:** Backend validation перед викликом перекладу. Unit test з текстом 5001 символ — повертає 422.

## 11. Risks and technical debt

| Risk / debt | Severity | Mitigation | Owner |
|---|---|---|---|
| Google Translate throttling або блокування при інтенсивному використанні | High | NFR floor ≥ 80 % враховує цей ризик. При падінні нижче 80 % — оцінити Argos Translate або LibreTranslate як fallback | Tech Lead |
| deep-translator library ламається (unofficial API wrapper) | Medium | Зафіксувати версію в requirements.txt. Моніторити 4xx/5xx spikes. Argos Translate як fallback | Tech Lead |
| Translated HTML може містити шкідливий контент від Google | Medium | nh3.clean() на кожній відповіді (ADR-0002). Unit tests з XSS payloads | Tech Lead |

**Accepted debt (acceptable in v1, plan to fix later):**
- Немає кешування перекладів — OK для MVP (spec §3 non-goal). Додати кешування, якщо навантаження зростає.
- Немає визначення мови оригіналу — текст надсилається як є (spec §3 non-goal).

## 12. Glossary

| Term | Meaning |
|---|---|
| Job Description | Текстовий опис вакансії, отриманий зі скрапінгу. Може бути німецькою, англійською або іншою мовою. |
| Translation | Перекладений текст опису вакансії на цільову мову, яку обрав Job Seeker. |
| Target Language | Мова, на яку Job Seeker хоче перекласти опис. Обирається через dropdown при кожному перекладі. |
| deep-translator | Python-бібліотека, що надає інтерфейс до безкоштовних сервісів перекладу (Google Translate, MyMemory та інших). |
| HTML sanitization | Процес видалення шкідливого HTML (`<script>`, `<iframe>`, event handlers) із перекладеного тексту перед рендерингом у браузері. |
| nh3 | Python-binding для Rust-бібліотеки ammonia. Швидкий HTML sanitizer, що замінює застарілий bleach. |
