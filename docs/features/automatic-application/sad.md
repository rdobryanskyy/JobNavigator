---
status: Draft
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
target_surfaces: ["backend-service", "web-frontend", "worker"]
---

# Software Architecture Document — automatic-application

## 1. Introduction and goals

**Intent.** Система готує Application для вакансії з Employer Form, показує її Job Seeker, відправляє після Approval або в Unattended Mode і зберігає точний запис кожної Submission. Якщо завершити подачу неможливо, система робить Handoff з готовими документами. Мета — прибрати ручне заповнення форм і не втратити контроль над тим, що, кому та коли відправлено.

**Top-3 quality goals (1-liners; full scenarios in §10):**

1. **Правдивість** — 100% Sensitive Answer мають Verified Answer; факт без джерела не потрапляє в Application.
2. **Без повторів** — 0 повторних Submission після непідтвердженого результату.
3. **Контроль** — після зупинки нових Submission немає через ≤ 5 с.

Якщо цілі конфліктують, система зупиняється і питає Job Seeker, а не продовжує сама.

**Stakeholders.**

| Role | Interest | Sign-off owner? |
|---|---|---|
| Job Seeker | Перевіряє, схвалює та зупиняє відправлення; бачить точний запис | No |
| Tech Lead | Затверджує SAD і ADR | Yes |
| Security Lead | Перевіряє передачу персональних даних третім сторонам (spec §6.1) | Yes |

**Decision overrides.**

- Decision override: функція охоплює також отримання Employer Form, а не тільки подачу. Job Seeker додає роботодавців на екрані Companies або вставляє посилання на форму до вакансії з job board. Вакансія з невідомим роботодавцем або ненадійним текстом не потрапляє в Unattended Mode — rationale: станом на 2026-12-23 у базі немає жодної вакансії в Німеччині з відомою системою добору персоналу й оцінкою ≥ 70, а 60 із 73 вакансій з оцінкою ≥ 80 ведуть на job board, збережений як компанія.
- Decision override: Unattended Mode бере тільки вакансії з кар'єрних сторінок, які Job Seeker підтвердив із PIN. Вакансія зі вставленим посиланням, ручним або MCP-імпортом потребує Approval, а система називає цю умову (доповнює AC-13, AC-14, AC-29) — rationale: назва роботодавця з іншого джерела може бути хибною, і тоді Blocklist не захищає.
- Decision override: перший випуск підтримує дві системи (Greenhouse, Personio), а не три найчастіші (spec §8) — rationale: серед вакансій у Німеччині база має лише дві відомі системи, Greenhouse та Ashby, кожну з одним роботодавцем; Ashby дає тільки OpenAI, а Personio вибрано як німецьку систему.
- Decision override: факт і компанія, які змінив AI-клієнт, не є надійним джерелом без підтвердження Job Seeker з PIN (ADR-0006, ADR-0008) — rationale: MCP-інструменти можуть змінити базове CV та список компаній, а це джерела для перевірки фактів і Unattended Mode.

## 2. Constraints

**Technical.**
- Python 3.12, FastAPI 0.136.3, SQLAlchemy 2.0.36, APScheduler 3.10.4, Playwright 1.49.1 (Chromium)
- PostgreSQL 16; тести на SQLite `:memory:`
- React 18.3, Vite 6, react-router-dom 7, axios; Vitest 4
- Docker Compose: `db`, `backend`, `frontend`, `caddy`, `runner-manager`
- Backend — один процес uvicorn з APScheduler усередині. Черги, яка переживає перезапуск, немає: після перезапуску фонові запуски отримують статус `failed`
- `llm_client.call_llm` має автоматичний перехід на резервний провайдер, який може бути хмарним

**Organisational.**
- Один розробник (Job Seeker = Tech Lead)
- Жорсткого дедлайну немає; порядок робіт визначає ризик

**Conventions.**
- Route → service → SQLAlchemy model; `backend/api/routes_<module>.py` + модуль логіки
- `AccountScoped` ізолює дані акаунту; для чужого рядка відповідь 404 (`backend/accounts/owned.py`)
- UUID4 primary keys; `TIMESTAMPTZ`
- Зміни схеми — ідемпотентний SQL у `backend/seed.py`; Alembic не використовується
- Prompt fence для тексту вакансії у викликах LLM (`backend/analyzer/prompt_fence.py`)

**Regulatory / external.**
- Tailored CV, Cover Letter, Open Answer та відповіді обробляє тільки локальний AI Provider (spec §6.1)
- Персональні дані залишають машину тільки під час Submission до обраного роботодавця (spec §6.1)
- Система не обходить CAPTCHA, вхід, захист від ботів і заборони `robots.txt`
- `LEGAL_DISCLAIMER.md` §5 забороняє подачу без перевірки людиною. Його треба змінити перед випуском Unattended Mode (spec §8)

## 3. Context and scope

JobNavigator збирає вакансії, оцінює їх і готує документи. Ця функція додає останній крок: передачу Application роботодавцю через Employer Form. Межа довіри проходить навколо інсталяції: текст вакансії та форми — недовірені дані, які не можуть змінити жодне налаштування Job Seeker (AC-28).

<!-- brownfield: FastAPI + React + PostgreSQL + APScheduler в одному процесі; Chrome-розширення заповнює форми, але не відправляє їх; 16 ATS-модулів тільки читають вакансії. Scan 2026-12-23, commit 4d5fceb. -->

**External systems (in / out):**

| Actor or system | Type | Interaction |
|---|---|---|
| Job Seeker | Person | Перевіряє, схвалює, зупиняє; додає роботодавців і посилання на форми |
| Employer Form | System (external) | Показує питання та згоди; отримує Application. Єдиний одержувач персональних даних |
| Кар'єрні сторінки роботодавців | System (external) | Дають вакансії та їхній стан (відкрита чи закрита) |
| Локальний AI Provider (LM Studio, Ollama) | System (external process, та сама машина) | Пише документи та чернетки Open Answer |
| Telegram | System (external) | Отримує тільки нейтральне сповіщення без компанії, посади та відповідей |

**C4 Context (L1):**

```mermaid
C4Context
    title automatic-application — System Context

    Person(jobSeeker, "Job Seeker", "Перевіряє, схвалює та зупиняє відправлення")
    System(jobNav, "JobNavigator", "Готує Application, відправляє її та зберігає запис")
    System_Ext(employerForm, "Employer Form", "Форма заявки в системі добору персоналу")
    System_Ext(careerPages, "Кар'єрні сторінки", "Вакансії роботодавців та їхній стан")
    System_Ext(localAi, "Локальний AI Provider", "LM Studio або Ollama на тій самій машині")
    System_Ext(telegram, "Telegram", "Нейтральні сповіщення")

    Rel(jobSeeker, jobNav, "Перевіряє, схвалює, зупиняє", "HTTP")
    Rel(jobNav, careerPages, "Читає вакансії", "HTTPS")
    Rel(jobNav, localAi, "Просить текст документів", "HTTP")
    Rel(jobNav, employerForm, "Читає питання, відправляє Application", "HTTPS")
    Rel(jobNav, telegram, "Сповіщає без персональних даних", "HTTPS")
```

