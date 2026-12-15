# **Технічний план модифікації JobNavigator**

Архітектурне рішення зафіксовано

Пропоную розвивати JobNavigator як окремий продукт на базі fork, а не створювати нову систему з нуля. GitHub repo: https://github.com/vesaias/JobNavigator

Робоча назва проєкту: **JobNavigator DE**.

Ціль — локальна AI-платформа для пошуку IT-вакансій у Німеччині, яка агрегує всі визначені джерела, аналізує вакансії, готує індивідуальні CV німецькою або англійською та передає заявки на ручне підтвердження.

Основні принципи:

- Local-first: персональні дані та документи зберігаються локально.
- Source-independent: кожен сайт підключається окремим адаптером.
- AI-assisted, human-approved: AI готує заявку, людина підтверджує відправлення.
- Incremental development: не переписуємо існуючі компоненти без необхідності.
- Auditable: кожна вакансія, зміна CV та заявка мають історію.

## **1. Поточна архітектура JobNavigator**

Важливе уточнення після перевірки актуального репозиторію: зараз основна гілка вже містить версію 3.1, а не старішу версію, яку ми розглядали раніше.

У ній вже є:

| Компонент  | Поточна реалізація                   |
| ---------- | ------------------------------------ |
| Backend    | Python 3.12, FastAPI                 |
| ORM        | SQLAlchemy                           |
| Database   | PostgreSQL 16                        |
| Scraping   | Playwright, JobSpy, ATS handlers     |
| Scheduling | APScheduler                          |
| Frontend   | React 18, Vite                       |
| AI         | LM Studio, Ollama та cloud providers |
| Documents  | PDF, DOCX                            |
| Deployment | Docker Compose                       |
| Browser    | Chrome Extension                     |

Підтримуються 13 ATS handlers, JobSpy для LinkedIn, Indeed та Google Jobs, а також інші інтеграції. Це хороша база для розширення.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



**Що не потрібно розробляти заново**

&#x20;Job dashboard

&#x20;PostgreSQL storage

&#x20;AI scoring

&#x20;CV tailoring

&#x20;Application tracking

&#x20;Chrome autofill

**Що потрібно розробити**

- Німецькі job-board adapters.
- Єдиний реєстр джерел.
- Налаштування німецького ринку.
- Багатомовний CV workflow.
- Approval workflow для заявок.
- Додаткові правила пошуку IT-позицій.

## **2. Цільова архітектура**

Я рекомендую додати окремий шар German Job Sources, не змінюючи базовий механізм JobNavigator.

**Job Sources Registry**

URL · Source type · Enabled · Schedule · Search parameters

**Native API**

Arbeitsagentur, ATS

**Scraper adapters**

Indeed, StepStone, Jobware

**Generic HTML**

Статичні сторінки

**Playwright**

JavaScript-driven sites

**Normalization & Deduplication**

Єдина модель вакансії, URL identity, company/title matching

**AI Processing — LM Studio**

Classification · Matching · Salary · Language · Seniority

**CV & Application Generator**

German CV / English CV · Cover Letter · Form Answers

**Human Approval Dashboard**

Review → Approve → Browser Autofill → Submit manually

### **Принцип реалізації адаптерів**

Не робити окрему бізнес-логіку для кожного сайту.

Створити спільний контракт:

```
class JobSourceAdapter:    async def search(self, criteria):        ...    async def fetch_details(self, job_url):        ...    async def health_check(self):        ...    def normalize(self, raw_job):        ...
```

Кожен адаптер повертає однакову структуру вакансії.

Додатково:

- `source_id`
- `external_job_id`
- `original_url`
- `canonical_url`
- `first_seen_at`
- `last_seen_at`
- `last_checked_at`
- `content_hash`
- `scrape_status`

Це дозволить змінювати реалізацію scraper без змін у dashboard та AI.

## **3. Реєстр усіх джерел**

Я б підключав джерела в такому порядку.

