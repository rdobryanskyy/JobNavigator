---
status: Draft
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead", "Security Lead"]
updated_at: "2026-12-23"
feature_size: M
---

# API sync report — automatic-application

**Artifacts:** `contracts/openapi.yaml` (38 операцій), `contracts/events.md` (5 подій).
**Sources:** `data-model.md`, `migrations/01`–`13`, `sad.md` §5–§8, `spec.md` §4–§6, ADR-0001–ADR-0009, `CONTEXT.md`, наявний код backend.
**Surfaces:** `backend-service` → OpenAPI; `worker` → `events.md`; `web-frontend` використовує OpenAPI.

## Section A — field origins

Операції мають спільні схеми через `$ref`, тому кожен рядок стосується поля схеми. Друга таблиця показує, які операції використовують схему. Разом 196 полів: high — 159, medium — 32, low — 5.

`low` означає задекларовану неповноту: поле потрібне контракту, але жодне джерело його не називає. Усі такі поля — ключі та ознаки елементів JSON (OQ-07).

| schema_path | origin | confidence |
|---|---|---|
| Error.code | домовленість `module.error_name` | high |
| Error.message | домовленість | high |
| Error.details | домовленість | high |
| MiddlewareError.detail | наявний код → `backend/main.py` | high |
| UnlockRequest.pin | наявна схема → `accounts.pin_hash`; формат із `valid_pin_format` | high |
| UnlockState.has_pin | наявна схема → `accounts.pin_hash` | high |
| UnlockState.unlocked_until | ADR-0006 (15 хв); cookie і пам'ять сервера, колонки немає | medium |
| ApplicationCreate.job_id | data-model.md → `application_packages.job_id` (FK, UNIQUE) | high |
| ApplicationCreate.form_url | data-model.md → `application_packages.form_url` | high |
| ApplicationCreate.company | data-model.md → `application_packages.company` | high |
| ApplicationPrepare.form_url | data-model.md → `application_packages.form_url` | high |
| ApplicationPrepare.company | data-model.md → `application_packages.company` | high |
| ApplicationSummary.id | data-model.md → `application_packages.id` | high |
| ApplicationSummary.job_id | data-model.md → `application_packages.job_id` (NULL після видалення) | high |
| ApplicationSummary.company | data-model.md → `application_packages.company` (NULL — невідомий) | high |
| ApplicationSummary.title | data-model.md → `application_packages.title` | high |
| ApplicationSummary.origin | data-model.md → `application_packages.origin` (enum) | high |
| ApplicationSummary.status | data-model.md → `application_packages.status` (enum, SAD §5) | high |
| ApplicationSummary.reason_code | data-model.md → `application_packages.reason_code` (≤40) | high |
| ApplicationSummary.ats | data-model.md → `application_packages.ats` (≤32) | high |
| ApplicationSummary.submitted_at | data-model.md → `application_packages.submitted_at` | high |
| ApplicationSummary.submitted_via | data-model.md → `application_packages.submitted_via` (enum) | high |
| ApplicationSummary.copies_purged_at | data-model.md → `application_packages.copies_purged_at` | high |
| ApplicationSummary.created_at | data-model.md → `application_packages.created_at` | high |
| ApplicationSummary.updated_at | data-model.md → `application_packages.updated_at` | high |
| ApplicationDetail.company_id | data-model.md → `application_packages.company_id` | high |
| ApplicationDetail.resume_id | data-model.md → `application_packages.resume_id` | high |
| ApplicationDetail.cover_letter_id | data-model.md → `application_packages.cover_letter_id` | high |
| ApplicationDetail.application_id | data-model.md → `application_packages.application_id` | high |
| ApplicationDetail.reason_detail | data-model.md → `application_packages.reason_detail` | high |
| ApplicationDetail.form_url | data-model.md → `application_packages.form_url` | high |
| ApplicationDetail.form_source | data-model.md → `application_packages.form_source` (enum) | high |
| ApplicationDetail.form_read_status | data-model.md → `application_packages.form_read_status` (enum) | high |
| ApplicationDetail.consents | data-model.md → `application_packages.consents` | high |
| ApplicationDetail.facts | data-model.md → `application_packages.facts` | high |
| ApplicationDetail.open_items | data-model.md → `application_packages.open_items` | high |
| ApplicationDetail.questions | data-model.md → `application_packages.form_structure` + `application_packages.answers` | high |
| ApplicationDetail.current_snapshot | data-model.md → `package_snapshots`, найбільша `version` | high |
| ApplicationDetail.submissions | data-model.md → `submissions.package_id` | high |
| Question.question_id | технічний ключ; джерело не називає його | low |
| Question.text | data-model.md → JSON-елемент `form_structure`; форму елемента модель не визначає | medium |
| Question.required | data-model.md → JSON-елемент `form_structure`; форму елемента модель не визначає | medium |
| Question.options | data-model.md → JSON-елемент `form_structure`; форму елемента модель не визначає | medium |
| Question.kind | data-model.md → `verified_answers.kind` (enum), визначено для питання | medium |
| Question.country | spec AC-09, AC-32; `verified_answers.country` | medium |
| Question.value | data-model.md → JSON-елемент `answers`; форму елемента модель не визначає | medium |
| Question.source | spec AC-01, AC-08; значення enum — пропозиція контракту | medium |
| Question.verified_answer_id | data-model.md → `package_snapshots.answers`, «verified_answer_id» | high |
| Consent.consent_id | технічний ключ; джерело не називає його | low |
| Consent.text | data-model.md → JSON-елемент `consents`; форму елемента модель не визначає | medium |
| Consent.required | spec AC-13, AC-24; `form_structure` має обов'язковість згод | medium |
| Consent.accepted | data-model.md → JSON-елемент `consents`; форму елемента модель не визначає | medium |
| Fact.fact_id | технічний ключ; джерело не називає його | low |
| Fact.text | data-model.md → JSON-елемент `facts`; форму елемента модель не визначає | medium |
| Fact.document | похідне: де стоїть факт; джерело не називає поле | low |
| Fact.source | spec AC-02; ADR-0008 | medium |
| Fact.source_ref | ADR-0008, посилання на джерело | medium |
| OpenItem.kind | spec AC-02, AC-04, AC-07; `open_items` без визначеної форми | medium |
| OpenItem.ref_id | технічний ключ; джерело не називає його | low |
| OpenItem.suggested_answer | spec AC-07, ймовірна Verified Answer | medium |
| ApplicationDraftUpdate.open_answers | spec AC-08; `application_packages.answers` | medium |
| ApplicationDraftUpdate.consents | spec AC-24; `application_packages.consents` | medium |
| ApplicationDraftUpdate.fact_edits | spec AC-02; sad.md Flow 4, «передає новий текст» | medium |
| ApprovalRequest.snapshot_sha256 | data-model.md → `submissions.snapshot_sha256` (64) | high |
| ApprovalRequest.different_company_entry_ids | data-model.md → `company_confirmations.blocklist_entry_id` | high |
| ApprovalRequest.different_role_from | data-model.md → `role_confirmations.previous_*` | high |
| PreviousRef.package_id | data-model.md → `role_confirmations.previous_package_id` | high |
| PreviousRef.application_id | data-model.md → `role_confirmations.previous_application_id` | high |
| QuestionAnswer.kind | data-model.md → `verified_answers.kind` | high |
| QuestionAnswer.country | data-model.md → `verified_answers.country` | high |
| QuestionAnswer.value | data-model.md → `verified_answers.value` | high |
| QuestionAnswer.verified_answer_id | data-model.md → `answer_phrasings.verified_answer_id` | high |
| FactConfirmation.text | data-model.md → `verified_answers.value` (kind `fact`) | high |
| ManualSubmission.submitted_at | data-model.md → `application_packages.submitted_at` | high |
| ApplicationPage.items | похідне (cursor wrapper) | high |
| ApplicationPage.has_next | похідне (cursor wrapper) | high |
| ApplicationPage.has_prev | похідне (cursor wrapper) | high |
| ApplicationPage.next_cursor | похідне (cursor wrapper); непрозорий рядок, бо сортування — за `updated_at` або `created_at` | high |
| Snapshot.id | data-model.md → `package_snapshots.id` | high |
| Snapshot.version | data-model.md → `package_snapshots.version` | high |
| Snapshot.sha256 | data-model.md → `package_snapshots.sha256` (64) | high |
| Snapshot.has_cover_letter | похідне: `package_snapshots.cover_letter_pdf` не NULL | high |
| Snapshot.created_at | data-model.md → `package_snapshots.created_at` | high |
| SubmissionSummary.id | data-model.md → `submissions.id` | high |
| SubmissionSummary.package_id | data-model.md → `submissions.package_id` | high |
| SubmissionSummary.mode | data-model.md → `submissions.mode` (enum) | high |
| SubmissionSummary.status | data-model.md → `submissions.status` (enum, SAD §5) | high |
| SubmissionSummary.attempt | data-model.md → `submissions.attempt` | high |
| SubmissionSummary.reason_code | data-model.md → `submissions.reason_code` (≤40) | high |
| SubmissionSummary.approved_at | data-model.md → `submissions.approved_at` | high |
| SubmissionSummary.created_at | data-model.md → `submissions.created_at` | high |
| SubmissionSummary.started_at | data-model.md → `submissions.started_at` | high |
| SubmissionSummary.clicked_at | data-model.md → `submissions.clicked_at` | high |
| SubmissionSummary.finished_at | data-model.md → `submissions.finished_at` | high |
| SubmissionSummary.resolved_at | data-model.md → `submissions.resolved_at` | high |
| SubmissionSummary.marked_error_at | data-model.md → `submissions.marked_error_at` | high |
| SubmissionSummary.company | data-model.md → `application_packages.company` | high |
| SubmissionSummary.title | data-model.md → `application_packages.title` | high |
| SubmissionSummary.approval_expires_at | похідне: `approved_at` + 72 год (AC-05) | medium |
| SubmissionDetail.reason_detail | data-model.md → `submissions.reason_detail` | high |
| SubmissionDetail.confirmation_text | data-model.md → `submissions.confirmation_text` | high |
| SubmissionDetail.content | data-model.md → `submissions.snapshot_id` (NULL після AC-31) | high |
| SubmissionContent.snapshot | data-model.md → `package_snapshots` | high |
| SubmissionContent.form_url | data-model.md → `package_snapshots.form_url` | high |
| SubmissionContent.consents | data-model.md → `package_snapshots.consents` | high |
| SubmissionContent.facts | data-model.md → `package_snapshots.facts` | high |
| SubmissionContent.questions | data-model.md → `package_snapshots.answers` | high |
| SubmissionResult.received | spec AC-21; записується у `submissions.status` і `resolved_at` | medium |
| SubmissionPage.items | похідне (cursor wrapper) | high |
| SubmissionPage.has_next | похідне (cursor wrapper) | high |
| SubmissionPage.has_prev | похідне (cursor wrapper) | high |
| SubmissionPage.next_cursor | похідне (cursor wrapper); непрозорий рядок, бо сортування — за `updated_at` або `created_at` | high |
| SendingState.stopped_at | data-model.md → `apply_settings.sending_stopped_at` | high |
| SendingState.unattended_enabled | похідне: `apply_settings.unattended_enabled_at` не NULL | high |
| SendingState.queued_count | похідне: кількість `submissions` у стані `queued` | medium |
| SendingState.running | похідне: `submissions` у стані `running` або `clicking` | medium |
| SendingState.worker_last_seen_at | data-model.md → `apply_worker_state.last_seen_at` | high |
| SendingState.next_submission_not_before | похідне: `apply_worker_state.last_submission_finished_at` + 2 хв | medium |
| UnattendedState.enabled_at | data-model.md → `apply_settings.unattended_enabled_at` | high |
| UnattendedState.off_reason | data-model.md → `apply_settings.unattended_off_reason` (≤40); значення enum — пропозиція контракту | high |
| UnattendedState.min_score | data-model.md → `apply_settings.min_score` (70–100, default 80) | high |
| UnattendedState.daily_limit | data-model.md → `apply_settings.daily_limit` (1–10, default 5) | high |
| UnattendedState.used_today | похідне: `submissions.started_at` за день, `Europe/Berlin` (AC-13) | medium |
| UnattendedState.allowed_ats | data-model.md → `apply_settings.allowed_ats` | high |
| UnattendedState.supported_ats | ADR-0005, список адаптерів у коді; колонки немає | medium |
| UnattendedState.trial_run | похідне (AC-12) | medium |
| TrialRun.confirmed | похідне: `submissions` з `confirmed` і `mode = approval` після `trial_run_since` | medium |
| TrialRun.required | spec AC-12, 20 | medium |
| TrialRun.remaining | похідне (AC-12) | medium |
| TrialRun.since | data-model.md → `apply_settings.trial_run_since` | high |
| UnattendedEnable.allowed_ats | data-model.md → `apply_settings.allowed_ats` (≥ 1, AC-25) | high |
| UnattendedEnable.min_score | data-model.md → `apply_settings.min_score` (70–100) | high |
| UnattendedEnable.daily_limit | data-model.md → `apply_settings.daily_limit` (1–10) | high |
| SendLimitsUpdate.allowed_ats | data-model.md → `apply_settings.allowed_ats` | high |
| SendLimitsUpdate.min_score | data-model.md → `apply_settings.min_score` (70–100) | high |
| SendLimitsUpdate.daily_limit | data-model.md → `apply_settings.daily_limit` (1–10) | high |
| BlocklistEntry.id | data-model.md → `blocklist_entries.id` | high |
| BlocklistEntry.name | data-model.md → `blocklist_entries.name` | high |
| BlocklistEntry.kind | data-model.md → `blocklist_entries.kind` (enum) | high |
| BlocklistEntry.created_at | data-model.md → `blocklist_entries.created_at` | high |
| BlocklistEntryCreate.name | data-model.md → `blocklist_entries.name` | high |
| BlocklistEntryCreate.kind | data-model.md → `blocklist_entries.kind` (без `current_employer`) | high |
| BlocklistPage.items | похідне (cursor wrapper) | high |
| BlocklistPage.has_next | похідне (cursor wrapper) | high |
| BlocklistPage.has_prev | похідне (cursor wrapper) | high |
| BlocklistPage.next_cursor | похідне (cursor wrapper); непрозорий рядок, бо сортування — за `updated_at` або `created_at` | high |
| BlocklistPage.no_current_employer_confirmed_at | data-model.md → `apply_settings.no_current_employer_confirmed_at` | high |
| CurrentEmployer.name | data-model.md → `blocklist_entries.name` | high |
| CurrentEmployer.related | data-model.md → `blocklist_entries.name` (kind `related`) | high |
| CurrentEmployer.no_current_employer | data-model.md → `apply_settings.no_current_employer_confirmed_at` | high |
| CurrentEmployerState.current_employer | data-model.md → `blocklist_entries.kind` = `current_employer` | high |
| CurrentEmployerState.related | data-model.md → `blocklist_entries.kind` = `related` | high |
| CurrentEmployerState.no_current_employer_confirmed_at | data-model.md → `apply_settings.no_current_employer_confirmed_at` | high |
| VerifiedAnswer.id | data-model.md → `verified_answers.id` | high |
| VerifiedAnswer.kind | data-model.md → `verified_answers.kind` (enum) | high |
| VerifiedAnswer.country | data-model.md → `verified_answers.country` (2) | high |
| VerifiedAnswer.value | data-model.md → `verified_answers.value` | high |
| VerifiedAnswer.origin | data-model.md → `verified_answers.origin` (enum) | high |
| VerifiedAnswer.confirmed_at | data-model.md → `verified_answers.confirmed_at` | high |
| VerifiedAnswer.created_at | data-model.md → `verified_answers.created_at` | high |
| VerifiedAnswer.updated_at | data-model.md → `verified_answers.updated_at` | high |
| VerifiedAnswer.expires_at | похідне: `confirmed_at` + 90 днів (AC-07) | medium |
| VerifiedAnswer.phrasings | data-model.md → `answer_phrasings.verified_answer_id` | high |
| AnswerPhrasing.id | data-model.md → `answer_phrasings.id` | high |
| AnswerPhrasing.text | data-model.md → `answer_phrasings.text` | high |
| AnswerPhrasing.lang | data-model.md → `answer_phrasings.lang` (2) | high |
| VerifiedAnswerCreate.kind | data-model.md → `verified_answers.kind` | high |
| VerifiedAnswerCreate.country | data-model.md → `verified_answers.country` | high |
| VerifiedAnswerCreate.value | data-model.md → `verified_answers.value` | high |
| VerifiedAnswerUpdate.value | data-model.md → `verified_answers.value` | high |
| VerifiedAnswerChange.answer | data-model.md → `verified_answers` | high |
| VerifiedAnswerChange.cancelled_submission_ids | data-model.md §Data rules, скасовані `submissions.id` | medium |
| VerifiedAnswerPage.items | похідне (cursor wrapper) | high |
| VerifiedAnswerPage.has_next | похідне (cursor wrapper) | high |
| VerifiedAnswerPage.has_prev | похідне (cursor wrapper) | high |
| VerifiedAnswerPage.next_cursor | похідне (cursor wrapper); непрозорий рядок, бо сортування — за `updated_at` або `created_at` | high |
| ContentConfirmation.content_hash | data-model.md → `resumes.master_confirmed_hash` / `companies.apply_confirmed_hash` (64) | high |
| MasterCv.resume_id | наявна схема → `resumes.id` (`is_base`) | high |
| MasterCv.name | наявна схема → `resumes.name` | high |
| MasterCv.content_hash | похідне: SHA-256 `resumes.json_data` | high |
| MasterCv.confirmed | похідне: хеш = `resumes.master_confirmed_hash` | high |
| MasterCv.confirmed_at | data-model.md → `resumes.master_confirmed_at` | high |
| MasterCvPage.items | похідне (cursor wrapper) | high |
| MasterCvPage.has_next | похідне (cursor wrapper) | high |
| MasterCvPage.has_prev | похідне (cursor wrapper) | high |
| MasterCvPage.next_cursor | похідне (cursor wrapper); непрозорий рядок, бо сортування — за `updated_at` або `created_at` | high |
| ApplyCompany.company_id | наявна схема → `companies.id` | high |
| ApplyCompany.name | наявна схема → `companies.name` | high |
| ApplyCompany.scrape_urls | наявна схема → `companies.scrape_urls` | high |
| ApplyCompany.content_hash | похідне: SHA-256 `name` + `scrape_urls` | high |
| ApplyCompany.confirmed | похідне: хеш = `companies.apply_confirmed_hash` | high |
| ApplyCompany.confirmed_at | data-model.md → `companies.apply_confirmed_at` | high |
| ApplyCompanyPage.items | похідне (cursor wrapper) | high |
| ApplyCompanyPage.has_next | похідне (cursor wrapper) | high |
| ApplyCompanyPage.has_prev | похідне (cursor wrapper) | high |
| ApplyCompanyPage.next_cursor | похідне (cursor wrapper); непрозорий рядок, бо сортування — за `updated_at` або `created_at` | high |