## 4. Solution strategy

**Target surfaces:** `backend-service`, `web-frontend`, `worker`. Backend готує Application і приймає рішення Job Seeker. Web-frontend — наявний React SPA; нового UI-стека немає, нові екрани використовують його компоненти, `theme.css` і `api.js` (рішення вже прийняте в [job-navigator ADR-0002](../job-navigator/adr/0002-keep-react-spa-for-web-frontend.md)). Worker відкриває Employer Form у власному браузері. Chrome-розширення не відправляє Application.

**Top strategic choices (the seeds for ADRs):**

1. **Окремий worker для форм** — Submission не залежить від відкритого браузера Job Seeker, а перезапуск backend чи ворожа сторінка форми не зачіпає API. Worker не використовує `_STEALTH_ARGS` і не приховує автоматизацію, бо система не обходить захист від ботів (§2). → [ADR-0001](./adr/0001-run-submissions-in-separate-worker-container.md)
2. **PostgreSQL як черга і як запис** — Одна таблиця `submissions` є чергою, станом і журналом. Worker зберігає позначку перед натисканням «відправити», тому після збою система знає, що натискання могло відбутися, і не повторює спробу (ціль 2). Одне блокування на всю інсталяцію не дає працювати другому worker. → [ADR-0002](./adr/0002-use-postgresql-table-as-submission-queue.md)
3. **Approval стосується незмінної копії** — Approval посилається на SHA-256 копії з PDF, відповідями, згодами й текстом вакансії. Worker відправляє саме ці байти. → [ADR-0003](./adr/0003-freeze-approved-content-as-hashed-snapshot-in-database.md)
4. **Правда має джерело** — Verified Answer зберігається в окремих таблицях із країною, датою та формулюваннями ([ADR-0004](./adr/0004-store-verified-answers-in-dedicated-tables.md)). Кожен факт має посилання на джерело, яке перевіряє код, а не модель ([ADR-0008](./adr/0008-link-facts-to-sources-and-check-them-in-code.md)). Обидва рішення підтримують ціль 1.
5. **Окремий адаптер для кожної системи добору персоналу** — Адаптер точно знає структуру однієї системи. Невідома форма або поле веде до Handoff, а не до здогадки. → [ADR-0005](./adr/0005-use-one-adapter-per-recruitment-system.md)
6. **Рішення приймає тільки людина** — Дії зі списку в ADR-0006 потребують PIN, зокрема Approval, налаштування безпеки та підтвердження Master CV; запити MCP та API-ключа для них система відхиляє. «Зупинити все» PIN не потребує (ціль 3). → [ADR-0006](./adr/0006-require-pin-unlock-for-human-only-commands.md)
7. **Тільки локальний AI Provider** — Підготовка працює в режимі local-only. Його перевіряють `_dispatch` і `call_autofill_llm_stream`, через які проходить кожен виклик моделі. → [ADR-0007](./adr/0007-enforce-local-only-mode-in-shared-llm-client.md)
8. **Нові таблиці для Application** — Наявна таблиця `applications` лишається трекером поданих заявок. Рядок трекера виникає після підтвердженої або ручної подачі. → [ADR-0009](./adr/0009-keep-application-packages-in-new-tables.md)

Each tactical decision in later sections must trace to one of these seeds. A tactical decision that *contradicts* a strategic choice is a red flag. Show it in §11.

## 5. Building block view

Стиль — наявний у репозиторії: route → service → SQLAlchemy model. Нова логіка живе в одному пакеті `backend/apply/`, бо її використовують два процеси: backend і worker. Правила (`domain/`) не мають доступу до бази, браузера чи моделі, тому їх можна перевірити швидкими тестами.

**Internal decomposition:**

```
backend/apply/
├── domain/          # чисті правила: стани, умови AC-13, порівняння тексту, компаній і питань
├── repo.py          # пакети, копії, Submission, Verified Answer, Blocklist, поточний роботодавець, Send Limits
├── preparation.py   # Tailored CV, Cover Letter, Open Answer у режимі local-only (ADR-0007)
├── facts.py         # перевірка джерел (ADR-0008)
├── snapshots.py     # PDF, SHA-256, видалення копій (ADR-0003)
├── unattended.py    # вибір вакансій, Trial Run, денний ліміт, автоматична зупинка
├── sources.py       # Employer Form для вакансії та перевірка надійності даних
├── worker.py        # цикл worker: читає форми, виконує Submission (ADR-0002)
└── adapters/        # base.py (контракт) + один модуль на систему (ADR-0005)
backend/api/
├── routes_apply.py           # Application: підготовка, перевірка, Approval, Handoff, запис
└── routes_apply_settings.py  # Unattended Mode, Send Limits, Blocklist, Verified Answer, зупинка
frontend/src/screens/
├── Apply.jsx          # черга перевірки, черга відправлення, «зупинити все», запис
└── ApplySettings.jsx  # Unattended Mode, ліміти, Blocklist, Verified Answer
```

**Адаптер** має чотири дії: прочитати форму, заповнити, відправити, розпізнати підтвердження. Перші системи: Greenhouse, потім Personio. Обидві чекають на перевірку умов використання (spec §8); до неї система дає тільки Handoff.

**Employer Form supply.** `sources.py` визначає форму вакансії так:
- вакансія з кар'єрної сторінки роботодавця, якого Job Seeker додав у Companies, уже має посилання на форму;
- для вакансії з job board Job Seeker вставляє посилання на форму і назву роботодавця;
- система не переходить за посиланнями job board, які забороняє `robots.txt`.

Unattended Mode бере тільки вакансії з кар'єрних сторінок компаній, які Job Seeker підтвердив із PIN. Зміна посилання або назви компанії скасовує це підтвердження. Вакансія, яка має невідомого роботодавця, текст меню сайту замість опису або походить із ручного чи MCP-імпорту, потребує Approval. Німецькі job boards треба додати до `BOARD_HOSTS`, інакше система вважає їх сайтами роботодавців.

**Стани Application**

| State | Meaning |
|---|---|
| `preparing` | Система читає форму та готує документи. Після перезапуску підготовка починається знову |
| `paused` | Локальний AI Provider недоступний; підготовка продовжується після відновлення (AC-27) |
| `needs_input` | Бракує відповіді, документа або джерела факту |
| `ready` | Копія готова до Approval |
| `approved` | Є чинний Approval; Submission у черзі або виконується |
| `submitted` | Подачу підтверджено або Job Seeker подав заявку сам (AC-26) |
| `unconfirmed` | Результат невідомий; чекає на рішення Job Seeker (AC-21) |
| `handoff`, `closed`, `withdrawn` | Передано людині; вакансію закрито; Job Seeker відмовився |

**Стани Submission**

