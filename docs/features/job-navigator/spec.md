---
status: approved
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
clarify_pass: true
feature_size: "XL"
---

# Spec — job-navigator

> **Glossary:** [CONTEXT](./CONTEXT.md)
> **Reference module / docs / channels used:** `description.md` (baseline plan), researcher agent (competitive analysis), devils-advocate agent (failure-mode hunt).

## 1. Context

Один IT-фахівець рівня Technical Lead / Solution Architect активно шукає роботу в Німеччині. Зараз він перевіряє 25+ німецьких job-бордів вручну, адаптує резюме для кожної вакансії самостійно та відстежує заявки в електронних таблицях. Цей ручний процес займає години щодня і пропускає позиції.

Пошук роботи йде зараз. IT-ринок Німеччини має цикли найму 2–4 тижні. Кожен пропущений день — це пропущені вакансії. Ручний пошук по 25+ сайтах не масштабується для одного фахівця.

Підхід: зробити форк JobNavigator v3.1 (open-source платформа на Python/FastAPI + React) та розширити її німецькими адаптерами джерел, хмарно-гібридним AI для скорингу та генерації CV, і workflow людського схвалення. Конкурентний аналіз підтверджує: жоден продукт не поєднує 25+ німецьких бордів, локальне збереження Master CV та обов'язкове людське схвалення. Найсильніший ризик — час до MVP перевищує вікно пошуку — мітигується використанням upstream-кодобази як стартової точки замість побудови з нуля.

Baseline: description.md. Upstream JobNavigator v3.1 заявляє наявність скрапінгу, AI-скорингу, CV-тейлорингу та Chrome-розширення. Ці можливості не перевірені — Stage 0 (fork + аудит) є першим бар'єром.

## 2. Goals

- Агрегувати IT-вакансії з 25+ німецьких job-бордів в єдиний dashboard, щоб Job Seeker бачив усі можливості в одному місці.
- Генерувати адаптовані CV (німецькою та англійською) із супровідними листами, щоб Job Seeker подавав заявки з документами, які відповідають конкретній вакансії.
- Забезпечити людське схвалення перед кожною подачею заявки, щоб жодна заявка не пішла без перевірки.
  - **Замінено 2026-12-23 для Employer Form:** в Unattended Mode система відправляє Application без Approval у межах Send Limits. Правила — [automatic-application](../automatic-application/spec.md) §1, AC-12–AC-14, AC-25.

## 3. Non-goals

- **Багатокористувацька підтримка** — система для одного Job Seeker. Немає автентифікації, облікових записів або ізоляції даних. Причина: це персональний інструмент.
  - **Замінено 2026-12-23:** інсталяція може мати кілька акаунтів, дані кожного акаунту ізольовані ([automatic-application](../automatic-application/spec.md) AC-22).
- **Автоматична подача заявок** — кожна заявка проходить через ручну перевірку та ручне відправлення. Причина: помилка у заявці може зіпсувати репутацію.
  - **Замінено 2026-12-23 для Employer Form:** система може відправити Application після Approval або в Unattended Mode ([automatic-application](../automatic-application/spec.md) §1). Для LinkedIn, Indeed і StepStone правило чинне.
- **Побудова нової платформи з нуля** — ми робимо форк та розширюємо JobNavigator v3.1. Причина: upstream вже має базову інфраструктуру.
- **Мобільний або хмарний деплоймент** — система працює локально на macOS через Docker Compose. Причина: персональні дані залишаються на машині.
- **Browser Autofill у MVP** — Chrome-розширення для заповнення форм (US-06) не входить до MVP. Причина: потребує окремого релізного циклу та Chrome Web Store review.

## 4. User stories

### US-01: Manage job sources
**As a** Job Seeker
**I want** налаштовувати, вмикати/вимикати та контролювати стан німецьких job-бордів
**So that** я контролюю, звідки надходять вакансії, та бачу, які адаптери працюють

### US-02: Search for IT jobs
**As a** Job Seeker
**I want** шукати по всіх увімкнених джерелах зі структурованими фільтрами (посада, навички, географія, зарплата, мова, рівень)
**So that** я бачу тільки релевантні вакансії, а не весь потік

### US-03: Review scored jobs
**As a** Job Seeker
**I want** бачити AI-оцінені вакансії, відсортовані за релевантністю з поясненням оцінки
**So that** я витрачаю час на найкращі збіги, а не на ручну фільтрацію

### US-04: Generate tailored documents
**As a** Job Seeker
**I want** отримати адаптований CV та супровідний лист для обраної вакансії
**So that** мої документи відповідають конкретній позиції і мені не потрібно писати їх вручну

### US-05: Approve applications
**As a** Job Seeker
**I want** переглянути та схвалити підготовлений пакет документів перед подачею
**So that** жодна заявка з помилками не піде роботодавцю

### US-06: Autofill application forms
**As a** Job Seeker
**I want** використовувати браузерне розширення для заповнення форм схваленими даними
**So that** мені не потрібно вручну копіювати інформацію у форми на сайтах