| Schema | Operations |
|---|---|
| `Error` | 32 операцій |
| `MiddlewareError` | 38 операцій |
| `UnlockRequest` | unlockWithPin |
| `UnlockState` | getUnlock, unlockWithPin |
| `ApplicationCreate` | createApplication |
| `ApplicationPrepare` | prepareApplicationAgain |
| `ApplicationSummary` | 10 операцій |
| `ApplicationDetail` | getApplication, answerQuestion, confirmFact |
| `Question` | getApplication, answerQuestion, confirmFact, getSubmission |
| `Consent` | getApplication, answerQuestion, confirmFact, getSubmission |
| `Fact` | getApplication, answerQuestion, confirmFact, getSubmission |
| `OpenItem` | getApplication, answerQuestion, confirmFact |
| `ApplicationDraftUpdate` | updateApplicationDraft |
| `ApprovalRequest` | approveApplication |
| `PreviousRef` | approveApplication |
| `QuestionAnswer` | answerQuestion |
| `FactConfirmation` | confirmFact |
| `ManualSubmission` | markSubmittedManually |
| `ApplicationPage` | listApplications |
| `Snapshot` | getApplication, answerQuestion, confirmFact, getSubmission |
| `SubmissionSummary` | 12 операцій |
| `SubmissionDetail` | getSubmission |
| `SubmissionContent` | getSubmission |
| `SubmissionResult` | resolveSubmission |
| `SubmissionPage` | listSubmissions |
| `SendingState` | getSending, stopSending, resumeSending |
| `UnattendedState` | getUnattended, enableUnattended, updateSendLimits, disableUnattended |
| `TrialRun` | getUnattended, enableUnattended, updateSendLimits, disableUnattended |
| `UnattendedEnable` | enableUnattended |
| `SendLimitsUpdate` | updateSendLimits |
| `BlocklistEntry` | listBlocklist, createBlocklistEntry, setCurrentEmployer |
| `BlocklistEntryCreate` | createBlocklistEntry |
| `BlocklistPage` | listBlocklist |
| `CurrentEmployer` | setCurrentEmployer |
| `CurrentEmployerState` | setCurrentEmployer |
| `VerifiedAnswer` | getApplication, answerQuestion, confirmFact, listVerifiedAnswers, createVerifiedAnswer, updateVerifiedAnswer, deleteVerifiedAnswer |
| `AnswerPhrasing` | getApplication, answerQuestion, confirmFact, listVerifiedAnswers, createVerifiedAnswer, updateVerifiedAnswer, deleteVerifiedAnswer |
| `VerifiedAnswerCreate` | createVerifiedAnswer |
| `VerifiedAnswerUpdate` | updateVerifiedAnswer |
| `VerifiedAnswerChange` | updateVerifiedAnswer, deleteVerifiedAnswer |
| `VerifiedAnswerPage` | listVerifiedAnswers |
| `ContentConfirmation` | confirmMasterCv, confirmApplyCompany |
| `MasterCv` | listMasterCvs, confirmMasterCv |
| `MasterCvPage` | listMasterCvs |
| `ApplyCompany` | listApplyCompanies, confirmApplyCompany |
| `ApplyCompanyPage` | listApplyCompanies |