| State | Meaning | After a restart |
|---|---|---|
| `queued` | Чекає на відправлення | Лишається в черзі |
| `running` | Форма відкрита, натискання ще не було. Номер спроби збережено до відкриття форми | Перша спроба: один повтор. Друга спроба: `failed` і Handoff (AC-30) |
| `clicking` | Натискання могло відбутися | `unconfirmed`, без повтору |
| `confirmed`, `unconfirmed`, `failed`, `handoff` | Кінцевий результат. `unconfirmed` змінює тільки Job Seeker | — |
| `cancelled` | Скасовано до натискання: змінився вміст, минуло 72 години, вакансію закрито, спрацював Blocklist або Job Seeker прибрав Application з черги | — |

Після `cancelled` Application повертається до `ready`, а для закритої вакансії переходить у `closed`. `cancelled` не входить до серії невдач AC-16.

Запит на читання форми — це поле пакета, а не Submission. Читання можна безпечно повторити.

**C4 Container (L2):**

```mermaid
C4Container
    title automatic-application — Containers

    Person(jobSeeker, "Job Seeker", "Перевіряє, схвалює та зупиняє")

    Container_Boundary(jobNav, "JobNavigator") {
        Container(web, "Dashboard", "React 18 SPA", "Перевірка, Approval, налаштування, запис")
        Container(api, "Backend", "FastAPI, APScheduler", "Підготовка, правила, рішення Job Seeker, сповіщення")
        Container(submitter, "Submitter", "Python, Playwright Chromium", "Читає форми та виконує Submission")
        ContainerDb(db, "PostgreSQL", "PostgreSQL 16", "Application, копії, черга, Verified Answer")
    }

    System_Ext(employerForm, "Employer Form", "Форма в системі добору персоналу")
    System_Ext(careerPages, "Кар'єрні сторінки", "Вакансії роботодавців")
    System_Ext(localAi, "Локальний AI Provider", "LM Studio або Ollama")
    System_Ext(telegram, "Telegram", "Нейтральні сповіщення")

    Rel(jobSeeker, web, "Перевіряє, схвалює, зупиняє", "HTTP")
    Rel(web, api, "Викликає API", "HTTP")
    Rel(api, db, "Зберігає пакети, копії та чергу", "SQLAlchemy")
    Rel(submitter, db, "Бере роботу, зберігає результат", "SQLAlchemy")
    Rel(submitter, employerForm, "Читає питання, відправляє Application", "HTTPS")
    Rel(api, careerPages, "Читає вакансії", "HTTPS")
    Rel(api, localAi, "Просить текст документів", "HTTP")
    Rel(api, telegram, "Сповіщає без персональних даних", "HTTPS")
```

## 6. Runtime view

Тут є 12 потоків: два головні та десять, які показують решту user stories. Нові потоки мають узагальнених учасників. `<service>` — backend, `<service> worker` — окремий процес worker. Чергою є `<data-store>` (ADR-0002), тому `<message-bus>` немає. Позначка `persists …` показує запис даних для етапу `data-model`.

**Critical flow 1: Application від підготовки до підтвердження**

```mermaid
sequenceDiagram
    actor JS as Job Seeker
    participant Web as Dashboard
    participant Api as Backend
    participant Db as PostgreSQL
    participant Sub as Submitter
    participant Form as Employer Form
    participant Ai as Локальний AI Provider

    JS->>Web: обирає вакансію
    Web->>Api: просить підготувати Application
    Api->>Db: створює пакет і запит на читання форми
    Sub->>Db: бере запит
    Sub->>Form: читає питання та згоди
    Sub->>Db: зберігає структуру форми
    Api->>Ai: просить CV, лист і чернетки Open Answer
    Ai-->>Api: текст із посиланнями на джерела
    Api->>Api: перевіряє джерело кожного факту
    Api->>Db: зберігає незмінну копію з SHA-256
    Web-->>JS: показує документи, відповіді, джерела та згоди
    JS->>Web: вводить PIN і схвалює
    Web->>Api: Approval для цього SHA-256
    alt бракує документа, відповіді, джерела або поточного роботодавця, чи компанія у Blocklist
        Api-->>Web: блокує Approval і називає причину
    else Application повна
        Api->>Db: ставить Submission у чергу
        Sub->>Db: перевіряє зупинку, паузу, Blocklist і 72 години Approval
        Sub->>Form: порівнює вакансію, питання та згоди з копією
        alt щось змінилося, вакансія закрита, Approval застарів або спрацював Blocklist
            Sub->>Db: зберігає cancelled, скасовує Approval і називає причину
        else без змін
            Sub->>Form: заповнює форму та додає файли з копії
            Sub->>Db: ще раз перевіряє Blocklist, зберігає стан clicking
            Sub->>Form: натискає «відправити»
            Form-->>Sub: підтвердження
            Sub->>Db: зберігає confirmed і рядок трекера
            Web-->>JS: показує час і підтвердження
        end
    end
```

**Critical flow 2: збій під час Submission**

```mermaid
sequenceDiagram
    actor JS as Job Seeker
    participant Web as Dashboard
    participant Api as Backend
    participant Db as PostgreSQL
    participant Sub as Submitter
    participant Form as Employer Form

    Sub->>Db: бере Submission і зберігає номер спроби
    Sub->>Form: відкриває та заповнює форму
    alt збій до натискання
        Sub->>Form: повторює спробу один раз
        Form--xSub: знову помилка
        Sub->>Db: зберігає failed і Handoff
    else збій після натискання
        Sub->>Db: зберігає стан clicking
        Sub->>Form: натискає «відправити»
        Form--xSub: немає чіткої відповіді або worker перезапущено
        Sub->>Db: знаходить clicking і зберігає unconfirmed
        Note over Sub,Form: повторної спроби немає
        Api-->>JS: нейтральне сповіщення в Telegram
        JS->>Web: перевіряє пошту та вказує результат
        Web->>Api: заявка надійшла або не надійшла
        Api->>Db: зберігає confirmed або failed
    end
```

### Flow 3: Підготовка, яка чекає або закінчується Handoff (US-01, US-04)

Показує AC-11, AC-19, AC-24, AC-27.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant W as <service> worker
    participant D as <data-store>
    participant F as <external-system> форма
    participant A as <external-system> локальний AI

    Note over U,S: Передумова: вакансія збережена, Master CV підтверджено
    U->>UI: обирає вакансію
    UI->>S: просить підготувати Application
    S->>S: визначає канал подачі
    S->>D: зберігає пакет
    Note over S,D: persists ApplicationPackage (preparing)
    opt вакансія має Employer Form
        W->>D: бере запит на читання форми
        W->>F: читає питання та згоди
        F-->>W: структура форми
        W->>D: зберігає структуру або причину, чому форму не прочитано
        Note over W,D: persists form structure
    end
    S->>A: просить документи та чернетки
    loop доки локальний AI недоступний (AC-27)
        A--xS: немає відповіді
        S->>D: ставить підготовку на паузу
        Note over S,D: persists ApplicationPackage (paused)
        S-->>UI: повідомляє про паузу
        S->>A: перевіряє доступність знову
        Note over S,A: хмарний AI Provider не використовується
    end
    A-->>S: тексти з посиланнями на джерела
    alt канал не підтримується (AC-11) або форму не можна прочитати
        S->>D: зберігає документи та причину Handoff
        Note over S,D: persists ApplicationPackage (handoff)
        S-->>UI: показує причину та готові документи
    else форму прочитано
        S->>S: залишає необов'язкові згоди порожніми (AC-24)
        opt кінцевий роботодавець невідомий (AC-19)
            S->>S: позначає, що потрібен Approval навіть в Unattended Mode
        end
        S->>D: зберігає незмінну копію
        Note over S,D: persists PackageSnapshot, ApplicationPackage (ready або needs_input за потоком 4)
        S-->>UI: показує документи, згоди та попередження
        opt Job Seeker вибирає необов'язкову згоду (AC-24)
            U->>UI: вмикає згоду для цієї Application
            UI->>S: передає вибір
            S->>D: зберігає нову копію
            Note over S,D: persists PackageSnapshot
        end
    end
    Note over U,D: Результат: Application готова до Approval або передана людині, персональні дані не залишили машину