### US-07: Track applications
**As a** Job Seeker
**I want** бачити історію та статус всіх заявок
**So that** я знаю, куди я вже подавався, і не подаюся двічі

### US-08: Maintain Master CV
**As a** Job Seeker
**I want** керувати своїм канонічним резюме як єдиним джерелом правди
**So that** всі згенеровані CV базуються на актуальних і достовірних даних

### US-09: Deduplicate jobs
**As a** Job Seeker
**I want** бачити унікальні вакансії незалежно від кількості джерел
**So that** я не витрачаю час на дублікати і не подаюся на ту саму позицію двічі

### US-10: Monitor adapter health
**As a** Job Seeker
**I want** бачити статус кожного адаптера (працює, зламаний, обмежений)
**So that** я знаю, коли джерело перестало давати результати, і можу реагувати

## 5. Acceptance criteria

### AC-01 (US-02) — happy path
**Given** Job Seeker має увімкнені Job Source з працюючими адаптерами
**When** Job Seeker запускає пошук з фільтрами Search Profile
**Then** система повертає нормалізовані вакансії з усіх увімкнених джерел, відсортовані за датою або AI-оцінкою

### AC-02 (US-04) — happy path
**Given** Job Seeker обрав вакансію та має завантажений Master CV
**When** Job Seeker запитує генерацію документів для цієї вакансії
**Then** система автоматично визначає мову вакансії, створює Tailored CV та Cover Letter цією мовою, і кожен факт у Tailored CV має джерело в Master CV. Job Seeker може змінити мову документів перед генерацією. Для двомовних вакансій система за замовчуванням обирає німецьку

### AC-03 (US-05) — happy path
**Given** Job Seeker має підготовлену Application зі статусом "Documents Ready"
**When** Job Seeker переглядає документи та натискає "Approve"
**Then** система позначає Application як "Approved" і робить її доступною для Browser Autofill

Application має такі статуси: Draft → Documents Ready → Approved → Applied. Job Seeker може перевести Application у Withdrawn з будь-якого статусу, крім Applied

### AC-04 (US-01) — error
**Given** Job Seeker додає новий Job Source
**When** Job Seeker вводить невалідну конфігурацію (порожній URL або непідтримуваний тип адаптера)
**Then** система блокує збереження та показує Job Seeker, що саме потрібно виправити

### AC-05 (US-04) — error
**Given** Job Seeker обрав вакансію, але не завантажив Master CV
**When** Job Seeker запитує генерацію документів
**Then** система блокує генерацію та повідомляє Job Seeker, що спочатку потрібно завантажити Master CV

### AC-06 (US-08) — authorization
**Given** система генерує Tailored CV за допомогою AI Provider
**When** процес генерації намагається змінити вміст Master CV
**Then** система блокує зміну і зберігає Master CV без змін — Master CV є read-only для всіх автоматизованих процесів

### AC-07 (US-06) — authorization
**Given** Job Seeker має Application зі статусом відмінним від "Approved"
**When** Job Seeker намагається використати Browser Autofill для цієї Application
**Then** система блокує Autofill та повідомляє Job Seeker, що Application повинна бути схвалена

### AC-08 (US-07) — domain invariant
**Given** Job Seeker вже подав заявку на певну вакансію (Application має статус "Applied")
**When** Job Seeker намагається створити нову Application для тієї самої вакансії
**Then** система блокує дію та показує існуючу Application з датою подачі

### AC-09 (US-09) — domain invariant
**Given** система отримує вакансію з нового Job Source
**When** вакансія вже існує в базі від іншого джерела
**Then** система об'єднує записи в один Job із переліком усіх джерел, а не створює дублікат. Дедуплікація працює у два етапи: 1) точний збіг за Content Hash; 2) якщо Content Hash не збігається — нечіткий збіг за нормалізованою назвою компанії та назвою посади (≥80% подібності). URL не є обов'язковим критерієм, бо різні джерела мають різні URL

### AC-10 (US-04) — cross-context
**Given** Job Seeker обрав вакансію для генерації документів
**When** ця вакансія не оновлювалась з джерела довше ніж 7 днів
**Then** система попереджає Job Seeker, що вакансія може бути неактуальною, та пропонує перевірити джерело перед генерацією

### AC-11 (US-03) — cross-context
**Given** AI Provider (хмарний або локальний) тимчасово недоступний
**When** Job Seeker відкриває список вакансій
**Then** система показує вакансії без AI-оцінки та повідомляє Job Seeker, що скоринг тимчасово недоступний

### AC-12 (US-10) — happy path
**Given** Job Seeker відкриває Source Registry
**When** один або більше адаптерів мали помилки під час останнього запуску
**Then** система показує статус кожного адаптера (працює / помилка / обмежений) з часом останнього успішного запуску та описом помилки

