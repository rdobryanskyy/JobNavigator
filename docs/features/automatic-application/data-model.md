---
status: Draft
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: "M"
---

# Data model — automatic-application

Модель додає 10 таблиць, по дві колонки в `companies` і `resumes` та одне одноразове копіювання даних. Таблиця `applications` не змінюється: вона лишається трекером (ADR-0009).

## ER diagram

```mermaid
erDiagram
    accounts ||--o| apply_settings : "має"
    accounts ||--o{ verified_answers : "має"
    accounts ||--o{ blocklist_entries : "має"
    accounts ||--o{ application_packages : "має"
    verified_answers ||--o{ answer_phrasings : "має формулювання"
    blocklist_entries ||--o{ company_confirmations : "має винятки"
    jobs |o--o| application_packages : "отримує"
    companies |o--o{ application_packages : "є джерелом"
    resumes |o--o{ application_packages : "Tailored CV"
    cover_letters |o--o{ application_packages : "Cover Letter"
    applications |o--o{ application_packages : "рядок трекера"
    application_packages ||--o{ package_snapshots : "має версії"
    application_packages ||--o{ submissions : "має спроби"
    package_snapshots |o--o{ submissions : "схвалений вміст"
    application_packages ||--o{ role_confirmations : "нова посада"
    application_packages |o--o{ role_confirmations : "попередня заявка"
    applications |o--o{ role_confirmations : "попередній рядок трекера"

    apply_settings {
        uuid id PK
        uuid account_id FK, UK
        timestamptz sending_stopped_at
        timestamptz unattended_enabled_at
        varchar unattended_off_reason
        integer min_score
        integer daily_limit
        json allowed_ats
        timestamptz trial_run_since
        timestamptz no_current_employer_confirmed_at
        timestamptz persona_copied_at
    }
    verified_answers {
        uuid id PK
        uuid account_id FK
        varchar kind
        varchar country
        text value
        varchar origin
        timestamptz confirmed_at
    }
    answer_phrasings {
        uuid id PK
        uuid account_id FK
        uuid verified_answer_id FK
        text text
        varchar text_hash
        varchar lang
    }
    blocklist_entries {
        uuid id PK
        uuid account_id FK
        varchar name
        varchar name_key
        varchar kind
    }
    company_confirmations {
        uuid id PK
        uuid account_id FK
        uuid blocklist_entry_id FK
        varchar company_key
    }
    application_packages {
        uuid id PK
        uuid account_id FK
        uuid job_id FK, UK
        uuid company_id FK
        uuid resume_id FK
        uuid cover_letter_id FK
        uuid application_id FK
        varchar company
        varchar company_key
        varchar title
        varchar origin
        varchar status
        varchar reason_code
        varchar form_url
        varchar form_read_status
        json form_structure
        json answers
        json consents
        json facts
        json open_items
        timestamptz submitted_at
        varchar submitted_via
        timestamptz copies_purged_at
    }
    package_snapshots {
        uuid id PK
        uuid account_id FK
        uuid package_id FK
        integer version
        varchar sha256
        bytea cv_pdf
        bytea cover_letter_pdf
        json answers
        json consents
        json facts
        text job_text
        text form_text
        varchar form_url
    }
    submissions {
        uuid id PK
        uuid account_id FK
        uuid package_id FK
        uuid snapshot_id FK
        varchar snapshot_sha256
        varchar mode
        timestamptz approved_at
        varchar status
        integer attempt
        varchar reason_code
        timestamptz started_at
        timestamptz clicked_at
        timestamptz finished_at
        timestamptz resolved_at
        timestamptz marked_error_at
    }
    role_confirmations {
        uuid id PK
        uuid account_id FK
        uuid package_id FK
        uuid previous_package_id FK
        uuid previous_application_id FK
    }
    apply_worker_state {
        integer id PK
        timestamptz last_seen_at
        timestamptz last_submission_finished_at
    }
```