```

### Flow 4: Нове питання або факт без джерела (US-03)

Показує AC-02, AC-07, AC-08, AC-09, AC-32.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant D as <data-store>
    participant A as <external-system> локальний AI

    Note over U,S: Передумова: форму прочитано, підготовка триває
    loop для кожного питання форми
        S->>D: шукає Verified Answer за формулюванням і країною
        D-->>S: відповіді з країною та датою
        alt формулювання збігається, країна та сама, строк чинний (AC-07, AC-32)
            S->>S: використовує цю відповідь
        else нове формулювання, ймовірна відповідь для тієї самої країни (AC-07)
            S->>S: готує відповідь до одного підтвердження
        else країна інша чи не названа (AC-09), минуло 90 днів або відповіді немає
            S->>S: позначає питання без відповіді, здогадку не пропонує
        else відкрите питання без Verified Answer (AC-08)
            S->>A: просить чернетку без нових фактів
            A-->>S: чернетка
            S->>S: позначає її як текст моделі
        end
    end
    S->>S: перевіряє джерело кожного факту (AC-02)
    S->>D: зберігає перелік відкритих пунктів
    Note over S,D: persists ApplicationPackage (needs_input або ready)
    S-->>UI: показує відкриті пункти та чернетки
    loop доки є відкриті пункти або зміни
        alt Job Seeker відповідає або підтверджує формулювання
            U->>UI: вводить PIN і відповідь
            UI->>S: передає відповідь
            S->>D: зберігає відповідь, країну, дату та формулювання
            Note over S,D: persists VerifiedAnswer, AnswerPhrasing
        else Job Seeker підтверджує факт без джерела (AC-02)
            U->>UI: вводить PIN і підтверджує факт
            UI->>S: передає підтвердження
            S->>D: зберігає точний текст і дату
            Note over S,D: persists VerifiedAnswer
        else Job Seeker видаляє факт без джерела (AC-02)
            U->>UI: видаляє факт
            UI->>S: передає новий текст
        else Job Seeker змінює чернетку Open Answer (AC-08)
            U->>UI: змінює текст
            UI->>S: передає текст тільки для цієї Application
            opt окрема дія «зберегти як Verified Answer»
                U->>UI: вводить PIN і зберігає
                UI->>S: просить зберегти текст
                S->>D: зберігає відповідь
                Note over S,D: persists VerifiedAnswer, AnswerPhrasing
            end
        end
        S->>S: перевіряє відповіді та джерела знову
    end
    S->>D: зберігає незмінну копію
    Note over S,D: persists PackageSnapshot, ApplicationPackage (ready)
    S-->>UI: показує Application, готову до Approval
    opt Job Seeker переглядає збережені відповіді (AC-02)
        U->>UI: вводить PIN і видаляє Verified Answer
        UI->>S: просить видалити
        S->>D: видаляє відповідь і її формулювання
        Note over S,D: persists VerifiedAnswer (deleted)
    end
    Note over U,D: Результат: кожна Sensitive Answer і кожен факт мають джерело
```

### Flow 5: Handoff і ручне завершення (US-04)

Показує AC-10, AC-26. Технічний збій (AC-30) і непідтверджений результат (AC-21) показує Critical flow 2.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant W as <service> worker
    participant D as <data-store>
    participant F as <external-system> форма
    participant N as <external-system> сповіщення

    Note over W,D: Передумова: Submission у черзі після Approval або в Unattended Mode
    W->>D: бере Submission
    Note over W,D: persists Submission (running)
    W->>F: відкриває та заповнює форму
    alt форма вимагає CAPTCHA чи входу
        F-->>W: перешкода
        W->>W: зупиняється, перешкоду не обходить
    else структура або поле невідомі
        F-->>W: невідомий елемент
        W->>W: зупиняється, здогадку не робить
    else форма відхиляє значення до натискання
        F-->>W: помилка поля
        W->>W: зупиняється, значення не змінює
    else форма відхиляє значення після натискання
        W->>D: зберігає позначку перед натисканням
        Note over W,D: persists Submission (clicking)
        W->>F: натискає «відправити»
        F-->>W: чітка помилка поля, заявку не прийнято
        W->>W: зупиняється, натискання не повторює
    end
    W->>D: зберігає код і текст причини
    Note over W,D: persists Submission (handoff), ApplicationPackage (handoff)
    S->>N: надсилає нейтральне сповіщення
    U->>UI: вводить PIN і відкриває Handoff
    UI->>S: просить пакет
    S->>D: читає копію та причину
    S-->>UI: показує причину, посилання на форму, документи й відповіді для копіювання
    U->>F: завершує заявку сам
    opt Job Seeker подав заявку (AC-26)
        U->>UI: позначає Application як подану
        UI->>S: передає позначку
        S->>D: зберігає дату, документи та ручний спосіб відправлення
        Note over S,D: persists ApplicationPackage (submitted), Application tracker row
        S-->>UI: показує подану Application
        Note over S,D: враховується в пошуку тієї самої посади, не входить до Trial Run
    end
    Note over U,D: Результат: вакансію не втрачено, система не робила повторної спроби
```

### Flow 6: Увімкнення Unattended Mode (US-05)

Показує AC-12, AC-25.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant D as <data-store>

    Note over U,S: Передумова: Unattended Mode вимкнено
    U->>UI: відкриває налаштування Unattended Mode
    UI->>S: просить стан Trial Run
    S->>D: рахує підтверджені Submission з Approval після останньої позначеної помилки
    D-->>S: кількість
    Note over S,D: Handoff, невдалі та непідтверджені Submission не рахуються
    alt менше ніж 20 (AC-12)
        S-->>UI: блокує ввімкнення та показує, скільки залишилося
    else 20 або більше (AC-25)
        S-->>UI: показує підтримувані системи, оцінку 80 і ліміт 5
        Note over UI,S: спочатку жодна система не дозволена
        U->>UI: дозволяє системи, вибирає межі, вводить PIN
        UI->>S: просить увімкнути режим
        S->>D: рахує Trial Run знову
        alt жодної системи не дозволено
            S-->>UI: відмовляє та просить дозволити хоча б одну
        else оцінка поза 70–100 або ліміт поза 1–10
            S-->>UI: показує дозволений діапазон, нічого не зберігає
        else усі значення правильні
            S->>D: зберігає межі, системи та час увімкнення
            Note over S,D: persists SendLimits, AllowedSystem, UnattendedMode (on)
            S-->>UI: показує, що режим увімкнено
        end
    end
    opt Job Seeker змінює список систем пізніше
        U->>UI: вводить PIN і змінює список
        UI->>S: передає новий список
        S->>D: зберігає список
        Note over S,D: persists AllowedSystem
        S-->>UI: показує новий список
    end
    Note over U,D: Результат: режим працює тільки після Trial Run і тільки для дозволених систем
```

