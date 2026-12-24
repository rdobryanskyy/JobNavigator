---
skill: data-model
feature: automatic-application
date: 2026-12-23
result: PASS
---

# Data-model Audit — automatic-application (2026-12-23)

## Staged migration files

Міграції підготовлені, але їх ще немає в робочій схемі. `implement` переносить їх, коли будує функцію. Кожен файл має пару `.up.sql` і `.down.sql` у `docs/features/automatic-application/migrations/`.

| Ordinal | File | Action |
|---|---|---|
| 01 | `01_create_apply_settings` | CREATE TABLE |
| 02 | `02_create_verified_answers` | CREATE TABLE |
| 03 | `03_create_answer_phrasings` | CREATE TABLE |
| 04 | `04_create_blocklist_entries` | CREATE TABLE |
| 05 | `05_create_company_confirmations` | CREATE TABLE |
| 06 | `06_create_application_packages` | CREATE TABLE |
| 07 | `07_create_package_snapshots` | CREATE TABLE |
| 08 | `08_create_submissions` | CREATE TABLE |
| 09 | `09_create_role_confirmations` | CREATE TABLE |
| 10 | `10_create_apply_worker_state` | CREATE TABLE |
| 11 | `11_add_apply_confirmation_to_companies` | ADD COLUMN × 2 |
| 12 | `12_add_master_confirmation_to_resumes` | ADD COLUMN × 2 |
| 13 | `13_copy_us_answers_from_personas` | Одноразове копіювання даних |

**Увага:** `.gitignore:134` (`*.sql`) приховує ці файли від git. Для commit потрібен `git add -f`. SQL-файли попередніх функцій теж не збережені в git.

## Promote-time convention hint

`docs/architecture-map.md` немає. Джерела правил: SAD §2 і §8, ADR-0002, 0003, 0004, 0009, `backend/models/db.py`, `backend/seed.py`. Репозиторій не використовує Alembic і номери міграцій.

- 01–10: ORM-класи в `backend/models/db.py`; таблиці створює `create_tables()`.
- 11–12: чотири команди `ALTER TABLE` у списку `run_migrations()` і колонки в моделях `Company` та `Resume`.
- 13: функція `migrate_us_answers(db)` у `backend/seed.py`, виклик у `run_seeds()` після `seed_persona()`. Захист `persona_copied_at` обов'язковий, бо `run_seeds()` працює під час кожного запуску.
- Нові моделі треба додати до `_delete_plan()` у `backend/accounts/admin.py`.
- Значення `DEFAULT` у SQL стають Python-значеннями `default=` у моделях, як у наявних таблицях.
- Rollback: зупинити `submitter`, повернути попередній код, потім виконати `.down.sql` від 13 до 01.

## Convention deviations

| Deviation | Reason |
|---|---|
| `apply_worker_state.id` — INTEGER, без `account_id` | Один рядок на інсталяцію; пауза 2 хв діє для всіх акаунтів |
| BYTEA — новий тип у схемі | ADR-0003 зберігає PDF у базі |
| `uq_submissions_package_live` охоплює більше станів, ніж вимагає ADR-0002 | Захист цілі 2 на рівні бази |

## Drift findings

Порівняння ORM (283 колонки) з робочою базою, тільки читання:

| Finding | Type | Action |
|---|---|---|
| `jobs.lang_requirements`: ORM — `json`, база — `jsonb` | type-mismatch | Відома різниця між `create_all()` і `run_migrations()`; дії не потрібні |
| `app_meta` є в базі, але не в ORM | column-without-field | Навмисно: таблицю веде `backend/upgrade_backup.py` |
| `job_feedback`, `signals`, `job_signals` немає в `_delete_plan()` | — | Не є різницею схеми. PostgreSQL видаляє рядки каскадом; перевірити окремо |

Файлів `_drift/` немає, бо виправляти схему не потрібно.

## Breaking-change decompositions

Не потрібні. Нові колонки допускають NULL і не мають `DEFAULT`, тому PostgreSQL не переписує таблиці. Наявні колонки не змінюються.

## Migration test

Тимчасовий контейнер `postgres:16-alpine` без мережі, схема з робочої бази без даних. Робоча база не змінювалася.

| Check | Result |
|---|---|
| Усі `.up.sql` від 01 до 13 | PASS |
| Повторний запуск не змінює схему | PASS |
| Видалена відповідь для США не повертається після повторного запуску | PASS |
| База відхиляє другий пакет для однієї вакансії | PASS |
| База відхиляє нову Submission після `unconfirmed` і дозволяє після `failed` | PASS |
| База відхиляє дві відповіді `work_permit` для `DE` | PASS |
| Пакет лишається після видалення вакансії та копії | PASS |
| Видалення акаунту видаляє його рядки | PASS |
| Усі `.down.sql` від 13 до 01 повертають початкову схему | PASS |
| Повторний `.up` після `.down` дає ту саму схему | PASS |

Не перевірено: продуктивність списку на 500 записах; ORM-моделі, бо їх створює `implement`.

## Decisions

| Decision | Source |
|---|---|
| Видалення Verified Answer скасовує Submission у черзі та потребує нового Approval | Job Seeker, 2026-12-23 |
| AC-31 видаляє також Tailored CV і Cover Letter цього пакета | Job Seeker, 2026-12-23 |
| Approval зберігається в `submissions` | Етап `data-model`; ADR-0002, ADR-0003 |
| Налаштування відправлення мають окрему таблицю, а не `settings` | Етап `data-model`; ADR-0006 |

## Follow-up for other documents

- `sad.md` §6: пункт про видалення Verified Answer більше не є відкритим питанням.
- `sad.md` §6, Flow 11: `PackageSnapshot (purged)` означає видалений рядок і `copies_purged_at` у пакеті.
- `spec.md`: додати правило про видалення Verified Answer та уточнити обсяг AC-31.

## Items marked TBD

Немає.

## Self-check results (4 mandatory checks)

| Check | Result |
|---|---|
| Naming agrees with repo convention | PASS |
| Down reversibility | PASS |
| FK indexes | PASS |
| Convention adherence | PASS |