| Група       | Джерела                                  | Реалізація                    |
| ----------- | ---------------------------------------- | ----------------------------- |
| Core        | Arbeitsagentur, Indeed, StepStone        | Спеціалізовані adapters       |
| Core        | LinkedIn, Xing                           | Існуючі механізми + перевірка |
| General     | Jobware, Monster, BackInJob              | Окремі adapters               |
| General     | Kalaydo, Karrieresprung, Stellenanzeigen | Generic / custom              |
| General     | 1A, AktuelleJobs, FinestJobs, JobsInTown | Generic / custom              |
| General     | Jobs.de, JobStairs, MapMeo, MeineStadt   | Generic / custom              |
| General     | Stellenanbieter, Yourfirm                | Generic / custom              |
| Aggregators | Google Jobs, Kimeta, MetaJob             | Окремі adapters               |
| IT          | iBusiness Jobs                           | Спеціалізований adapter       |
| Other       | BankJob, Chemie, Handwerkerjobs          | Generic / custom              |
| Other       | Hotelcareer, Ingenieurcenter, Pharmajobs | Generic / custom              |

**Важливе рішення:** не використовувати один scraper для всіх сайтів.

Кожен сайт повинен мати свій профіль:

```
id: jobware
name: Jobware
enabled: true
adapter: jobware
country: DE
language: de
category: general
schedule: "0 */6 * * *"
```

Це лише приклад конфігурації, не готовий формат поточної системи.

### **Особливі випадки**

- Arbeitsagentur: насамперед перевірити офіційний API та умови його використання.
- Indeed і StepStone: перевірити доступність дозволених способів пошуку, не будувати систему на обході захисту.
- Google Careers: окремо перевірити актуальність URL та доступність сторінок.
- Kimeta і MetaJob: перевірити, чи не дублюють вони вакансії, отримані з першоджерел.
- Xing та LinkedIn: зберегти існуючу інтеграцію, не робити її критичною залежністю.

Для всіх сайтів потрібні rate limits, retries, backoff та контроль помилок. Якщо сайт вимагає CAPTCHA або авторизацію, яку адаптер не підтримує, він має повідомити про це, а не намагатися обходити обмеження.

## **4. Профіль пошуку IT-вакансій**

Тут я б не обмежувався ключовими словами. Потрібен структурований профіль.

### **Професійні напрямки**

| Напрямок                | Пошукові назви                                |
| ----------------------- | --------------------------------------------- |
| Technical Leadership    | Technical Lead, Tech Lead                     |
| Architecture            | Solution Architect, Software Architect        |
| Engineering Management  | Engineering Manager, Head of Engineering      |
| Microsoft Ecosystem     | Dynamics 365 Lead, Business Central Developer |
| Power Platform          | Power Platform Architect, Power Platform Lead |
| Project Management      | IT Project Manager, Program Manager           |
| Enterprise Applications | ERP Architect, Business Applications Lead     |

### **Фільтри**

- Географія: Germany, Hessen, Bayern.
- Модель роботи: Remote, Hybrid, On-site.
- Мова: German, English.
- Seniority: Senior, Lead, Manager, Architect.
- Employment: Permanent, Contract.
- Зарплата: configurable minimum/maximum.
- Робоча мова вакансії.
- Work authorization requirements.

Окремо зробити словник синонімів англійською та німецькою:

```
search_terms:
  technical_lead:
    - Technical Lead
    - Technischer Leiter
    - Tech Lead
    - Technical Team Lead

  solution_architect:
    - Solution Architect
    - Lösungsarchitekt
    - IT-Architekt

  business_central:
    - Business Central Developer
    - Dynamics 365 Business Central
    - BC AL Developer
    - AL Entwickler
```

### **AI scoring**

Пропоную п'ять незалежних оцінок:

| Критерій                       | Вага |
| ------------------------------ | ---- |
| Technical skills               | 30%  |
| Experience / Seniority         | 25%  |
| Leadership / Management        | 20%  |
| Language compatibility         | 10%  |
| Salary / Location / Work model | 15%  |

Формула:

\\[ Score = \sum\_{i=1}^{5} Weight_i \times Rating_i \\]

Крім загального балу, AI повинен показувати причини оцінки та конкретні вимоги, яких бракує.

Необхідно також розрізняти відсутність інформації в резюме та реальну відсутність навички.

## **5. AI та резюме**

Це один із найважливіших модулів.

### **Структура документів**

**Master CV**

Єдине джерело достовірної інформації про досвід, навички, освіту та проєкти

**German CV**

DE

Lebenslauf

**English CV**

EN

Resume

**Job-specific Documents**

Окремі версії CV та Cover Letter для кожної вакансії

### **Workflow генерації**