Значення `ReasonCode` теж є пропозицією контракту: модель називає тільки `answer_removed`, решту виведено з AC (OQ-07).

## Section B — drift findings

### Forward: чи контракт правильно виведено

| # | Check | Result | Diagnostic |
|---|---|---|---|
| 1 | Endpoint ↔ data-model (core) | ✓ | Кожна операція читає або змінює сутність моделі. Виняток: `getUnlock` і `unlockWithPin` використовують наявний `accounts.pin_hash` і пам'ять сервера (ADR-0006) |
| 2 | Error code ↔ repo error definition (core) | ✓ із приміткою | Центрального списку кодів у репозиторії немає; форма — `APIError` у `backend/api/errors.py`. `job.not_found` уже є. 40 кодів `apply.*` — пропозиція контракту |
| 3 | Validation ↔ constraint (core) | ✓ (OQ-08 закрито) | Довжини, enum і діапазони збігаються. Модель обіцяє одну відповідь на тип і країну, але індекс не охоплює рядки без країни |
| 4 | OpenAPI ↔ sequence (supporting) | ✗ → OQ-02, OQ-05 | Гілки §6 мають відповіді, але кілька відповідей не мають гілки в §6 |

### Back-feed: acceptance criteria → контракт

| AC | Contract |
|---|---|
| AC-01 | `createApplication`, `getApplication`, `getSnapshotDocument` |
| AC-02 | `approveApplication` 422 `apply.fact_without_source`; `confirmFact`; `updateApplicationDraft`; `listVerifiedAnswers`; `deleteVerifiedAnswer` |
| AC-03 | `approveApplication` 202; `confirmation_text` у `getSubmission` |
| AC-04 | `approveApplication` 422 `apply.incomplete` |
| AC-05 | `snapshot_sha256`, 409 `apply.snapshot_outdated`, `approval_expires_at`, `content_changed`, `approval_expired` |
| AC-06 | 409 `apply.vacancy_closed`; `ReasonCode.vacancy_closed` |
| AC-07 | `answerQuestion`, `updateVerifiedAnswer`, `expires_at`, `OpenItem.suggested_answer` |
| AC-08 | `Question.source = model_draft`; `updateApplicationDraft`; `answerQuestion` |
| AC-09 | 422 `apply.country_mismatch`; `Question.country` |
| AC-10 | `getApplication` у стані `handoff`; `ReasonCode` |
| AC-11 | `createApplication` → `channel_unsupported` |
| AC-12 | `getUnattended`; `enableUnattended` 409 `apply.trial_run_incomplete` |
| AC-13 | `events.md`, `apply.submission_requested.v1`; `used_today` |
| AC-14 | `reason_code` у `listApplications` і `getApplication` |
| AC-15 | `stopSending`, `listSubmissions`, `cancelSubmission`, `resumeSending` |
| AC-16 | `markSubmissionError`; `off_reason`; `events.md` |
| AC-17 | 409 `apply.blocklist_match`, `apply.company_similar`; `different_company_entry_ids`; Blocklist |
| AC-18 | 422 `apply.current_employer_missing`; `setCurrentEmployer` |
| AC-19 | `company: null`; `employer_unknown` |
| AC-20 | `getSubmission`, `getSnapshotDocument` |
| AC-21 | `resolveSubmission`; 409 `apply.submission_exists` |
| AC-22 | 404 для чужого рядка; списки й налаштування — тільки свій акаунт |
| AC-23 | 409 `apply.role_similar`, `apply.already_applied`; `different_role_from` |
| AC-24 | `Consent.required`, `Consent.accepted`; `updateApplicationDraft` |
| AC-25 | `enableUnattended`, `updateSendLimits`; 422 `apply.out_of_range`, `apply.no_allowed_ats` |
| AC-26 | `markSubmittedManually` |
| AC-27 | стан `paused`; `ai_unavailable` |
| AC-28 | 403 `apply.human_only`, `apply.pin_required` |
| AC-29 | `daily_limit_reached`; `enabled_at`; дострокове схвалення через `approveApplication` |
| AC-30 | `attempt`, `technical_failure`; `events.md` Retry |
| AC-31 | `deleteApplicationCopies`; `content: null` |
| AC-32 | `VerifiedAnswer.country`; `createVerifiedAnswer` |
| AC-33 | `getUnlock`, `unlockWithPin`; `x-requires-pin-unlock`; 403 `apply.pin_required`, `apply.pin_not_set`, `apply.human_only`; `hidden` |
| AC-34 | Поза цим контрактом: наявні маршрути PIN і документів; `getSnapshotDocument` потребує PIN |
| AC-35 | `listMasterCvs`, `confirmMasterCv`; 409 `apply.master_cv_not_confirmed` |
| AC-36 | `listApplyCompanies`, `confirmApplyCompany`; `ReasonCode` |
| AC-37 | `createApplication` і `prepareApplicationAgain` з `form_url`; 422 `apply.form_url_not_allowed` |
| AC-38 | `withdrawApplication`, `disableUnattended` |
| AC-39 | `supported_ats` у `getUnattended`; 422 `apply.ats_not_supported`; `handoff` |
| AC-40 | `updateVerifiedAnswer`, `deleteVerifiedAnswer`; `ReasonCode` |