`apply_worker_state` не має зв'язків, бо один worker обслуговує всю інсталяцію.

## Entities

Спільні правила для всіх нових таблиць, крім `apply_worker_state`:

- `id` — UUID4, первинний ключ;
- `account_id` — FK → `accounts(id) ON DELETE CASCADE`, індекс `ix_<table>_account_id`. Колонка допускає NULL, як в усіх таблицях репозиторію; `AccountScoped` заповнює її та фільтрує кожен запит (AC-22);
- `created_at` — `TIMESTAMPTZ NOT NULL DEFAULT now()`; `updated_at` є тільки в таблицях, рядки яких змінюються;
- допустимі значення кодів перевіряє Python, бо репозиторій не використовує `CHECK`.

### Aggregate: Application

#### `application_packages`

Application від підготовки до результату. Одна вакансія має один пакет; нова спроба — це нова копія й нова Submission у тому самому пакеті.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `job_id` | UUID | UNIQUE, FK → `jobs(id)` ON DELETE SET NULL | Запис має пережити видалення вакансії |
| `company_id` | UUID | FK → `companies(id)` ON DELETE SET NULL | Є тільки для вакансії з кар'єрної сторінки. NULL забороняє Unattended Mode |
| `resume_id` | UUID | FK → `resumes(id)` ON DELETE SET NULL | Tailored CV, створене для цього пакета |
| `cover_letter_id` | UUID | FK → `cover_letters(id)` ON DELETE SET NULL | Cover Letter, створений для цього пакета |
| `application_id` | UUID | FK → `applications(id)` ON DELETE SET NULL | Рядок трекера після подачі |
| `company` | VARCHAR | | NULL — роботодавець невідомий (AC-19) |
| `company_key` | VARCHAR | | Назва без правової форми, країни та регістру (AC-17, AC-23) |
| `title` | VARCHAR | NOT NULL | Копія назви посади |
| `origin` | VARCHAR(12) | NOT NULL | `manual`, `unattended` — хто почав підготовку |
| `status` | VARCHAR(16) | NOT NULL DEFAULT `preparing` | Стани з SAD §5 |
| `reason_code` | VARCHAR(40) | | Причина Handoff, блокування або невиконана умова AC-13 |
| `reason_detail` | TEXT | | Текст для Job Seeker, наприклад запис Blocklist |
| `form_url` | VARCHAR | | Адреса Employer Form |
| `form_source` | VARCHAR(12) | | `career_page`, `pasted`, `import`; NULL — форми немає (AC-11) |
| `ats` | VARCHAR(32) | | Ті самі значення, що в `jobs.apply_ats` |
| `form_read_status` | VARCHAR(12) | | `requested`, `reading`, `done`, `failed` |
| `form_read_attempts` | INTEGER | NOT NULL DEFAULT 0 | Не дає читати зламану форму без кінця |
| `form_requested_at` | TIMESTAMPTZ | | Порядок читання форм |
| `form_structure` | JSON | | Питання, варіанти, обов'язковість, згоди |
| `answers`, `consents`, `facts`, `open_items` | JSON | NOT NULL DEFAULT `[]` | Робоча чернетка до створення копії |
| `submitted_at` | TIMESTAMPTZ | | Дата подачі, зокрема ручної (AC-26) |
| `submitted_via` | VARCHAR(12) | | `approval`, `unattended`, `manual` (AC-20) |
| `copies_purged_at` | TIMESTAMPTZ | | Копії видалив Job Seeker (AC-31) |

**Aggregate root:** root.
**Access patterns:** список на перевірку → `ix_application_packages_acct_status_updated`; та сама посада → `ix_application_packages_acct_company`; черга читання форм → `ix_application_packages_form_queue`.

SAD §5 не має окремих станів для Blocklist і денного ліміту. Пакет лишається в `ready`, а `reason_code` називає причину.

#### `package_snapshots`

