# Epic — automatic-application

> **Spec:** [spec.md](../spec.md) · **Design:** [sad.md](../sad.md) · **Data model:** [data-model.md](../data-model.md) · **API:** [openapi.yaml](../contracts/openapi.yaml) · **Events:** [events.md](../contracts/events.md) · **ADRs:** [adr/](../adr/)

## Goal

Система готує Application для вакансії з Employer Form, Job Seeker перевіряє та схвалює точний вміст, а окремий worker відправляє саме його. Після Trial Run можна ввімкнути Unattended Mode у межах Send Limits. Епік виконує всі три цілі spec §2: менше ручної роботи, повний контроль, жодних неправдивих або повторних заявок.

## Scope

- **In:** `backend/apply/` і маршрути `/api/apply/*`, контейнер `submitter`, екрани `/apply`, адаптери Greenhouse і Personio, точність заповнення в розширенні.
- **Out:** LinkedIn, Indeed, StepStone, електронна пошта, обхід CAPTCHA або входу, спілкування з роботодавцем (spec §3).
- **Out:** виправлення наявних вакансій із хибним роботодавцем. Це окрема робота: `/sdd:fix` (sad §11).

Епік має 40 задач, приблизно 37 людино-днів.

## Task map

```mermaid
flowchart LR
    T1["T1 migration: таблиці налаштувань"]
    T2["T2 migration: таблиці пакетів"]
    T3["T3 domain: стани та умови"]
    T4["T4 domain: порівняння тексту"]
    T5["T5 domain: питання"]
    T6["T6 infra: repo налаштувань"]
    T7["T7 infra: repo пакетів"]
    T8["T8 infra: копії"]
    T9["T9 ports: PIN"]
    T10["T10 ports: обходи PIN"]
    T11["T11 app: local-only"]
    T12["T12 app: джерела фактів"]
    T13["T13 app: джерела форм"]
    T14["T14 app: відповіді"]
    T15["T15 app: документи"]
    T16["T16 app: підготовка"]
    T17["T17 app: Approval"]
    T18["T18 app: керування"]
    T19["T19 infra: контракт і читання Greenhouse"]
    T20["T20 infra: відправлення Greenhouse"]
    T21["T21 infra: Personio"]
    T22["T22 app: цикл worker"]
    T23["T23 app: Submission"]
    T24["T24 app: Unattended Mode"]
    T25["T25 wiring: контейнер"]
    T26["T26 wiring: розклад і сповіщення"]
    T27["T27 ports: маршрути Application"]
    T28["T28 ports: маршрути рішень"]
    T29["T29 ports: маршрути відправлення"]
    T30["T30 ports: маршрути налаштувань"]
    T31["T31 ui: екран і PIN"]
    T32["T32 ui: перевірка та Approval"]
    T33["T33 ui: черга та запис"]
    T34["T34 ui: відповіді й Blocklist"]
    T35["T35 ui: Unattended Mode"]
    T36["T36 ui: точки входу"]
    T37["T37 ports: розширення"]
    T38["T38 tests: черга на PostgreSQL"]
    T39["T39 tests: e2e і швидкість"]
    T40["T40 docs: правові документи"]
    T1 --> T2
    T4 --> T5
    T1 & T4 --> T6
    T2 & T3 & T4 --> T7
    T7 --> T8
    T2 & T9 --> T10
    T3 & T4 --> T12
    T1 & T4 --> T13
    T3 & T5 & T6 & T7 --> T14
    T11 & T12 --> T15
    T8 & T13 & T14 & T15 & T19 --> T16
    T8 & T12 & T13 & T14 --> T17
    T6 & T7 --> T18
    T3 --> T19
    T5 & T19 --> T20
    T20 --> T21
    T7 & T19 --> T22
    T4 & T6 & T8 & T20 & T22 --> T23
    T3 & T13 & T16 & T17 & T18 & T23 --> T24
    T22 --> T25
    T16 & T24 --> T26
    T9 & T16 --> T27
    T17 & T18 & T27 --> T28
    T9 & T18 & T24 --> T29
    T9 & T13 & T14 --> T30
    T9 --> T31
    T28 & T31 --> T32
    T29 & T31 --> T33
    T30 & T31 --> T34
    T29 & T34 --> T35
    T27 & T30 & T31 --> T36
    T23 & T24 --> T38
    T10 & T21 & T25 & T26 & T32 & T33 & T35 & T36 --> T39
```