**Операції без власного AC:** немає. AC-33–AC-38 охоплюють операції, які раніше не мали AC (OQ-03, OQ-04).

**Гілки §6 → відповіді:** усі `alt`-гілки з HTTP-наслідком мають відповідь. Гілки worker (Critical flow 1, Critical flow 2, Flow 5, Flow 7, Flow 9) описує `events.md`.

## Decisions

Рішення Job Seeker, 2026-12-23:

| Topic | Decision |
|---|---|
| Перегляд Blocklist | Потребує PIN. Тому списки без PIN показують `hidden` замість причин, які розкривають Blocklist |
| Нова копія після зміни вакансії або форми | Система сама починає підготовку знову: `preparing` → `ready` |
| Дії без AC | `withdrawApplication` і `disableUnattended` входять до контракту |
| Master CV | Один на акаунт; нове підтвердження скасовує попереднє |

Рішення етапу `api`:

| Topic | Decision | Reason |
|---|---|---|
| Підтвердження в Approval | `approveApplication` приймає підтвердження іншої компанії та іншої посади | Flow 10 і Flow 12 зберігають підтвердження та Submission одним кроком |
| PIN власника інсталяції | Не відкриває дії іншого акаунту | spec §6.1: дозволи має тільки власник акаунту |
| `Idempotency-Key` | `createApplication`, `prepareApplicationAgain`, `approveApplication`; 24 год у пам'яті процесу | Ці виклики передають роботу worker. Колонки немає; після перезапуску захищають унікальні індекси |
| `resumeSending` без ключа | Повтор задає той самий стан | Дія ідемпотентна сама |