1. AI отримує вакансію.
2. Аналізує Job Description.
3. Визначає мову вакансії.
4. Визначає, яке базове CV краще використовувати.
5. Формує список релевантних компетенцій.
6. Адаптує опис досвіду.
7. Генерує Cover Letter.
8. Порівнює результат із Master CV.
9. Перевіряє фактичну достовірність.
10. Зберігає версію для перевірки.

**Критично:** Master CV ніколи не редагується AI. Зміни відбуваються тільки в копіях.

Також рекомендую зберігати джерело кожного факту в адаптованому CV, щоб можна було перевірити, звідки AI взяв конкретне твердження.

## **6. Approval workflow**

Автоматичне відправлення вимкнене. Навіть якщо форма технічно заповнена, фінальне підтвердження залишається за тобою.

1. **New Job**

   Вакансія знайдена та нормалізована.
2. **AI Analysis**

   Score, відповідність, зарплата, ризики.
3. **Documents Ready**

   CV та Cover Letter згенеровані.
4. **Pending Approval**

   Перевірка документів і відповідей на питання.
5. **Approved**

   Користувач підтверджує конкретну заявку.
6. **Browser Autofill**

   Chrome Extension заповнює форму.
7. **Manual Submit**

   Ти перевіряєш і відправляєш заявку.
8. **Applied**

   Зберігається дата, URL, документи та історія.

Додатково перед Submit потрібна перевірка:

- чи не подавався ти вже на цю вакансію;
- чи актуальна вакансія;
- чи правильні документи;
- чи правильні контактні дані;
- чи не з'явилися нові обов'язкові питання.

## **7. План реалізації за етапами**

Я б розділив роботу на сім етапів.

| Етап | Завдання                | Результат               |
| ---- | ----------------------- | ----------------------- |
| 0    | Fork, аудит, baseline   | Робочий JobNavigator    |
| 1    | Job Sources Registry    | Управління джерелами    |
| 2    | German adapters         | Підключені сайти        |
| 3    | IT Search Profile       | Спеціалізований пошук   |
| 4    | German/English CV       | Багатомовні документи   |
| 5    | Approval workflow       | Контроль заявок         |
| 6    | QA, performance, backup | Готова локальна система |

### **Деталізація**

**Етап 0 — Baseline**

- Fork у власний GitHub.
- Зафіксувати версію 3.1.
- Запустити Docker Compose.
- Перевірити всі існуючі функції.
- Зробити backup.
- Підключити LM Studio.

**Етап 1 — Sources Registry**

- Таблиця джерел.
- Enable/disable.
- URL та тип адаптера.
- Schedule.
- Статус останнього запуску.
- Кількість знайдених вакансій.
- Помилки scraper.
- Ручний запуск.

**Етап 2 — Scrapers**

Розробляти окремими групами:

1. Arbeitsagentur + StepStone.
2. Jobware + Monster + BackInJob.
3. Xing + інші загальні джерела.
4. Kimeta + MetaJob.
5. Спеціалізовані IT та інші галузеві портали.
6. Решта джерел.

Кожен адаптер повинен мати integration tests із зафіксованими HTML fixtures та перевіркою нормалізації.

**Етап 3 — IT Search Profile**

- Job title dictionary.
- Skill dictionary.
- Geography.
- Salary.
- Remote/hybrid.
- Language.
- Seniority.
- Matching report.

**Етап 4 — CV**

- Master CV.
- DE/EN.
- Персоналізація.
- PDF/DOCX.
- Cover Letter.
- Контроль достовірності.

**Етап 5 — Approval**

- Стани заявок.
- Review screen.
- Browser autofill.
- Manual submit.
- Application history.

**Етап 6 — QA**

- Scraper reliability.
- Deduplication.
- AI output validation.
- Backup/restore.
- Security.
- Performance.

Моя рекомендація — не підключати всі джерела одним великим комітом. Кожен адаптер має бути незалежним, протестованим і мати власний статус працездатності.

## **8. Локальне розгортання на Mac**

Залишаємо Docker Compose із PostgreSQL, backend і frontend.

**Локальна інфраструктура**

Docker Desktop

Local

JobNavigator Backend

FastAPI

PostgreSQL

Local volume

Playwright

Browser automation

LM Studio

Mac host

Chrome Extension

Local browser

### **Конфігурація LM Studio**

використовується при потребі, але буде підключено використання підписки на:
- claude 
- chatgpt
- gemini

```
LMSTUDIO_BASE_URL=http://host.docker.internal:1234/v1
```

Це адреса для доступу з Docker-контейнера до LM Studio на Mac. Потрібно також увімкнути Local Server у LM Studio та перевірити доступність API.