Незмінна копія вмісту (ADR-0003). Код ніколи не робить UPDATE цих рядків.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `package_id` | UUID | NOT NULL, FK → `application_packages(id)` ON DELETE CASCADE | |
| `version` | INTEGER | NOT NULL, UNIQUE з `package_id` | Найбільша версія — поточна копія |
| `sha256` | VARCHAR(64) | NOT NULL | Охоплює всі колонки вмісту, зокрема `form_url` |
| `cv_pdf` | BYTEA | NOT NULL | У моделі — `deferred`, щоб список не читав PDF |
| `cover_letter_pdf` | BYTEA | | `deferred` |
| `answers` | JSON | NOT NULL | Кожен елемент має питання, відповідь, джерело та `verified_answer_id` |
| `consents` | JSON | NOT NULL | Тексти згод і вибір Job Seeker (AC-24) |
| `facts` | JSON | NOT NULL | Факти з посиланнями на джерела (ADR-0008) |
| `job_text` | TEXT | NOT NULL | Нормалізований текст для порівняння (AC-05) |
| `form_text` | TEXT | | NULL — Handoff без прочитаної форми |
| `form_url` | VARCHAR | | Адреса, для якої діє Approval |

**Aggregate root:** `application_packages`.
**Access patterns:** поточна копія → `uq_package_snapshots_package_version`.

#### `submissions`

Черга, стан і журнал в одному рядку (ADR-0002). Approval зберігається тут: `approved_at` разом зі `snapshot_sha256`. Скасування Submission скасовує й Approval.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `package_id` | UUID | NOT NULL, FK → `application_packages(id)` ON DELETE CASCADE | |
| `snapshot_id` | UUID | FK → `package_snapshots(id)` ON DELETE SET NULL | NULL після AC-31 |
| `snapshot_sha256` | VARCHAR(64) | | Схвалений хеш. Worker порівнює його з копією перед відправленням |
| `mode` | VARCHAR(12) | NOT NULL | `approval`, `unattended` |
| `approved_at` | TIMESTAMPTZ | | Діє 72 години; NULL в Unattended Mode |
| `status` | VARCHAR(12) | NOT NULL DEFAULT `queued` | Стани з SAD §5 |
| `attempt` | INTEGER | NOT NULL DEFAULT 0 | Номер спроби до відкриття форми (AC-30) |
| `reason_code` | VARCHAR(40) | | Причина невдачі, скасування або Handoff |
| `reason_detail` | TEXT | | |
| `confirmation_text` | TEXT | | Підтвердження роботодавця (AC-03) |
| `started_at` | TIMESTAMPTZ | | Перша спроба; зменшує денний ліміт (AC-13) |
| `clicked_at` | TIMESTAMPTZ | | Зберігається до натискання |
| `finished_at` | TIMESTAMPTZ | | |
| `resolved_at` | TIMESTAMPTZ | | Job Seeker указав фактичний результат (AC-21) |
| `marked_error_at` | TIMESTAMPTZ | | Job Seeker позначив помилку (AC-16) |

**Aggregate root:** `application_packages`.
**Access patterns:** черга та відновлення після перезапуску → `ix_submissions_open`; ліміт, Trial Run і серія невдач → `ix_submissions_acct_mode_started`.
**Constraints:** `uq_submissions_package_live` дозволяє одну Submission у станах `queued`, `running`, `clicking`, `unconfirmed` або `confirmed` на пакет. ADR-0002 вимагає цього для активних станів; тут обмеження охоплює також `unconfirmed` і `confirmed`. Тому база сама відхиляє повтор після непідтвердженого результату (ціль 2).

#### `role_confirmations`

Рішення «це інша посада» (AC-23). Рядок посилається на попередній пакет або на старий рядок трекера; код заповнює рівно одну з двох колонок.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `package_id` | UUID | NOT NULL, FK → `application_packages(id)` ON DELETE CASCADE | Нова Application |
| `previous_package_id` | UUID | FK → `application_packages(id)` ON DELETE CASCADE | UNIQUE з `package_id` |
| `previous_application_id` | UUID | FK → `applications(id)` ON DELETE CASCADE | UNIQUE з `package_id` |