## Deviations from defaults

| Default | Contract | Reason |
|---|---|---|
| Глобальний `BearerAuth` | Cookie `jn_session` + `jn_account` або заголовки `X-API-Key` + `X-Account-Token` | Backend не читає `Authorization: Bearer`. Deviation by ADR-0006: дії тільки для людини приймають лише cookie. Попередні контракти job-feedback і translator називають Bearer помилково |
| `/api/v1/...` | `/api/apply/...` | Без ADR. Усі маршрути репозиторію мають префікс `/api`; `frontend/src/api.js` теж |
| Кожна помилка має `{code, message, details?}` | 401, 409 `account_changed` і 503 від middleware мають `{detail}` | Без ADR. Middleware спільний для всіх функцій, і dashboard читає `account_required`. 409 `account_changed` і 503 описано тільки у схемі `MiddlewareError` |
| Курсор — UUID | Непрозорий рядок | Список сортується за часом, а не за UUID |

## Open questions

Рішення для OQ-01–OQ-09 записано 2026-12-23 під час T40; вони відповідають коду. Одне питання відкрите: чернетка після `updateApplicationDraft` без PIN в Unattended Mode (ADR-0006).

| ID | Decision | Source |
|---|---|---|
| OQ-01 | Перегляд Blocklist потребує PIN; списки без PIN показують `hidden` | ADR-0006 |
| OQ-02 | Після `content_changed` систему запускає розклад. Вона робить не більше 3 автоматичних підготовок однієї Application, а потім передає її людині: `handoff` / `content_changed` | `preparation.py`, `MAX_AUTOMATIC_PREPARATIONS` |
| OQ-03 | AC-38 описує `withdrawApplication` і `disableUnattended` | spec AC-38 |
| OQ-04 | AC-33 (PIN), AC-35 (Master CV), AC-36 (компанії), AC-37 (вставлене посилання, нова підготовка) | spec |
| OQ-05 | Гілки без кроку в SAD §6 описує цей контракт. Після відповіді «не надійшла» Application має стан `ready` | `sending.py`, `resolve_result` |
| OQ-06 | Система читає одну форму не більше 2 разів, як і Submission до натискання (AC-30) | `worker.py`, `MAX_FORM_ATTEMPTS` |
| OQ-07 | Форму елементів `answers`, `consents`, `facts`, `open_items` і список `reason_code` визначає цей контракт. База може мати внутрішні ключі, але API їх не показує | `apply_views.py` |
| OQ-08 | Дублікат відхиляє код під блокуванням акаунту: 409 `apply.answer_exists`. `language_level` має одну відповідь на мову | `repo_settings.py`, `create_answer` |
| OQ-09 | Програма з API-ключем не змінює PIN; документи Application потребують PIN. Скидання PIN власником — прийнятий ризик | ADR-0006, AC-34 |

**Доповнення контракту під час реалізації:** 503 `apply.copy_failed` (`updateApplicationDraft`, `answerQuestion`, `confirmFact`); 422 `apply.invalid_value` з `field: Idempotency-Key` для ключа, який уже має інший запит; 409 `apply.master_cv_not_confirmed` для `enableUnattended`.

## Structural self-check

| Check | Result |
|---|---|
| `openapi-spec-validator`: OpenAPI 3.1 | PASS |
| Усі 250 прикладів відповідають схемам | PASS |
| Spectral `spectral:oas` | PASS, 0 помилок; 1 попередження (`info-contact`). Правило `duplicated-entry-in-enum` вимкнено, бо воно падає на значенні null; дублікати в enum перевірив окремий скрипт |
| Кожне поле схеми має рядок у Section A | PASS |
| Кожна операція має приклади запиту, успіху та помилки | PASS |
| Немає `nullable: true`, offset-пагінації та справжніх персональних даних | PASS |