Рекомендую розділити моделі:

| Операція           | Модель             |
| ------------------ | ------------------ |
| Job classification | Small local LLM    |
| Initial scoring    | Small local LLM    |
| Full job analysis  | Stronger local LLM |
| CV tailoring       | Stronger local LLM |
| Cover Letter       | Stronger local LLM |
| Form answers       | Small local LLM    |

Вибір конкретних моделей зробимо після тестування на реальних вакансіях і твоєму CV.

### **Безпека**

- Dashboard доступний тільки через localhost.
- PostgreSQL не відкривається в локальну мережу без потреби.
- CV та персональні дані не передаються зовнішнім сервісам.
- Telemetry вимкнена.
- Резервні копії зашифровані.
- API keys не потрапляють у Git.

JobNavigator вже підтримує локальні LM Studio та Ollama, а також Docker volumes для збереження даних.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



## **9. Критерії готовності**

Я б вважав першу повноцінну версію готовою, коли:

| Критерій                   | Ціль                         |
| -------------------------- | ---------------------------- |
| Підключені джерела         | Усі 25+                      |
| Успішне отримання вакансій | ≥95% у контрольованих тестах |
| Deduplication              | Немає очевидних повторів     |
| AI scoring                 | Пояснюваний результат        |
| CV generation              | DE + EN                      |
| Application approval       | 100% заявок                  |
| Автоматичний Submit        | Вимкнений                    |
| Локальне зберігання        | 100% основних даних          |
| Backup/restore             | Перевірений сценарій         |

Показник 95% — ціль для доступних і стабільних джерел, а не гарантія доступності сайтів третіх сторін.

## **10. Як організувати GitHub development**

Структура власного форку:

```
JobNavigator-DE/
│
├── backend/
│   ├── existing/
│   ├── sources/
│   │   ├── arbeitsagentur/
│   │   ├── stepstone/
│   │   ├── jobware/
│   │   ├── monster/
│   │   ├── indeed/
│   │   └── ...
│   │
│   ├── german_market/
│   │   ├── job_titles/
│   │   ├── skills/
│   │   ├── salary/
│   │   └── language/
│   │
│   └── application/
│       ├── approval/
│       └── validation/
│
├── frontend/
│   └── existing dashboard
│
├── extension/
│   └── existing Chrome extension
│
├── config/
│   ├── sources/
│   └── search_profiles/
│
├── tests/
│   ├── adapters/
│   ├── normalization/
│   └── application/
│
└── docker-compose.yml
```

Це цільова логічна структура. Перед створенням папок потрібно перевірити реальну структуру оригінального репозиторію, щоб не дублювати вже існуючі модулі.

### **Git strategy**

- `upstream`: оригінальний JobNavigator.
- `origin`: твій fork.
- `main`: стабільна версія.
- `develop`: інтеграція змін.
- `feature/german-sources`
- `feature/it-search-profile`
- `feature/bilingual-cv`
- `feature/application-approval`

Важливо періодично підтягувати upstream changes, щоб не втратити майбутні покращення оригінального проєкту.

## **11. Перший практичний крок**

Я б не починав одразу з написання scraper-ів.

Спочатку потрібно зробити **Repository Technical Audit**.

Для цього треба:

1. Клонувати JobNavigator.
2. Перевірити всі існуючі adapters.
3. Знайти точні точки розширення scraper engine.
4. Перевірити SQLAlchemy models та міграції.
5. Перевірити AI provider abstraction.
6. Перевірити механізм генерації PDF/DOCX.
7. Знайти місце для інтеграції approval workflow.
8. Скласти конкретний список файлів, які потрібно змінити.