### Flow 7: Запуск за розкладом в Unattended Mode (US-05)

Показує AC-13, AC-14, AC-29, а також AC-06, AC-17 і AC-19 в Unattended Mode.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant D as <data-store>
    participant W as <service> worker
    participant F as <external-system> форма
    participant N as <external-system> сповіщення

    Note over S,D: Запуск: розклад, Unattended Mode увімкнено
    S->>D: шукає вакансії, знайдені після ввімкнення, з достатньою оцінкою та без збігу з Blocklist
    S->>D: шукає Application, які чекають після вичерпання ліміту
    D-->>S: список, вища оцінка перша
    loop для кожної вакансії
        S->>D: перевіряє ключ ідемпотентності, один пакет на вакансію
        opt пакета ще немає
            S->>D: створює пакет і готує його за потоками 3 і 4
            Note over S,D: persists ApplicationPackage, PackageSnapshot
        end
        S->>D: перевіряє умови AC-13
        alt роботодавець у Blocklist (AC-17)
            S->>D: блокує відправлення та зберігає запис, який спрацював
            Note over S,D: persists ApplicationPackage (block reason)
        else вакансія закрита (AC-06)
            S->>D: закриває Application
            Note over S,D: persists ApplicationPackage (closed)
        else інша умова не виконана, зокрема роботодавець невідомий (AC-14, AC-19)
            S->>D: залишає для Approval і зберігає умову
            Note over S,D: persists ApplicationPackage (condition reason)
            S-->>UI: називає невиконану умову
        else денний ліміт вичерпано (AC-29)
            S->>D: залишає чекати на наступний день
            Note over S,D: persists ApplicationPackage (ready, чекає на ліміт)
            S-->>UI: показує чергу, Job Seeker може схвалити раніше
        else усі умови виконано (AC-13)
            S->>D: ставить Submission у чергу без Approval
            Note over S,D: persists Submission (queued, unattended)
        end
    end
    W->>D: бере Submission, перевіряє зупинку, режим, ліміт і паузу 2 хв
    W->>D: зберігає початок спроби
    Note over W,D: persists Submission (running), денний ліміт зменшено
    W->>F: порівнює вакансію, питання та згоди з копією
    alt вакансія закрита або щось змінилося
        W->>D: скасовує Submission і зберігає причину
        Note over W,D: persists Submission (cancelled), ApplicationPackage (closed або ready)
    else без змін
        W->>F: заповнює форму
        Note over W,F: retry 1 раз до натискання, після натискання повтору немає
        alt повтор вичерпано до натискання
            W->>D: зберігає невдачу та Handoff
            Note over W,D: persists Submission (failed), ApplicationPackage (handoff), це dead-letter
        else форма заповнена
            W->>D: перевіряє Blocklist знову та зберігає позначку
            Note over W,D: persists Submission (clicking)
            W->>F: натискає «відправити»
            F-->>W: підтвердження, а без нього діє Critical flow 2
            W->>D: зберігає результат
            Note over W,D: persists Submission (confirmed), Application tracker row
            S->>N: надсилає нейтральне сповіщення
            S-->>UI: показує, кому та що відправлено
            UI-->>U: показує запис
        end
    end
    Note over U,D: Результат: кожна розпочата Submission зменшила ліміт дня за часом Німеччини
```

### Flow 8: Зупинка всіх відправлень і відновлення (US-06)

Показує AC-15, а також AC-05 для старого Approval.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant D as <data-store>
    participant W as <service> worker
    participant F as <external-system> форма

    Note over U,W: Передумова: у черзі є Submission
    U->>UI: натискає «зупинити все», PIN не потрібен
    UI->>S: просить зупинити
    S->>D: зберігає зупинку та вимикає Unattended Mode
    Note over S,D: persists SendingControl (stopped), UnattendedMode (off)
    S->>D: скасовує Submission без Approval, які ще не почалися
    Note over S,D: persists Submission (cancelled), ApplicationPackage (ready)
    S-->>UI: показує зупинку та Submission, яка вже виконується
    W->>D: перевіряє зупинку перед кожним новим рядком
    Note over W,D: нових Submission немає через 5 с або раніше
    opt одна Submission уже виконується
        W->>F: завершує її
        W->>D: зберігає результат
        Note over W,D: persists Submission (кінцевий стан)
        S-->>UI: показує результат
    end
    U->>UI: вводить PIN і вибирає «відновити»
    UI->>S: просить чергу
    S->>D: читає схвалені Application
    S-->>UI: показує чергу та позначає Approval, старіші за 72 години
    opt Job Seeker прибирає Application з черги
        U->>UI: прибирає Application
        UI->>S: передає вибір
        S->>D: скасовує її Submission
        Note over S,D: persists Submission (cancelled), ApplicationPackage (ready)
    end
    U->>UI: підтверджує відновлення
    UI->>S: просить продовжити
    S->>D: знімає зупинку
    Note over S,D: persists SendingControl (active)
    W->>D: бере наступну Submission
    alt Approval старіший за 72 години (AC-05)
        W->>D: скасовує Submission і Approval
        Note over W,D: persists Submission (cancelled), ApplicationPackage (ready)
        S-->>UI: просить новий Approval
    else Approval чинний
        W->>F: відправляє за Critical flow 1
    end
    Note over U,D: Результат: Unattended Mode вимкнено, доки Job Seeker не ввімкне його сам
```

### Flow 9: Автоматична зупинка Unattended Mode (US-06)

Показує AC-16.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant W as <service> worker
    participant D as <data-store>
    participant N as <external-system> сповіщення

    Note over W,D: Передумова: Unattended Mode увімкнено
    alt серія невдач
        W->>D: зберігає результат Submission без Approval
        Note over W,D: persists Submission (failed або unconfirmed)
        W->>D: читає останні результати цього режиму
        Note over W,D: Handoff з причин AC-10 не рахується і не перериває серію
        opt три поспіль failed або unconfirmed
            W->>D: вимикає режим разом із причиною
            Note over W,D: persists UnattendedMode (off, reason)
        end
    else Job Seeker позначає помилку
        U->>UI: вводить PIN і позначає Submission як помилкову
        UI->>S: передає позначку
        S->>D: зберігає позначку, вимикає режим і починає Trial Run з нуля
        Note over S,D: persists Submission (marked error), UnattendedMode (off, reason)
    end
    opt режим вимкнено
        S->>D: скасовує Submission без Approval, які ще не почалися
        Note over S,D: persists Submission (cancelled), ApplicationPackage (ready)
        S->>N: надсилає нейтральне сповіщення
        S-->>UI: показує причину зупинки
        W->>D: бере далі тільки Submission з Approval
    end
    Note over U,D: Результат: після позначеної помилки потрібні 20 нових підтверджених Submission