**Aggregate root:** `application_packages`.

### Aggregate: Verified Answer

#### `verified_answers`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `kind` | VARCHAR(32) | NOT NULL | `work_permit`, `work_permit_type`, `visa_sponsorship_now`, `visa_sponsorship_future`, `salary`, `notice_period`, `start_date`, `language_level`, `fact`, `other` |
| `country` | VARCHAR(2) | | ISO 3166-1; NULL — відповідь не залежить від країни |
| `value` | TEXT | NOT NULL | Точний текст відповіді або факту |
| `origin` | VARCHAR(16) | NOT NULL DEFAULT `job_seeker` | `job_seeker`, `persona_copy` |
| `confirmed_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() | Початок 90 днів для зарплати, строку попередження та дати початку (AC-07) |
| `updated_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() | |

**Aggregate root:** root.
**Access patterns:** ймовірна відповідь за типом і країною → `uq_verified_answers_account_kind_country`.
**Constraints:** одна відповідь на тип і країну, крім типу `other`. Нова країна — це новий рядок (AC-32).

#### `answer_phrasings`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `verified_answer_id` | UUID | NOT NULL, FK → `verified_answers(id)` ON DELETE CASCADE | Видалення відповіді видаляє формулювання |
| `text` | TEXT | NOT NULL | Питання так, як його написала форма |
| `text_hash` | VARCHAR(64) | NOT NULL, UNIQUE з `account_id` | SHA-256 тексту без регістру та пунктуації |
| `lang` | VARCHAR(2) | | `de`, `en` |

**Aggregate root:** `verified_answers`.
**Constraints:** питання про дозвіл на роботу без назви країни не зберігається як формулювання, бо для нього система завжди питає знову (AC-09). Це перевіряє код.

### Aggregate: Blocklist

#### `blocklist_entries`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `name` | VARCHAR | NOT NULL | Назва, яку ввів Job Seeker |
| `name_key` | VARCHAR | NOT NULL, UNIQUE з `account_id` | Та сама нормалізація, що для `company_key` |
| `kind` | VARCHAR(20) | NOT NULL | `current_employer`, `related`, `other` |

**Aggregate root:** root. Поточний роботодавець — це запис `current_employer`, окремої таблиці немає. Його відсутність підтверджує `apply_settings.no_current_employer_confirmed_at` (AC-18).

#### `company_confirmations`

Рішення «це інша компанія» для подібної назви (AC-17). Воно діє для пари «запис Blocklist + компанія», тому новий запис Blocklist потребує нового рішення.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `blocklist_entry_id` | UUID | NOT NULL, FK → `blocklist_entries(id)` ON DELETE CASCADE | |
| `company_key` | VARCHAR | NOT NULL, UNIQUE з `blocklist_entry_id` | |

**Aggregate root:** `blocklist_entries`.

### Aggregate: Sending control

#### `apply_settings`

Один рядок на акаунт. Ці значення не лежать у таблиці `settings`, бо `/api/settings` змінює її без PIN, а ADR-0006 вимагає PIN.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `account_id` | UUID | UNIQUE, FK → `accounts(id)` ON DELETE CASCADE | |
| `sending_stopped_at` | TIMESTAMPTZ | | NULL — відправлення дозволено (AC-15) |
| `unattended_enabled_at` | TIMESTAMPTZ | | NULL — режим вимкнено. Режим бере вакансії з `discovered_at` після цього часу (AC-29) |
| `unattended_off_reason` | VARCHAR(40) | | AC-16 |
| `min_score` | INTEGER | NOT NULL DEFAULT 80 | 70–100, перевіряє код (AC-25) |
| `daily_limit` | INTEGER | NOT NULL DEFAULT 5 | 1–10, перевіряє код (AC-25) |
| `allowed_ats` | JSON | NOT NULL DEFAULT `[]` | Дозволені системи добору персоналу |
| `trial_run_since` | TIMESTAMPTZ | | Час останньої позначеної помилки (AC-12) |
| `no_current_employer_confirmed_at` | TIMESTAMPTZ | | AC-18 |
| `persona_copied_at` | TIMESTAMPTZ | | Захист одноразового копіювання (міграція 13) |
| `updated_at` | TIMESTAMPTZ | NOT NULL DEFAULT now() | |

