# Tracker — automatic-application

> Стан кожної задачі епіка. Коли `implement` робить commit задачі, він ставить стан `done`.
> States: `todo` · `in_progress` · `blocked` · `review` · `done`.

| # | Task | Layer | Owner | Estimate | Blocked by | Status |
|---|---|---|---|---|---|---|
| T1 | [Додати таблиці налаштувань, Verified Answer, Blocklist і колонки підтвердження](./t1-migration-settings-answers-blocklist.md) | migration | Rostyslav Dobryanskyy (Tech Lead) | M | — | done |
| T2 | [Додати таблиці пакетів, копій, Submission і підтверджень посади](./t2-migration-packages-submissions.md) | migration | Rostyslav Dobryanskyy (Tech Lead) | M | T1 | done |
| T3 | [Описати стани, причини, структури даних та умови Unattended Mode](./t3-domain-states-conditions.md) | domain | Rostyslav Dobryanskyy (Tech Lead) | M | — | done |
| T4 | [Порівнювати текст, компанії та назви посад](./t4-domain-text-company-role.md) | domain | Rostyslav Dobryanskyy (Tech Lead) | M | — | done |
| T5 | [Розпізнавати тип питання, країну та варіант відповіді німецькою й англійською](./t5-domain-questions.md) | domain | Rostyslav Dobryanskyy (Tech Lead) | M | T4 | done |
| T6 | [Зберігати налаштування, Verified Answer і Blocklist](./t6-infra-settings-repo.md) | infra | Rostyslav Dobryanskyy (Tech Lead) | M | T1, T4 | done |
| T7 | [Зберігати пакети, Submission і рядок трекера](./t7-infra-packages-repo.md) | infra | Rostyslav Dobryanskyy (Tech Lead) | M | T2, T3, T4 | done |
| T8 | [Створювати, перевіряти та видаляти незмінні копії](./t8-infra-snapshots.md) | infra | Rostyslav Dobryanskyy (Tech Lead) | M | T7 | done |
| T9 | [Відкривати дії тільки для людини за PIN](./t9-ports-pin-unlock.md) | ports | Rostyslav Dobryanskyy (Tech Lead) | M | — | done |
| T10 | [Закрити обхід PIN через API-ключ і через документи Application](./t10-ports-close-pin-bypasses.md) | ports | Rostyslav Dobryanskyy (Tech Lead) | M | T2, T9 | done |
| T11 | [Заборонити хмарний AI Provider під час підготовки](./t11-app-local-only-llm.md) | app | Rostyslav Dobryanskyy (Tech Lead) | S | — | done |
| T12 | [Перевіряти джерело кожного факту кодом](./t12-app-fact-sources.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T3, T4 | done |
| T13 | [Визначати Employer Form і надійні джерела](./t13-app-form-sources.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T1, T4 | done |
| T14 | [Знаходити, підтверджувати та видаляти Verified Answer](./t14-app-answers.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T3, T5, T6, T7 | done |
| T15 | [Створювати документи та чернетки тільки локальною моделлю](./t15-app-documents.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T11, T12 | done |
| T16 | [Керувати підготовкою Application від запиту до копії](./t16-app-preparation.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T8, T13, T14, T15, T19 | done |
| T17 | [Перевіряти Approval і ставити Submission у чергу](./t17-app-approval.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T8, T12, T13, T14 | done |
| T18 | [Зупиняти, відновлювати та завершувати Submission рішенням Job Seeker](./t18-app-sending-control.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T6, T7 | done |
| T19 | [Описати контракт адаптера та читати форму Greenhouse](./t19-infra-adapter-contract-greenhouse-read.md) | infra | Rostyslav Dobryanskyy (Tech Lead) | M | T3 | done |
| T20 | [Заповнювати й відправляти форму Greenhouse](./t20-infra-greenhouse-submit.md) | infra | Rostyslav Dobryanskyy (Tech Lead) | M | T5, T19 | done |
| T21 | [Читати, заповнювати й відправляти форму Personio](./t21-infra-personio-adapter.md) | infra | Rostyslav Dobryanskyy (Tech Lead) | M | T20 | done |
| T22 | [Запустити цикл worker і читання форм](./t22-app-worker-loop.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T7, T19 | done |
| T23 | [Виконувати Submission без повтору після натискання](./t23-app-worker-submission.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T4, T6, T8, T20, T22 | done |
| T24 | [Вибирати й відправляти вакансії в Unattended Mode](./t24-app-unattended.md) | app | Rostyslav Dobryanskyy (Tech Lead) | M | T3, T13, T16, T17, T18, T23 | done |
| T25 | [Додати контейнер submitter](./t25-wiring-submitter-container.md) | wiring | Rostyslav Dobryanskyy (Tech Lead) | S | T22 | done |
| T26 | [Додати запуски за розкладом, сповіщення та щоденну звірку](./t26-wiring-scheduler-notifications.md) | wiring | Rostyslav Dobryanskyy (Tech Lead) | M | T16, T24 | done |
| T27 | [Додати маршрути списку, створення, перегляду та чернетки Application](./t27-ports-applications.md) | ports | Rostyslav Dobryanskyy (Tech Lead) | M | T9, T16 | done |
| T28 | [Додати маршрути рішень Job Seeker щодо Application](./t28-ports-decisions.md) | ports | Rostyslav Dobryanskyy (Tech Lead) | M | T17, T18, T27 | done |
| T29 | [Додати маршрути Submission, зупинки та Unattended Mode](./t29-ports-sending-unattended.md) | ports | Rostyslav Dobryanskyy (Tech Lead) | M | T9, T18, T24 | done |
| T30 | [Додати маршрути Blocklist, Verified Answer і джерел](./t30-ports-settings.md) | ports | Rostyslav Dobryanskyy (Tech Lead) | M | T9, T13, T14 | done |
| T31 | [Створити екран Application зі списком і вікном PIN](./t31-ui-apply-shell.md) | ui | Rostyslav Dobryanskyy (Tech Lead) | M | T9 | done |
| T32 | [Показати Application для перевірки та Approval](./t32-ui-review-approve.md) | ui | Rostyslav Dobryanskyy (Tech Lead) | M | T28, T31 | done |
| T33 | [Показати чергу, зупинку, запис і Handoff](./t33-ui-queue-record-handoff.md) | ui | Rostyslav Dobryanskyy (Tech Lead) | M | T29, T31 | done |
| T34 | [Створити налаштування Blocklist, Verified Answer і джерел](./t34-ui-settings-answers-blocklist.md) | ui | Rostyslav Dobryanskyy (Tech Lead) | M | T30, T31 | done |
| T35 | [Створити налаштування Unattended Mode і Send Limits](./t35-ui-settings-unattended.md) | ui | Rostyslav Dobryanskyy (Tech Lead) | S | T29, T34 | done |
| T36 | [Додати вхід до Application з екранів Jobs, Companies і Persona](./t36-ui-entry-points.md) | ui | Rostyslav Dobryanskyy (Tech Lead) | S | T27, T30, T31 | done |
| T37 | [Зробити заповнення форм у розширенні точним для країни й варіанта](./t37-ports-extension-country.md) | ports | Rostyslav Dobryanskyy (Tech Lead) | S | — | done |
| T38 | [Перевірити чергу та зупинку на справжній PostgreSQL](./t38-tests-queue-postgres.md) | tests | Rostyslav Dobryanskyy (Tech Lead) | M | T23, T24 | done |
| T39 | [Перевірити головні сценарії через UI і швидкість списку](./t39-tests-e2e-performance.md) | tests | Rostyslav Dobryanskyy (Tech Lead) | M | T10, T21, T25, T26, T32, T33, T35, T36 | done |
| T40 | [Узгодити правові та проєктні документи з рішеннями](./t40-docs-legal-upstream.md) | docs | Rostyslav Dobryanskyy (Tech Lead) | S | — | todo |

**Total:** 40 tasks, ~37 person-days. S — до 0,5 дня, M — до 1 дня.