```

### Flow 10: Blocklist і поточний роботодавець (US-07)

Показує AC-17, AC-18.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant D as <data-store>
    participant W as <service> worker

    Note over U,S: Передумова: Application готова до Approval
    U->>UI: вводить PIN і схвалює Application
    UI->>S: передає Approval
    S->>D: читає поточного роботодавця та Blocklist
    opt роботодавця не вказано і його відсутність не підтверджено (AC-18)
        S-->>UI: блокує Approval і просить указати роботодавця
        alt Job Seeker має роботодавця
            U->>UI: указує роботодавця та пов'язані компанії
        else роботодавця немає
            U->>UI: підтверджує, що його немає
        end
        UI->>S: передає відповідь
        S->>D: зберігає відповідь
        Note over S,D: persists CurrentEmployer, BlocklistEntry
        U->>UI: схвалює Application знову
        UI->>S: передає Approval
    end
    S->>S: порівнює назви без правової форми, країни та регістру
    alt назва збігається (AC-17)
        S-->>UI: блокує відправлення та показує запис Blocklist
    else назва подібна на 80% або більше (AC-17)
        S-->>UI: показує подібний запис і питає, чи це інша компанія
        opt Job Seeker підтверджує іншу компанію
            U->>UI: підтверджує
            UI->>S: передає підтвердження
            S->>D: зберігає підтвердження та ставить Submission у чергу
            Note over S,D: persists CompanyConfirmation, Submission (queued)
        end
    else збігу немає
        S->>D: ставить Submission у чергу
        Note over S,D: persists Submission (queued)
    end
    opt Submission у черзі
        W->>D: перевіряє Blocklist знову перед натисканням
        alt новий запис збігається або подібний без підтвердження
            W->>D: скасовує Submission і зберігає запис, який спрацював
            Note over W,D: persists Submission (cancelled), ApplicationPackage (ready)
            S-->>UI: показує запис Blocklist
        else збігу немає
            W->>D: продовжує за Critical flow 1
        end
    end
    Note over U,D: Результат: компанія з Blocklist не отримує Application
```

### Flow 11: Перегляд і видалення запису (US-08)

Показує AC-20, AC-22, AC-31.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant D as <data-store>

    Note over U,S: Передумова: Submission завершена
    U->>UI: вводить PIN і відкриває Application
    UI->>S: просить запис
    S->>D: шукає запис тільки в акаунті Job Seeker
    alt запис належить іншому акаунту (AC-22)
        D-->>S: нічого не знайдено
        S-->>UI: відповідає так само, як для запису, якого немає
        Note over UI,S: те саме правило діє для Approval, зупинки та всіх налаштувань
    else запис належить Job Seeker (AC-20)
        D-->>S: незмінна копія та результат
        S-->>UI: показує документи, відповіді, згоди, час, адресу форми, спосіб і результат
        Note over S,D: зміни Master CV не змінюють копію
        opt Job Seeker видаляє копії (AC-31)
            U->>UI: просить видалити копії
            UI-->>U: попереджає, що старі резервні копії бази ще містять дані
            U->>UI: підтверджує
            UI->>S: просить видалити
            S->>D: видаляє документи, відповіді та тексти згод
            Note over S,D: persists PackageSnapshot (purged), лишає компанію, посаду, дату й результат
            S-->>UI: показує короткий запис
        end
    end
    Note over U,D: Результат: пошук тієї самої посади працює і після видалення
```

### Flow 12: Та сама посада в іншій вакансії (US-09)

Показує AC-23.

```mermaid
sequenceDiagram
    autonumber
    actor U as <user>
    participant UI as <ui>
    participant S as <service>
    participant D as <data-store>

    Note over U,S: Передумова: Application готова, Job Seeker або Unattended Mode хоче її відправити
    UI->>S: передає Approval, або режим перевіряє умови
    S->>D: шукає попередні заявки цієї компанії за 180 днів
    Note over S,D: читає подані, ручні та непідтверджені, за компанією та датою
    D-->>S: попередні заявки
    S->>S: порівнює назви посад
    alt публікації вже об'єднано в одну вакансію
        S-->>UI: блокує другу Application
    else назва посади подібна на 80% або більше
        S-->>UI: показує попередню Application
        alt Job Seeker підтверджує, що це інша посада
            U->>UI: вводить PIN і підтверджує
            UI->>S: передає підтвердження
            S->>D: зберігає підтвердження та ставить Submission у чергу
            Note over S,D: persists RoleConfirmation, Submission (queued)
        else підтвердження немає
            S->>D: залишає Application без відправлення
            Note over S,D: persists ApplicationPackage (condition reason)
        end
    else подібної посади немає
        S->>D: ставить Submission у чергу
        Note over S,D: persists Submission (queued)
    end
    Note over U,D: Результат: роботодавець не отримує двох заявок на одну посаду без рішення Job Seeker