Найраніша фаза кожної задачі. Задачі однієї фази можуть іти паралельно, якщо не мають спільних файлів:

| Phase | Tasks |
|---|---|
| 1 | T1, T3, T4, T9, T11, T37, T40 |
| 2 | T2, T5, T6, T12, T13, T19, T31 |
| 3 | T7, T10, T15, T20 |
| 4 | T8, T14, T18, T21, T22 |
| 5 | T16, T17, T23, T25, T30 |
| 6 | T24, T27, T34 |
| 7 | T26, T28, T29, T36, T38 |
| 8 | T32, T33, T35 |
| 9 | T39 |

## Tasks

See [tracker.md](./tracker.md) for status. Machine contract: [tasks.json](../tasks.json).

| # | Task | Layer | Blocked by | DoD (short) |
|---|---|---|---|---|
| T1 | [Додати таблиці налаштувань, Verified Answer, Blocklist і колонки підтвердження](./t1-migration-settings-answers-blocklist.md) | migration | — | `test_apply_models_settings.py` |
| T2 | [Додати таблиці пакетів, копій, Submission і підтверджень посади](./t2-migration-packages-submissions.md) | migration | T1 | `test_apply_models_packages.py` |
| T3 | [Описати стани, причини, структури даних та умови Unattended Mode](./t3-domain-states-conditions.md) | domain | — | `test_apply_domain_states.py`, `test_apply_domain_conditions.py` |
| T4 | [Порівнювати текст, компанії та назви посад](./t4-domain-text-company-role.md) | domain | — | `test_apply_domain_matching.py` |
| T5 | [Розпізнавати тип питання, країну та варіант відповіді німецькою й англійською](./t5-domain-questions.md) | domain | T4 | `test_apply_domain_questions.py` |
| T6 | [Зберігати налаштування, Verified Answer і Blocklist](./t6-infra-settings-repo.md) | infra | T1, T4 | `test_apply_repo_settings.py` |
| T7 | [Зберігати пакети, Submission і рядок трекера](./t7-infra-packages-repo.md) | infra | T2, T3, T4 | `test_apply_repo.py` |
| T8 | [Створювати, перевіряти та видаляти незмінні копії](./t8-infra-snapshots.md) | infra | T7 | `test_apply_snapshots.py` |
| T9 | [Відкривати дії тільки для людини за PIN](./t9-ports-pin-unlock.md) | ports | — | `test_apply_unlock.py` |
| T10 | [Закрити обхід PIN через API-ключ і через документи Application](./t10-ports-close-pin-bypasses.md) | ports | T2, T9 | `test_apply_pin_bypass.py` |
| T11 | [Заборонити хмарний AI Provider під час підготовки](./t11-app-local-only-llm.md) | app | — | `test_llm_local_only.py` |
| T12 | [Перевіряти джерело кожного факту кодом](./t12-app-fact-sources.md) | app | T3, T4 | `test_apply_facts.py` |
| T13 | [Визначати Employer Form і надійні джерела](./t13-app-form-sources.md) | app | T1, T4 | `test_apply_sources.py` |
| T14 | [Знаходити, підтверджувати та видаляти Verified Answer](./t14-app-answers.md) | app | T3, T5, T6, T7 | `test_apply_answers.py` |
| T15 | [Створювати документи та чернетки тільки локальною моделлю](./t15-app-documents.md) | app | T11, T12 | `test_apply_documents.py` |
| T16 | [Керувати підготовкою Application від запиту до копії](./t16-app-preparation.md) | app | T8, T13, T14, T15, T19 | `test_apply_preparation.py` |
| T17 | [Перевіряти Approval і ставити Submission у чергу](./t17-app-approval.md) | app | T8, T12, T13, T14 | `test_apply_approval.py` |
| T18 | [Зупиняти, відновлювати та завершувати Submission рішенням Job Seeker](./t18-app-sending-control.md) | app | T6, T7 | `test_apply_sending.py` |
| T19 | [Описати контракт адаптера та читати форму Greenhouse](./t19-infra-adapter-contract-greenhouse-read.md) | infra | T3 | `test_apply_adapter_greenhouse_read.py` |
| T20 | [Заповнювати й відправляти форму Greenhouse](./t20-infra-greenhouse-submit.md) | infra | T5, T19 | `test_apply_adapter_greenhouse_submit.py` |
| T21 | [Читати, заповнювати й відправляти форму Personio](./t21-infra-personio-adapter.md) | infra | T20 | `test_apply_adapter_personio.py` |
| T22 | [Запустити цикл worker і читання форм](./t22-app-worker-loop.md) | app | T7, T19 | `test_apply_worker_loop.py` |
| T23 | [Виконувати Submission без повтору після натискання](./t23-app-worker-submission.md) | app | T4, T6, T8, T20, T22 | `test_apply_submit_run.py` |
| T24 | [Вибирати й відправляти вакансії в Unattended Mode](./t24-app-unattended.md) | app | T3, T13, T16, T17, T18, T23 | `test_apply_unattended.py` |
| T25 | [Додати контейнер submitter](./t25-wiring-submitter-container.md) | wiring | T22 | `test_docker_compose.py` |
| T26 | [Додати запуски за розкладом, сповіщення та щоденну звірку](./t26-wiring-scheduler-notifications.md) | wiring | T16, T24 | `test_apply_scheduler.py` |
| T27 | [Додати маршрути списку, створення, перегляду та чернетки Application](./t27-ports-applications.md) | ports | T9, T16 | `test_apply_routes_applications.py` |
| T28 | [Додати маршрути рішень Job Seeker щодо Application](./t28-ports-decisions.md) | ports | T17, T18, T27 | `test_apply_routes_decisions.py` |
| T29 | [Додати маршрути Submission, зупинки та Unattended Mode](./t29-ports-sending-unattended.md) | ports | T9, T18, T24 | `test_apply_routes_sending.py` |
| T30 | [Додати маршрути Blocklist, Verified Answer і джерел](./t30-ports-settings.md) | ports | T9, T13, T14 | `test_apply_routes_settings.py` |
| T31 | [Створити екран Application зі списком і вікном PIN](./t31-ui-apply-shell.md) | ui | T9 | `applyList.test.jsx`, `applyPin.test.jsx` |
| T32 | [Показати Application для перевірки та Approval](./t32-ui-review-approve.md) | ui | T28, T31 | `applyReview.test.jsx` |
| T33 | [Показати чергу, зупинку, запис і Handoff](./t33-ui-queue-record-handoff.md) | ui | T29, T31 | `applySending.test.jsx` |
| T34 | [Створити налаштування Blocklist, Verified Answer і джерел](./t34-ui-settings-answers-blocklist.md) | ui | T30, T31 | `applySettings.test.jsx` |
| T35 | [Створити налаштування Unattended Mode і Send Limits](./t35-ui-settings-unattended.md) | ui | T29, T34 | `applyUnattended.test.jsx` |
| T36 | [Додати вхід до Application з екранів Jobs, Companies і Persona](./t36-ui-entry-points.md) | ui | T27, T30, T31 | `applyEntry.test.jsx` |
| T37 | [Зробити заповнення форм у розширенні точним для країни й варіанта](./t37-ports-extension-country.md) | ports | — | `test_autofill_schema.py`, `autofillMatch.test.js` |
| T38 | [Перевірити чергу та зупинку на справжній PostgreSQL](./t38-tests-queue-postgres.md) | tests | T23, T24 | `test_apply_queue_pg.py` |
| T39 | [Перевірити головні сценарії через UI і швидкість списку](./t39-tests-e2e-performance.md) | tests | T10, T21, T25, T26, T32, T33, T35, T36 | `case_apply.py` |
| T40 | [Узгодити правові та проєктні документи з рішеннями](./t40-docs-legal-upstream.md) | docs | — | перевірка документів |