**Aggregate root:** root.

#### `apply_worker_state`

Один рядок з `id = 1` на всю інсталяцію. Пише тільки worker. Таблиця не має `account_id`, бо пауза 2 хв діє для всіх акаунтів разом.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK | Завжди 1 |
| `last_seen_at` | TIMESTAMPTZ | | Dashboard попереджає, якщо минуло понад 60 с |
| `last_submission_finished_at` | TIMESTAMPTZ | | Пауза ≥ 2 хв між Submission |

**Aggregate root:** root.

### Existing tables, new columns

| Table | Column | Type | Notes |
|---|---|---|---|
| `companies` | `apply_confirmed_hash` | VARCHAR(64) | SHA-256 назви та `scrape_urls`, які підтвердив Job Seeker |
| `companies` | `apply_confirmed_at` | TIMESTAMPTZ | |
| `resumes` | `master_confirmed_hash` | VARCHAR(64) | SHA-256 `json_data` підтвердженого Master CV |
| `resumes` | `master_confirmed_at` | TIMESTAMPTZ | |

Підтвердження чинне тільки тоді, коли поточний хеш збігається зі збереженим. Тому будь-яка зміна, зокрема через MCP, скасовує його без додаткового коду. Наявні маршрути й MCP не можуть записувати ці колонки (ADR-0006).

## Data rules

**Видалення Verified Answer (рішення Job Seeker, 2026-12-23).** Коли Job Seeker видаляє або змінює Verified Answer, система в тій самій транзакції:

1. шукає Submission у стані `queued`, копія яких містить цей `verified_answer_id` в `answers` або `facts`;
2. ставить їм `cancelled` з причиною `answer_removed`;
3. переводить пакети в `needs_input`.

Submission у стані `running` або `clicking` завершується. Це закриває відкрите питання з SAD §6 (Flow 4).

**Видалення копій, AC-31 (рішення Job Seeker, 2026-12-23).** Одна дія в одній транзакції:

1. видаляє всі `package_snapshots` пакета;
2. видаляє Tailored CV і Cover Letter, на які посилаються `resume_id` та `cover_letter_id`. Master CV (`is_base`) і документи, які Job Seeker створив сам, лишаються;
3. очищає в пакеті `form_url`, `form_structure`, `answers`, `consents`, `facts`, `open_items`, `reason_detail`;
4. очищає в усіх Submission пакета `snapshot_sha256`, `reason_detail`, `confirmation_text`;
5. записує `copies_purged_at`.

Лишаються компанія, посада, дати, спосіб і результат. Дія дозволена тільки тоді, коли пакет не має Submission у стані `queued`, `running` або `clicking`. Екран підтвердження показує документи, які буде видалено.

**Старі копії.** Нова версія копії видаляє попередні версії без Submission (ADR-0003).

**Щоденна звірка.** Завершена Submission без `snapshot_id` є помилкою, якщо пакет не має `copies_purged_at`.

**Видалення акаунту.** У PostgreSQL нові рядки видаляє каскад. SQLite не перевіряє FK, тому нові моделі треба додати до `_delete_plan()` у `backend/accounts/admin.py`.

## Indexes

Кожна таблиця з `account_id` має також `ix_<table>_account_id`: його потребує фільтр `AccountScoped`.

