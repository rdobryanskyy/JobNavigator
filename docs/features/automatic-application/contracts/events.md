---
status: Draft
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: M
---

# Events — automatic-application

Це асинхронний контракт між `backend` і `submitter` (worker) для потоків із `sad.md` §6. Брокера повідомлень немає: чергою є PostgreSQL (ADR-0002). Тому подія — це збережений стан рядка, а не окреме повідомлення. Поля `event_id` та конверта JSON теж немає: ідентифікатором є `id` рядка. Назви подій потрібні для задач, тестів і журналу.

## Channel: `application_packages` (читання форм)

- **Producer:** `backend`, `preparation.py`.
- **Consumers:** `submitter`, `worker.py`; результат читає `backend`.
- **Delivery:** at-least-once. Читання форми можна безпечно повторити.
- **Ordering:** за `form_requested_at`, найстаріший перший.

## Event: `apply.form_read_requested.v1`

```json
{
  "id": "application_packages.id (uuid)",
  "account_id": "uuid",
  "form_url": "varchar",
  "ats": "varchar(32) | null",
  "form_read_status": "requested",
  "form_requested_at": "timestamptz"
}
```

- **Required fields:** `id`, `account_id`, `form_url`, `form_read_status`, `form_requested_at`.
- **Origin:** sad.md §6 Critical flow 1 → «створює пакет і запит на читання форми»; Flow 3.
- **Backwards-compat policy:** тільки нові необов'язкові поля. `backend` і `submitter` мають один образ; після зміни треба перезапустити обидва (SAD §7).

## Event: `apply.form_read_finished.v1`

```json
{
  "id": "application_packages.id (uuid)",
  "form_read_status": "done | failed",
  "form_read_attempts": "integer",
  "form_structure": "json | null",
  "reason_code": "varchar(40) | null"
}
```

- **Producer / consumer:** `submitter` → `backend`.
- **Required fields:** `id`, `form_read_status`, `form_read_attempts`; `form_structure` для `done`; `reason_code` для `failed`.
- **Origin:** sad.md §6 Flow 3 → «зберігає структуру або причину, чому форму не прочитано».
- **Backwards-compat policy:** як у `apply.form_read_requested.v1`.

## Channel: `submissions` (черга відправлення)

- **Producer:** `backend` після Approval або `unattended.py` за розкладом.
- **Consumers:** `submitter`; результат читає `backend`.
- **Delivery:** натискання «відправити» — at-most-once. Стан `clicking` зберігається до натискання, тому збій дає `unconfirmed`, а не повтор.
- **Ordering:** за `created_at` у межах черги. Одна Submission одночасно на всю інсталяцію, пауза ≥ 2 хв (spec §6).

## Event: `apply.submission_requested.v1`

```json
{
  "id": "submissions.id (uuid)",
  "account_id": "uuid",
  "package_id": "uuid",
  "snapshot_id": "uuid",
  "snapshot_sha256": "varchar(64)",
  "mode": "approval | unattended",
  "approved_at": "timestamptz | null",
  "status": "queued",
  "created_at": "timestamptz"
}
```

- **Required fields:** усі; `approved_at` дорівнює null тільки для `unattended`.
- **Origin:** sad.md §6 Critical flow 1 → «ставить Submission у чергу»; Flow 7 → «ставить Submission у чергу без Approval».
- **Перевірки перед стартом:** зупинка акаунту, пауза, Blocklist, 72 години Approval, збіг хешу; для `unattended` також режим і денний ліміт. Перед натисканням worker перевіряє Blocklist ще раз.
- **Backwards-compat policy:** як у `apply.form_read_requested.v1`.

## Event: `apply.submission_finished.v1`

```json
{
  "id": "submissions.id (uuid)",
  "package_id": "uuid",
  "status": "confirmed | unconfirmed | failed | handoff | cancelled",
  "attempt": "integer",
  "reason_code": "varchar(40) | null",
  "confirmation_text": "text | null",
  "started_at": "timestamptz | null",
  "clicked_at": "timestamptz | null",
  "finished_at": "timestamptz"
}
```

- **Producer / consumer:** `submitter` → `backend` (сповіщення, dashboard, нова підготовка).
- **Required fields:** `id`, `package_id`, `status`, `attempt`, `finished_at`; `reason_code` для `failed`, `handoff` і `cancelled`.
- **Origin:** sad.md §6 Critical flow 1, Critical flow 2, Flow 5, Flow 7, Flow 9.
- **Наслідки для Application:**

| `status` | `reason_code` | Стан Application |
|---|---|---|
| `confirmed` | — | `submitted`, створено рядок трекера |
| `unconfirmed` | — | `unconfirmed` |
| `failed` | `technical_failure` | `handoff` |
| `handoff` | причини AC-10 | `handoff` |
| `cancelled` | `content_changed` | `preparing`: `backend` сам починає нову підготовку (рішення Job Seeker, 2026-12-23) |
| `cancelled` | `vacancy_closed` | `closed` |
| `cancelled` | `answer_removed` | `needs_input` |
| `cancelled` | інша причина | `ready` |

- **Backwards-compat policy:** як у `apply.form_read_requested.v1`.

## Channel: Telegram (сповіщення)

- **Producer:** `backend`.
- **Consumers:** Telegram-чат Job Seeker.
- **Delivery:** без гарантії; dashboard завжди показує повний стан.
- **Ordering:** none.

## Event: `apply.notification_sent.v1`

```json
{
  "kind": "unattended_stopped | result_unconfirmed | handoff_created | application_sent"
}
```

- **Required fields:** `kind`.
- **Origin:** sad.md §7 Monitoring; §6 Critical flow 2, Flow 5, Flow 7, Flow 9 → «надсилає нейтральне сповіщення».
- **Заборонено:** компанія, посада, посилання, відповіді та причина. Telegram отримує тільки нейтральний текст (SAD §3).
- **Backwards-compat policy:** тільки нові значення `kind`.

## Idempotency & retry

- **Idempotency:** `uq_application_packages_job` дозволяє один пакет на вакансію. `uq_submissions_package_live` дозволяє одну Submission у станах `queued`, `running`, `clicking`, `unconfirmed` або `confirmed` на пакет. Worker тримає одне блокування PostgreSQL (advisory lock) на всю інсталяцію.
- **Retry, Submission:** один повтор до натискання в межах тієї самої Submission (AC-30). Після натискання повтору немає. Затримку між спробами джерела не визначають.
- **Retry, читання форми:** `form_read_attempts` рахує спроби, але максимум не визначено (`# unresolved`, api-sync-report.md, OQ-06).
- **Dead-letter:** окремої черги немає. Після другої невдалої спроби Submission має `failed`, а Application переходить у `handoff`. Її завершує Job Seeker (sad.md §6 Flow 7).
- **Після перезапуску:** `queued` лишається; `running` з першою спробою повторюється один раз, з другою стає `failed`; `clicking` стає `unconfirmed`.

## Schema registry

- Registry: `docs/features/automatic-application/data-model.md` і `migrations/06`, `migrations/08`; після реалізації — `backend/models/db.py`.
- Validator: окремого інструмента в репозиторії немає. Значення кодів перевіряє Python (data-model.md, Entities).