Репозиторій: [JobNavigator — GitHub](https://github.com/vesaias/JobNavigator?utm_source=chatgpt.com).

**Початковий prompt для Codex / Claude Code:**

# JobNavigator DE — Repository Audit

You are acting as a Senior Software Architect and Python/React Technical Lead.

## Objective

Audit the existing JobNavigator repository and prepare an implementation plan for a German IT Job Search platform.

Repository: [https://github.com/vesaias/JobNavigator](https://github.com/vesaias/JobNavigator)

We intend to fork and extend the existing project. Do not rewrite the application.

## Target requirements

1. Support all configured German job sources, including Arbeitsagentur, Indeed, StepStone, Jobware, Monster, BackInJob, Kalaydo, Karrieresprung, Stellenanzeigen, Xing, LinkedIn, and the additional sources listed in the project requirements.
2. Introduce a consistent job source adapter architecture.
3. Support German and English CV generation.
4. Use LM Studio as the primary local LLM provider.
5. Introduce a strict human approval workflow before job applications are submitted.
6. Run locally using Docker Compose on macOS.

## Sources to be used in the JobNavigatorDE

- https://arbeitsagentur.de/jobsuche – Arbeitsagentur Jobbörse – федеральна біржа праці. Усі можливі вакансії, понад мільйон їх.
- https://indeed.com – Indeed – великий агрегатор вакансій. Намагаються автоматично вибирати позиції під профіль користувача.
- https://jobware.de – Jobware – фокус на управлінцях та висококваліфікованих фахівцях. Гарантують відповідь на кожне резюме.
- https://monster.de – Monster – найстаріший проект у німецькому інтернеті. Орієнтація не є міжнародним пошуком роботи.
- https://stepstone.de – Stepstone – ще один солідний проект з фокусом на фахівцях. Також багато міжнародних вакансій.
 
### Важливі:
- https://backinjob.de – BackInJob
- https://kalaydo.de – Kalaydo
- https://karrieresprung.de/jobs — Karrieresprung
- https://stellenanzeigen.de – Stellenanzeigen
- https://xing.com/jobs – Xing Jobs
 
### Різні
- https://1a-stellenmarkt.de – 1A-Stellenmarkt
- https://aktuellejobs.de – AktuelleJobs
- https://finest-jobs.com – FinestJobs
- https://jobsintown.de – JobsInTown
- https://jobs.de – JobS
- https://jobstairs.de – JobStairs
- https://mapmeo.com – MapMeo
- https://jobs.meinestadt.de – MeineStadt
- https://stellenanbieter.de – Stellenanbieter
- https://yourfirm.de – Yourfirm
 
### Агрегатори
- https://careers.google.com/jobs — Google Careers
- https://kimeta.de – Kimeta
- https://metajob.de/jobsuche – MetaJob
 
### Для пошуку роботи у певному секторі 
- https://bankjob.de – BankJob – банки та фінанси.
- https://chemie.de/jobs – Chemie – хімічна промисловість.
- https://handwerkerjobs.de – Handwerkerjobs – ремісники, ремонтники, будівельні спеціальності.
- https://hotelcareer.de – Hotelcareer – готельний бізнес, туризм, гастрономія.
- https://ibusiness.de/jobs – iBusiness – IT-шники.
- https://ingenieurcenter.de – INGENIEURCENTER – інженерні вакансії.
- https://pharmajobs.com – Pharmajobs – фармацевтика.

## Audit tasks

1. Analyze the complete repository structure.
2. Identify existing scraping adapters and their interfaces.
3. Identify existing job source configuration and scheduling.
4. Analyze database models and migration strategy.
5. Analyze AI provider abstractions and LM Studio integration.
6. Analyze resume parsing, tailoring and document export.
7. Analyze Chrome extension autofill functionality.
8. Identify existing application workflow and possible approval extension points.
9. Analyze logging, error handling, retries and scraper health monitoring.
10. Identify security and privacy risks.

## Required output

Create:

- ARCHITECTURE_AUDIT.md
- EXISTING_COMPONENTS.md
- GERMAN_SOURCES_MATRIX.md
- DATABASE_CHANGE_PROPOSAL.md
- IMPLEMENTATION_ROADMAP.md
- RISKS_AND_DEPENDENCIES.md

For every proposed modification, specify:

- Existing file/module.
- Required change.
- Whether a new module is necessary.
- Dependencies.
- Tests required.

## Important constraints

- Do not modify application code during this audit.
- Do not invent existing modules or interfaces.
- Do not replace working functionality without justification.
- Prefer extending existing abstractions.
- Do not implement scraping by bypassing authentication, CAPTCHA or anti-bot protections.
- Respect source website terms and access policies.
- Preserve all existing functionality.
- Keep all personal data local.
- Do not allow automatic application submission.

The result must be a practical implementation blueprint, not a generic architecture document.

**Моя порада:** спочатку дай цьому завданню пройти аудит репозиторію. Після отримання результату ми зможемо скласти точний implementation backlog із файлами, змінами, залежностями та тестами. Це дозволить розробляти поступово, не зламавши вже готовий JobNavigator.