| Index | Columns | Query it serves |
|---|---|---|
| `uq_apply_settings_account` | `account_id` | Налаштування акаунту; worker читає зупинку перед кожним рядком (Flow 8) |
| `uq_verified_answers_account_kind_country` | `account_id, kind, country`, partial | Ймовірна відповідь для країни (Flow 4) |
| `uq_answer_phrasings_account_hash` | `account_id, text_hash` | Точний збіг питання (Flow 4) |
| `ix_answer_phrasings_verified_answer_id` | `verified_answer_id` | Формулювання однієї відповіді; каскад видалення (Flow 4) |
| `uq_blocklist_entries_account_key` | `account_id, name_key` | Точний збіг із Blocklist (Flow 10) |
| `uq_company_confirmations_entry_company` | `blocklist_entry_id, company_key` | Чи підтверджено іншу компанію (Flow 10) |
| `uq_application_packages_job` | `job_id` | Один пакет на вакансію (Flow 7) |
| `ix_application_packages_acct_status_updated` | `account_id, status, updated_at DESC` | Список на перевірку, p95 ≤ 1 с (Critical flow 1) |
| `ix_application_packages_acct_company` | `account_id, company_key` | Попередні заявки компанії (Flow 12) |
| `ix_application_packages_form_queue` | `form_requested_at`, partial | Worker бере запит на читання форми (Flow 3) |
| `ix_application_packages_company_id` | `company_id` | FK: видалення компанії |
| `ix_application_packages_resume_id` | `resume_id` | FK: видалення CV |
| `ix_application_packages_cover_letter_id` | `cover_letter_id` | FK: видалення листа |
| `ix_application_packages_application_id` | `application_id` | FK: видалення рядка трекера |
| `uq_package_snapshots_package_version` | `package_id, version` | Поточна копія (Critical flow 1, Flow 11) |
| `uq_submissions_package_live` | `package_id`, partial unique | Заборона повторної Submission (Critical flow 2) |
| `ix_submissions_open` | `status, created_at`, partial | Наступний рядок черги; незавершені рядки після перезапуску (Critical flow 1, 2) |
| `ix_submissions_acct_mode_started` | `account_id, mode, started_at DESC` | Денний ліміт, Trial Run, три останні результати (Flow 6, 7, 9) |
| `ix_submissions_package_id` | `package_id` | Усі спроби одного пакета (Flow 11) |
| `ix_submissions_snapshot_id` | `snapshot_id` | FK: видалення копій (Flow 11) |
| `uq_role_confirmations_package` | `package_id, previous_package_id` | Чи підтверджено іншу посаду (Flow 12) |
| `uq_role_confirmations_application` | `package_id, previous_application_id` | Те саме для рядка трекера (Flow 12) |
| `ix_role_confirmations_previous_package_id` | `previous_package_id` | FK: каскад видалення |
| `ix_role_confirmations_previous_application_id` | `previous_application_id` | FK: каскад видалення |

Вибір вакансій для Unattended Mode використовує наявний індекс `ix_jobs_acct_discovered`. Пошук старих рядків трекера використовує наявний `ix_applications_acct_status_updated`.

## Seeds

Обов'язкових і довідкових даних немає. Міграція 13 один раз копіює з `personas` чотири відповіді для США з країною `US`. Копії не мають формулювань, тому система просить одне підтвердження, коли вперше бачить питання (AC-07).

## Test fixtures

Функції у тестах, не в `migrations/`:

- `make_package(db, job, **kw)` — пакет у стані `ready` для компанії `Example GmbH`;
- `make_snapshot(db, package, **kw)` — копія з малим PDF і правильним SHA-256;
- `make_submission(db, package, snapshot, **kw)` — Submission у стані `queued` з Approval;
- `make_verified_answer(db, kind="work_permit", country="DE", **kw)` — відповідь із формулюванням;
- `make_apply_settings(db, **kw)` — налаштування з вимкненим Unattended Mode.

Контактні дані у тестах: `Test User`, `user-<uuid>@example.test`. Тести черги з advisory lock потребують PostgreSQL (ADR-0002).