### AC-13 (US-01) — happy path
**Given** Job Seeker відкриває Source Registry
**When** Job Seeker додає, редагує, вмикає або вимикає Job Source з валідною конфігурацією
**Then** система зберігає зміни та Source Registry показує оновлений статус Job Source

### AC-14 (US-08) — happy path
**Given** Job Seeker відкриває секцію Master CV
**When** Job Seeker завантажує або редагує Master CV
**Then** система зберігає нову версію та показує підтвердження

## 6. Non-functional requirements

| Aspect | Target | Measurement |
|---|---|---|
| Latency p95 — пошук вакансій | ≤ 5000 ms (агрегація з кешу; повний скрапінг — фонова задача) | Час відповіді dashboard |
| Latency p95 — генерація CV | ≤ 60 s (хмарний AI) / ≤ 120 s (локальний AI) | Час від запиту до готового документа |
| Latency p95 — AI-скоринг одної вакансії | ≤ 10 s (хмарний) / ≤ 30 s (локальний) | Час обробки в черзі скорингу |
| Deduplication accuracy | ≥ 90% дублікатів розпізнано | Ручна перевірка вибірки з 100 вакансій |
| Factual accuracy — Tailored CV | 100% фактів мають джерело в Master CV; для Application також у Verified Answer (замінено 2026-12-23, [automatic-application](../automatic-application/spec.md) AC-02) | Автоматична звірка + людська перевірка при Approval |
| Adapter uptime | ≥ 95% адаптерів працюють без помилок протягом тижня. Якщо адаптер падає нижче 95%, система показує попередження у Source Registry | Health check dashboard |
| Cloud AI budget | ≤ $50 / місяць | Моніторинг витрат API providers |

## 6.1 Security / privacy

- **Data classification:** confidential — система обробляє персональні дані (ім'я, адреса, телефон, досвід роботи, освіта).
- **Personal data touched:** Master CV (повні персональні дані), Tailored CV (адаптована копія), Cover Letter (контактні дані + мотивація), Search Profile (бажані позиції та зарплата).
- **AuthZ/AuthN impact:** немає — один користувач, доступ тільки через localhost. Єдиний auth-бар'єр: Master CV є read-only для AI-процесів.
- **Abuse cases:**
  - AI-галюцінація у CV: система звіряє кожен факт у Tailored CV з Master CV перед Approval; факти без джерела позначаються.
  - Витік персональних даних через хмарний AI: Job Seeker контролює, які дані надсилаються хмарному провайдеру; конфігурація визначає межі.
  - API-ключі у коді: ключі зберігаються в змінних середовища, .env не потрапляє в git.
  - Scraper IP-бан: rate limits та backoff на кожному адаптері; якщо сайт блокує — адаптер повідомляє, а не обходить захист.
- **Data boundary (cloud AI):** до хмарного AI Provider надсилаються тільки тексти вакансій та ключові слова навичок. Вміст Master CV залишається на локальній машині. Генерація CV та Cover Letter працює на локальному LLM.
- **Security review:** Required — система обробляє confidential PII та надсилає дані зовнішнім AI-провайдерам.

## 7. Metrics / KPIs

- **Job Source підключено** — baseline: 0, target: ≥ 5 ключових (Arbeitsagentur, Indeed, StepStone, Jobware, Monster) протягом 4 тижнів; ≥ 25 протягом 3 місяців.
- **Вакансій знайдено на тиждень** — baseline: 0, target: ≥ 200 релевантних IT-вакансій на тиждень (після підключення 5+ джерел). "Релевантні" = вакансії, які відповідають хоча б одному активному Search Profile.
- **Applications підготовлено на тиждень** — baseline: 0, target: ≥ 10 на тиждень протягом 6 тижнів після MVP (з Tailored CV + Cover Letter).
- **Factual accuracy — Tailored CV** — baseline: 0%, target: 100% після Approval. Система позначає факти без джерела у Master CV під час генерації. Job Seeker виправляє позначені факти під час Approval. Жоден галюцінований факт не проходить через Approval.
- **Час від вакансії до готової Application** — baseline: 2–4 години (вручну), target: ≤ 15 хвилин протягом 6 тижнів після MVP (з AI-генерацією + людською перевіркою).

## 8. Open questions

- [ ] Які функції upstream JobNavigator v3.1 реально працюють? Default now: всі заявлені функції працюють (оптимістичний baseline). Fallback: якщо Stage 0 аудит показує, що форк не є життєздатним, переглянути підхід перед design. — owner: Job Seeker, due: before sdd:design (Stage 0 audit)
- [ ] Який місячний бюджет на хмарний AI? Default now: $50/місяць. — owner: Job Seeker, due: before sdd:tasks
- [ ] Які локальні LLM-моделі використовувати для класифікації та скорингу? Default now: визначити під час Stage 0 тестування. — owner: Job Seeker, due: before sdd:implement
- [ ] Чи потрібен German DIN 5008 формат для Lebenslauf? Default now: так, стандартний німецький формат. — owner: Job Seeker, due: before sdd:design