```

### Coverage

| User story | Flows | Acceptance criteria |
|---|---|---|
| US-01 | Critical flow 1, Flow 3 | AC-01: Critical flow 1; AC-02: Flow 4; AC-24, AC-27: Flow 3; AC-35: передумова Critical flow 1 і Flow 3 |
| US-02 | Critical flow 1, Critical flow 2 | AC-03, AC-04, AC-05, AC-06: Critical flow 1; AC-05 також Flow 8; AC-06 також Flow 7; AC-33: крок «вводить PIN» у кожному потоці з рішенням людини; AC-34: не є потоком |
| US-03 | Flow 4 | AC-07, AC-08, AC-09, AC-32, AC-40: Flow 4 |
| US-04 | Flow 3, Flow 5 | AC-10, AC-26: Flow 5; AC-11, AC-37, AC-39: Flow 3; AC-30: Critical flow 2 |
| US-05 | Flow 6, Flow 7 | AC-12, AC-25: Flow 6; AC-13, AC-14, AC-29, AC-36: Flow 7 |
| US-06 | Flow 8, Flow 9 | AC-15: Flow 8; AC-16: Flow 9; AC-28, AC-38: не є потоком |
| US-07 | Flow 10 | AC-17, AC-18: Flow 10; AC-19: Flow 3, Flow 7 |
| US-08 | Flow 11, Critical flow 2 | AC-20, AC-22, AC-31: Flow 11; AC-21: Critical flow 2 |
| US-09 | Flow 12 | AC-23: Flow 12 |

AC-28 не є потоком: модель повертає тільки текст, кроки у формі визначає код адаптера, а зміна налаштувань потребує PIN (ADR-0005, ADR-0006). Шляху від тексту сторінки до налаштувань немає.

AC-34 не є потоком: це заборона для програм змінювати PIN і читати документи Application (ADR-0006). AC-38 не є потоком: це дві окремі команди людини, `withdrawApplication` і `disableUnattended`.

**Доповнення до потоків (2026-12-23):**

- **Flow 3, AC-37:** після `content_changed` розклад сам починає нову підготовку. Після 3 автоматичних підготовок система робить Handoff.
- **Flow 3, AC-39:** форма системи, умови якої не підтверджено, веде до Handoff. Документи та відповіді готові.
- **Flow 4, AC-40:** видалена або змінена Verified Answer скасовує Submission у черзі та її Approval. Submission, яка вже виконується, завершується.
- **Flow 7, AC-36:** вакансія без підтвердженої кар'єрної сторінки компанії потребує Approval.

### Flagged items

Ці пункти потребують рішення поза етапом `sequences`.

- **Для spec:** форма, яку не можна прочитати під час підготовки, одразу веде до Handoff (Flow 3). AC-10 описує тільки відправлення.
- **Для spec:** чітка помилка поля після натискання веде до Handoff, а нечіткий результат лишається `unconfirmed` (Flow 5).
- **Для spec:** зупинка скасовує Submission без Approval, які ще не почалися (Flow 8, Flow 9). AC-15 описує тільки схвалені Application.
- **Закрито (AC-40):** видалена або змінена Verified Answer скасовує Approval і Submission у черзі (Flow 4).
- **Для data-model:** §5 не має окремого стану для Application, яку блокує Blocklist або яка чекає на денний ліміт. Потоки зберігають причину разом зі станом `ready`.
- **Для data-model:** нові записи, яких §5 не називає: прапорець зупинки акаунту, підтвердження іншої компанії та підтвердження іншої посади.

## 7. Deployment view

Система працює на комп'ютері Job Seeker у Docker Compose. Додається один сервіс `submitter`: той самий образ, що й `backend`, але з командою `python -m backend.apply.worker`. Він має одну репліку й не відкриває портів. Chromium запускається тільки на час читання форми або Submission.

- `submitter` отримує тільки `DATABASE_URL`. Він не отримує `.env`. Ключі, які Job Seeker зберіг у налаштуваннях у базі, він технічно може прочитати (§11).
- Процес працює не від `root`. Для цього Chromium в образі треба встановити у спільний каталог, бо зараз він лежить у каталозі `root`.
- Схему бази оновлює тільки `backend` під час запуску. `submitter` чекає, доки з'являться нові таблиці.
- Зміна правил у `backend/apply/` потребує перезапуску обох сервісів.

**Monitoring:**
- `submitter` записує в базу час останньої активності. Dashboard показує попередження, якщо запису немає понад 60 с.
- Щоденна звірка перевіряє, що кожна Submission має повний запис (spec §6). Результат видно в Stats → Run history.
- Нейтральне сповіщення в Telegram: зупинка Unattended Mode, непідтверджений результат, новий Handoff, відправлена Application.

**Scaling thresholds:**
- Одна репліка `submitter` достатня: ≤ 1 Submission одночасно і пауза ≥ 2 хв між ними. Worker тримає одне блокування PostgreSQL (advisory lock) на всю інсталяцію. Друга репліка чекає на нього і не змінює жодного рядка.
- Список Application розрахований на 500 записів (spec §6). PDF не завантажуються разом зі списком.

## 8. Crosscutting concepts

| Concept | Convention | Where defined |
|---|---|---|
| Logging | `getLogger("jobnavigator.apply")`; у журналі є тільки ідентифікатори та стани, без відповідей, компанії й тексту документів | Репозиторій + тут |
| Authentication | Наявні пароль інсталяції та акаунт. Дії зі списку в ADR-0006 потребують PIN (15 хв); запити MCP та API-ключа для них отримують відмову. «Зупинити все» PIN не потребує | ADR-0006 |
| Authorization | `AccountScoped` для кожної нової таблиці; для чужого рядка 404 (AC-22). Worker працює в `use_account(...)` власника Submission | `backend/accounts/` |
| Error handling | `HTTPException` у routes, `ValueError` у логіці; причина Handoff — код зі списку та текст для Job Seeker | Репозиторій + тут |
| ID strategy | UUID4 | `backend/models/db.py` |
| Schema changes | Ідемпотентний SQL у `run_migrations` | `backend/seed.py` |
| Time | `TIMESTAMPTZ` в UTC; день для денного ліміту — `Europe/Berlin` (AC-13). Approval діє 72 години; worker перевіряє це безпосередньо перед відправленням (AC-05) | Тут |
| Rate limiting | ≤ 1 Submission одночасно на всю інсталяцію; пауза ≥ 2 хв; зупинка й ліміти — окремо для кожного акаунту | spec §6, тут |
| Text comparison | Одна функція нормалізації для вакансії, питань і згод: без верстки, пробілів, регістру, дати публікації та номера вакансії (AC-05) | `backend/apply/domain/` |
| Company matching | Без правової форми, країни та регістру; збіг блокує, подібність ≥ 80% потребує підтвердження (AC-17). Та сама функція для AC-23 | `backend/apply/domain/` |
| Untrusted text | Prompt fence для тексту вакансії та форми. Модель повертає тільки текст і посилання на джерела; вона не викликає дій | `backend/analyzer/prompt_fence.py` |
| Tracking | PDF для Application не містять tracer links. Telemetry не отримує подій цієї функції | Тут |
| Internationalisation | Питання й формулювання німецькою та англійською; мова документів — мова вакансії | AC-09, AC-32 |
| Observability | `log_llm_call()` для підготовки; `JobRun` для фонових запусків | Репозиторій |

## 9. Architecture decisions

| # | Title | Status | Section |
|---|---|---|---|
| [0001](./adr/0001-run-submissions-in-separate-worker-container.md) | Run submissions in a separate worker container | Accepted | §4 |
| [0002](./adr/0002-use-postgresql-table-as-submission-queue.md) | Use a PostgreSQL table as the submission queue | Accepted | §4 |
| [0003](./adr/0003-freeze-approved-content-as-hashed-snapshot-in-database.md) | Freeze approved content as a hashed snapshot in the database | Accepted | §4 |
| [0004](./adr/0004-store-verified-answers-in-dedicated-tables.md) | Store Verified Answers in dedicated tables | Accepted | §4 |
| [0005](./adr/0005-use-one-adapter-per-recruitment-system.md) | Use one adapter per recruitment system | Accepted | §4 |
| [0006](./adr/0006-require-pin-unlock-for-human-only-commands.md) | Require a PIN unlock for human-only commands | Accepted | §4 |
| [0007](./adr/0007-enforce-local-only-mode-in-shared-llm-client.md) | Enforce a local-only mode in the shared LLM client | Accepted | §4 |
| [0008](./adr/0008-link-facts-to-sources-and-check-them-in-code.md) | Link facts to sources and check them in code | Accepted | §4 |
| [0009](./adr/0009-keep-application-packages-in-new-tables.md) | Keep application packages in new tables | Accepted | §4 |

The ADR files are in `docs/features/automatic-application/adr/NNNN-*.md`.

## 10. Quality requirements

Автоматичні тести використовують локальну копію форми. Жоден тест не відправляє заявку справжньому роботодавцю.

**QG-1. Правдивість**
- **When:** система готує або відправляє Application.
- **Then:** 100% Sensitive Answer мають Verified Answer; факт без джерела блокує Approval і Unattended Mode.
- **How verify:** перевірка кожного запису перед відправленням; набір тестів `facts.py` з вигаданими числами, компаніями та посадами; тест, у якому питання про дозвіл на роботу називає іншу країну або не називає жодної (AC-09).

**QG-2. Без повторів**
- **When:** зв'язок обривається або `submitter` зупиняється після натискання «відправити».
- **Then:** 0 повторів після непідтвердженого результату; Submission має стан `unconfirmed`.
- **How verify:** автоматичний тест з обривом зв'язку; примусова зупинка контейнера у стані `clicking` і перезапуск; лічильник отриманих заявок у локальній формі дорівнює 1; звірка записів Submission.

**QG-3. Контроль**
- **When:** Job Seeker зупиняє всі відправлення, а в черзі є схвалені Application.
- **Then:** нових Submission немає через ≤ 5 с; Submission, яка вже виконується, завершується і показує результат.
- **How verify:** автоматичний тест із заповненою чергою.

**Інші вимоги spec §6:**

| Aspect | Target | How verify |
|---|---|---|
| Latency p95 — підготовка Application | ≤ 5 хв з локальним AI Provider | Час від запиту до появи Application на перевірці; 20 підготовок на комп'ютері Job Seeker |
| Latency p95 — від Approval до результату Submission | ≤ 5 хв, коли черга порожня | Час у записі Submission |
| Latency p95 — список Application на перевірку | ≤ 1 с для 500 записів | Час відповіді dashboard на базі з 500 записами |
| Повнота запису | 100% Submission, копії яких Job Seeker не видалив (AC-31), мають копії документів, відповіді, згоди та результат | Щоденна звірка записів |
| Темп відправлення | ≤ 1 Submission одночасно; пауза ≥ 2 хв між ними | Час у записах Submission; тест із двома worker |

## 11. Risks and technical debt

| Risk / debt | Severity | Mitigation | Owner |
|---|---|---|---|
| Мало Employer Form: на 2026-12-23 у базі 27 вакансій у Німеччині з відомою системою добору, усі від Anthropic та OpenAI, оцінка ≤ 68 | High | Job Seeker додає німецьких роботодавців у Companies; посилання на форму можна вставити вручну; перевірити кількість перед Trial Run | Job Seeker |
| Ненадійні дані: 60 із 73 вакансій з оцінкою ≥ 80 мають job board замість роботодавця та меню сайту замість опису | High | Виправити через `/sdd:fix` до випуску Unattended Mode; `sources.py` не пропускає такі вакансії в Unattended Mode | Tech Lead |
| Dashboard без пароля відкритий у локальній мережі (порт 80) | High | PIN для рішень і перегляду чутливих даних (ADR-0006); радимо також пароль інсталяції | Job Seeker |
| Сайт блокує автоматизований браузер | Medium | Handoff без обходу; частку Handoff показує статистика; система з високою часткою не входить до Unattended Mode | Tech Lead |
| Зміна сайту ламає адаптер | Medium | Невідома структура веде до Handoff; тести на збережених сторінках; три невдачі поспіль вимикають Unattended Mode (AC-16) | Tech Lead |
| Мала локальна модель пише слабкий текст або пропускає джерело | Medium | Перевірка кодом (ADR-0008); порівняти моделі на 20 Application з Approval | Job Seeker |
| Видалені копії лишаються в резервних копіях бази | Medium | Система зберігає 5 останніх копій кожного типу, але копії `pre_upgrade_*` не мають ліміту. Екран видалення попереджає про це; Job Seeker видаляє старі `pre_upgrade_*` вручну | Tech Lead |
| Сторінка форми атакує Chromium у `submitter` | Medium | Окремий контейнер без `.env` і не від `root`; оновлювати Playwright | Tech Lead |
| Open architectural decision: умови використання Greenhouse і Personio | Open question | Resolve before `sdd:tasks`; до підтвердження система дає тільки Handoff (spec §8) | Job Seeker |
| Open architectural decision: частка форм із CAPTCHA або входом | Open question | Resolve before `sdd:implement` другого адаптера; німецьких Employer Form для вимірювання ще немає, тому строк зі spec §8 не виконано; виміряти на 30 вакансіях доданих роботодавців | Job Seeker |
| PIN, підтвердження Master CV і компаній, отримання Employer Form та обмеження джерел для Unattended Mode | Closed | AC-33–AC-37 у spec (2026-12-23) | Tech Lead |
| Open decision: затвердити `LEGAL_DISCLAIMER.md` §5 | Open question | Специфікацію job-navigator оновлено (T40). Чернетка тексту — `legal-disclaimer-draft.md`; Unattended Mode не випускати до затвердження | Job Seeker |

**Accepted debt (acceptable in v1, plan to fix later):**
- `submitter` і `backend` мають спільну роль бази, тому `submitter` може прочитати ключі AI Provider і токен Telegram з таблиці `settings`. Окрема роль з меншими правами — після першого випуску.
- Тільки два адаптери. Інші системи отримують Handoff.
- Перевірка фактів порівнює слова й числа, а не зміст (ADR-0008).

## 12. Glossary

Канонічні визначення — у [CONTEXT.md](./CONTEXT.md). Тут стислий зміст термінів, які використовує цей документ.

| Term | Meaning |
|---|---|
| Application | Пакет для однієї вакансії: Tailored CV, Cover Letter, відповіді та згоди. У коді — `ApplicationPackage`, бо таблиця `applications` є трекером |
| Approval | Рішення Job Seeker відправити точно той вміст, який він бачить |
| Blocklist | Компанії, яким система ніколи не відправляє Application |
| Employer Form | Форма заявки на сайті роботодавця, кадрової агенції або в їхній системі добору персоналу |
| Handoff | Передача Application людині з причиною та готовими документами |
| Job Seeker | Людина, від імені якої йде Application |
| Open Answer | Відповідь на відкрите питання без нових фактів; діє в одній Application |
| Send Limits | Мінімальна оцінка вакансії та денний ліміт для Unattended Mode |
| Sensitive Answer | Відповідь про дозвіл на роботу, зарплату, строк попередження, дату початку або рівень мови |
| Submission | Одна спроба передати Application через Employer Form |
| Trial Run | Серія справжніх Submission з Approval перед Unattended Mode |
| Unattended Mode | Відправлення без окремого Approval у межах Send Limits |
| Verified Answer | Відповідь або факт, які Job Seeker сам ввів або підтвердив |
| Адаптер | Модуль, який знає форму однієї системи добору персоналу (ADR-0005) |
| Копія (snapshot) | Незмінний вміст Application із SHA-256, на який посилається Approval (ADR-0003) |
| Submitter | Контейнер, який читає форми та виконує Submission (ADR-0001) |
| Трекер | Наявний список поданих заявок, таблиця `applications` (ADR-0009) |