## AC coverage

| AC | Tasks |
|---|---|
| AC-01 | T2, T15, T16, T19, T22, T27, T31, T32, T36, T39 |
| AC-02 | T12, T14, T15, T17, T28, T30, T32, T34 |
| AC-03 | T2, T7, T8, T17, T20, T21, T23, T28, T33, T39 |
| AC-04 | T17, T28, T32 |
| AC-05 | T2, T3, T4, T8, T17, T23, T28, T32 |
| AC-06 | T17, T23, T33 |
| AC-07 | T1, T3, T5, T6, T14, T28, T30, T32, T34 |
| AC-08 | T5, T14, T15, T27, T32 |
| AC-09 | T1, T5, T14, T30, T37 |
| AC-10 | T19, T20, T21, T22, T23, T26, T33, T39 |
| AC-11 | T13, T16, T27, T36 |
| AC-12 | T1, T3, T24, T29, T35 |
| AC-13 | T3, T12, T13, T24, T26, T38 |
| AC-14 | T3, T24, T27, T31, T35 |
| AC-15 | T1, T6, T9, T18, T22, T23, T25, T29, T33, T38, T39 |
| AC-16 | T3, T18, T24, T26, T29, T33, T35 |
| AC-17 | T1, T4, T6, T17, T23, T24, T28, T30, T32, T34 |
| AC-18 | T1, T6, T17, T28, T30, T32, T34 |
| AC-19 | T13, T16, T24, T32 |
| AC-20 | T2, T7, T8, T26, T28, T29, T33, T39 |
| AC-21 | T2, T7, T18, T23, T26, T29, T33, T38 |
| AC-22 | T6, T7, T9, T27, T28, T29, T30, T39 |
| AC-23 | T2, T4, T7, T17, T28, T32 |
| AC-24 | T16, T19, T20, T21, T27, T32 |
| AC-25 | T1, T3, T6, T24, T29, T35 |
| AC-26 | T2, T7, T18, T28, T33 |
| AC-27 | T11, T15, T16, T26, T27, T31 |
| AC-28 | T9, T15, T19, T28, T29, T30, T40 |
| AC-29 | T3, T24, T26 |
| AC-30 | T2, T20, T23, T25, T33, T38 |
| AC-31 | T2, T8, T28, T33, T39 |
| AC-32 | T1, T5, T6, T14, T21, T30, T34, T36, T37 |
| AC-33 | T9, T28, T29, T30, T31, T39, T40 |
| AC-34 | T10, T39, T40 |
| AC-35 | T1, T13, T30, T34 |
| AC-36 | T1, T13, T24, T30, T34, T36 |
| AC-37 | T13, T16, T27, T36 |
| AC-38 | T18, T28, T29, T32, T35 |
| AC-39 | T16, T19, T20, T21, T35, T40 |
| AC-40 | T14, T30, T34 |

## Decisions

| Topic | Decision | Source |
|---|---|---|
| Поведінка без AC (OQ-03, OQ-04) | Додано AC-33–AC-40 у spec §5 | Job Seeker, 2026-12-23 |
| Обходи PIN (OQ-09) | Закрити обхід через API-ключ і через документи Application; скидання PIN власником прийняти як ризик | Job Seeker, 2026-12-23 |
| Умови Greenhouse і Personio | Адаптери будуємо, відправлення вимкнено до підтвердження умов | Job Seeker, 2026-12-23 |
| Автоматична підготовка після зміни (OQ-02) | Не більше ніж 3 на пакет, потім Handoff | Етап `tasks`; можна змінити в T16 |
| Спроби читання форми (OQ-06) | 2 спроби | Етап `tasks`; можна змінити в T22 |
| Елементи JSON і коди причин (OQ-07) | Прийнято пропозицію контракту | Етап `tasks`; T3 |
| Дублікат відповіді без країни (OQ-08) | Відхиляє код; індекс не змінюється | Етап `tasks`; T6 |
| Файли `backend/apply/` | Додано `repo_settings.py`, `answers.py`, `documents.py`, `approval.py`, `sending.py`, `submit_run.py`; маршрути мають чотири файли | Етап `tasks`; межа 800 рядків. SAD §5 називає менше файлів |

## Risks / Hard rules

- **Не відправляти справжньому роботодавцю під час розробки й тестів.** Подану заявку неможливо відкликати (sad §10).
- **Не додавати систему до списку дозволених без підтвердження умов від Job Seeker.** До цього кожна Application закінчується Handoff, а Trial Run не починається (AC-39).
- **Не випускати Unattended Mode раніше, ніж Job Seeker затвердить `LEGAL_DISCLAIMER.md` §5** (T40) і виправить дані про роботодавців (sad §11).
- Після натискання «відправити» повтору немає (AC-21, AC-30).
- Персональні дані обробляє тільки локальний AI Provider (spec §6.1).
- Система не приховує автоматизацію та не обходить CAPTCHA, вхід і `robots.txt` (sad §2).
- Кожна нова таблиця ізольована за акаунтом; чужий рядок дає 404 (AC-22).
- Журнал і Telegram не містять компанії, посади, відповідей і тексту документів (sad §8).
- Прийнятий ризик: власник інсталяції може скинути PIN іншого акаунту.
- Залишковий ризик: доки Job Seeker не встановив PIN, людина в локальній мережі може встановити його у браузері. Установіть PIN перед першим запуском.
- `*.sql` приховує `.gitignore`; міграції потребують `git add -f`.
