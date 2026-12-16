---
status: Draft
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-16"
feature_size: "XL"
---

# Test plan — job-navigator

> Source spec: `docs/features/job-navigator/spec.md`
> Data model: `docs/features/job-navigator/data-model.md`
> Runtime flows: `docs/features/job-navigator/sad.md` §6
> Size: XL — this file is a separate test plan (not inline in spec.md)

---

## 1. Coverage table

Each row maps one acceptance criterion from spec.md §5 to one or more named tests. The Level column uses the fixed vocabulary: `unit` / `integration` / `e2e-through-UI` / `component` / `load`.

> Legend: AC id → user story type. Each error or authorization AC has its own dedicated rows — never merged with a happy path.

### AC-01 (US-02) — happy path: search with filters

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 1.1 | search returns normalized jobs from all enabled sources sorted by AI score | integration | Response contains jobs from every enabled source; jobs are sorted by `ai_score` descending |
| 1.2 | search with date sort returns jobs ordered by `posted_at` descending | integration | Response is ordered by `posted_at` descending when sort mode is `date` |
| 1.3 | search with filters shows only matching jobs in the dashboard | e2e-through-UI | Dashboard shows only jobs that match the active Search Profile filters |

---

### AC-02 (US-04) — happy path: document generation

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 2.1 | language detector returns `de` for a German-language job posting | unit | Detector returns `de` |
| 2.2 | language detector returns `en` for an English-language job posting | unit | Detector returns `en` |
| 2.3 | language detector defaults to `de` for a bilingual job posting | unit | Detector returns `de` |
| 2.4 | every fact in generated Tailored CV has a source reference in Master CV | unit | Fact-verification function returns zero unsourced facts |
| 2.5 | document generation creates Tailored CV and Cover Letter in the detected language | integration | Both documents are saved with `language = detected_language`; each Tailored CV fact carries a `master_cv_section` reference |
| 2.6 | Job Seeker can override document language before generation | e2e-through-UI | Documents are generated in the language selected by the Job Seeker, not the detected language |

---

### AC-03 (US-05) — happy path: approval flow

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 3.1 | application transitions from Documents Ready to Approved on approve action | unit | State machine returns `Approved` state |
| 3.2 | application transitions to Withdrawn from Draft, Documents Ready, and Approved states | unit | State machine returns `Withdrawn` for all allowed source states |
| 3.3 | application cannot transition to Withdrawn from Applied state | unit | State machine raises an error |
| 3.4 | approve action persists Approved status and marks application as available for Autofill | integration | `applications.status = 'approved'` in the database after the approve API call |
| 3.5 | Job Seeker can review and approve an application through the approval UI | e2e-through-UI | Application status changes to Approved; Job Seeker sees a confirmation |

---

### AC-04 (US-01) — error: invalid job source configuration

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 4.1 | empty URL is rejected with a descriptive field error | unit | Validator returns an error that names the `url` field and states it must not be empty |
| 4.2 | unsupported adapter type is rejected with a descriptive field error | unit | Validator returns an error that names the `adapter_type` field and lists supported types |
| 4.3 | API returns a validation error with field names when source configuration is invalid | integration | Response body contains the field name and a human-readable reason for each invalid field; save does not happen |
| 4.4 | source form shows field-level errors and blocks the save button for invalid input | component | Error messages appear next to the invalid fields; the save button is disabled |

---

### AC-05 (US-04) — error: missing Master CV

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 5.1 | document generation service raises an error when no Master CV record exists | unit | Service raises `MasterCVMissingError` before calling the AI Provider |
| 5.2 | API returns an error message directing the user to upload Master CV when none exists | integration | Response status is an error; body contains a message that tells the Job Seeker to upload Master CV first |

---

### AC-06 (US-08) — authorization: Master CV is read-only for automated processes

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 6.1 | AI generation code path receives a read-only handle and cannot call any write method on Master CV | unit | Calling any write method on the read-only handle raises `ReadOnlyError`; original Master CV data is not changed |

---

### AC-07 (US-06) — authorization: Autofill guard

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 7.1 | Autofill is blocked for an application in Draft status | unit | Guard returns `blocked`; response includes a message that the application must be Approved |
| 7.2 | Autofill is blocked for an application in Documents Ready status | unit | Guard returns `blocked` |
| 7.3 | Autofill is blocked for an application in Withdrawn status | unit | Guard returns `blocked` |
| 7.4 | Autofill is permitted for an application in Approved status | unit | Guard returns `permitted` |

---

### AC-08 (US-07) — domain invariant: no duplicate Applied applications

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 8.1 | creating a second application for a job that already has an Applied application is blocked | unit | Service raises `DuplicateApplicationError` |
| 8.2 | the blocked response includes the existing Applied application ID and submission date | unit | Error object contains `existing_application_id` and `applied_at` |

---

### AC-09 (US-09) — domain invariant: two-stage deduplication

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 9.1 | a job with an identical content hash merges the new source instead of creating a duplicate | unit | Deduplication function returns `merge` action; no new Job record |
| 9.2 | a job with the same normalized company name and title at ≥ 80% similarity merges the new source | unit | Fuzzy-match function returns `merge` action |
| 9.3 | a job with no hash match and < 80% title/company similarity creates a new record | unit | Deduplication function returns `create` action |
| 9.4 | URL is not used as a deduplication criterion | unit | Two jobs with different URLs but identical hash are merged |
| 9.5 | deduplication pipeline correctly merges ≥ 90% of known duplicate pairs in a 100-job sample | integration | Merge rate ≥ 90% on the labeled sample set |

---

### AC-10 (US-04) — cross-context: stale job warning

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 10.1 | staleness check returns stale for a job not updated from source for more than 7 days | unit | Function returns `stale = true` with `days_since_update` |
| 10.2 | staleness check returns current for a job updated within 7 days | unit | Function returns `stale = false` |
| 10.3 | API returns a staleness warning with days since last update and source URL when job is stale | integration | Response body contains `stale = true`, `days_since_update`, and `source_url` before returning documents |
| 10.4 | Job Seeker sees a staleness warning and can cancel or proceed to document generation | e2e-through-UI | Warning dialog appears; Cancel returns to the job list; Proceed starts generation |

---

### AC-11 (US-03) — cross-context: AI Provider unavailable

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 11.1 | worker saves `scoring_status = unavailable` for a job after 3 retries when AI Provider is unreachable | integration | `jobs.scoring_status = 'unavailable'` in the database; no uncaught exception |
| 11.2 | API returns a job list with `scoring_status` flag when some jobs are unscored | integration | Response contains jobs with `ai_score = null` and `scoring_status = 'unavailable'` |
| 11.3 | dashboard shows jobs without scores and displays an AI scoring unavailable notification | e2e-through-UI | Job cards render without score; a notification banner states that AI scoring is temporarily unavailable |

---

### AC-12 (US-10) — happy path: adapter health display

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 12.1 | API returns health status, last success time, and error description for each adapter | integration | Response contains `health_status`, `last_success_at`, and `last_error` for every source |
| 12.2 | Source Registry shows working, error, and rate-limited status per adapter | e2e-through-UI | Each adapter card displays the correct status badge and error description |

---

### AC-13 (US-01) — happy path: source registry CRUD

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 13.1 | adding a source with a valid configuration persists it and returns the updated source list | integration | New source appears in `GET /sources` response after `POST /sources` |
| 13.2 | editing a source with valid configuration persists the change | integration | Updated fields appear in `GET /sources/:id` response |
| 13.3 | enabling a disabled source sets `is_enabled = true` | integration | `is_enabled = true` in the database after the enable API call |
| 13.4 | disabling an enabled source sets `is_enabled = false` | integration | `is_enabled = false` in the database after the disable API call |
| 13.5 | Source Registry UI shows the updated status after add, edit, enable, and disable operations | e2e-through-UI | Source list reflects each change immediately after the action |

---

### AC-14 (US-08) — happy path: Master CV upload and edit

| # | Test name | Level | Expected outcome |
|---|---|---|---|
| 14.1 | uploading a supported file format saves a new Master CV version and returns confirmation | integration | New version record exists in `master_cvs`; response contains a confirmation message |
| 14.2 | editing Master CV content saves a new version and returns confirmation | integration | New version record exists in `master_cvs` after the edit API call |
| 14.3 | Job Seeker sees a confirmation message after uploading or editing Master CV | e2e-through-UI | UI shows a success confirmation; the displayed Master CV reflects the new content |

---

## 2. Edge cases and boundary notes

These cases are covered by the dedicated error and authorization rows above. Additional boundaries:

- AC-04: empty string URL and URL with only whitespace are both invalid.
- AC-07: Autofill guard must check the in-memory state machine, not only the database value, to prevent race conditions.
- AC-08: "Applied" is the only status that blocks a new application. Draft, Documents Ready, Approved, and Withdrawn do not block creation.
- AC-09: Fuzzy match uses `normalized_company_name` and `normalized_title` (lowercase, punctuation removed). Raw fields are not used.
- AC-10: Staleness threshold is exactly 7 days. A job updated 7 days and 1 second ago is stale. A job updated exactly 7 days ago is current.

---

## 3. Integration strategy

### Dependency

All integration tests use an **ephemeral PostgreSQL 16 container** started before the suite and removed after. No production or shared database is used.

### Seed strategy

Each integration test suite starts with a known database state built by factory functions. Each factory creates the minimum set of records needed for one test. No test relies on data left by a previous test.

**Key factories:**

| Factory | Records created |
|---|---|
| `job_source_factory` | One `job_sources` row with configurable `adapter_type`, `url`, `is_enabled`, `health_status` |
| `job_factory` | One `jobs` row with configurable `content_hash`, `ai_score`, `scoring_status`, `last_updated_from_source` |
| `master_cv_factory` | One `master_cvs` row with a minimal structured CV |
| `application_factory` | One `applications` row with configurable `status`; links to a job and a master CV |
| `tailored_cv_factory` | One `tailored_cvs` row with fact-source links; links to a job and a master CV |

For AC-09 (deduplication accuracy), a labeled sample of 100 job pairs is stored as a fixture file. Each pair is labeled `duplicate` or `distinct`. The integration test runs the deduplication pipeline against the sample and checks that ≥ 90% of duplicate pairs are merged.

### Cleanup boundary

Cleanup is **per-suite**. The ephemeral container is created once per suite run and removed at the end. Each test truncates the tables it used in its teardown step. This prevents test ordering from affecting results and keeps suite startup time low.

### External AI Provider

Integration tests do not call a real AI Provider. The AI Provider is replaced by a **stub** that:
- Returns a fixed relevance score and explanation for scoring tests.
- Returns a fixed Tailored CV and Cover Letter for generation tests.
- Returns a timeout error for unavailability tests (AC-11).

The stub is not a mock of an internal module. It is a lightweight HTTP server that the test suite starts and stops. The application code is configured to call this server via the same environment variable it uses in production.

---

## 4. Load scenarios

Each numeric NFR from spec.md §6 has one load scenario.

### Load-01: search latency

| Parameter | Value |
|---|---|
| NFR source | spec.md §6 — Latency p95 — search ≤ 5000 ms |
| Scenario | 50 concurrent Job Seeker sessions each send a search request with a Search Profile filter |
| Precondition | Database contains 10 000 pre-scored jobs (seeded before the run) |
| Duration | 60 s |
| Metric | p95 response time for `GET /jobs/search` |
| Pass threshold | p95 ≤ 5000 ms; zero 5xx errors |
| Tool | The load tool already in the repo, or for example k6 or Locust |

### Load-02: CV generation latency

| Parameter | Value |
|---|---|
| NFR source | spec.md §6 — Latency p95 — CV generation ≤ 60 s (cloud AI) / ≤ 120 s (local AI) |
| Scenario | Sequential CV generation requests — one at a time, since generation is an AI-bound task |
| Precondition | A Master CV and 20 jobs are seeded; AI stub responds with realistic latency (5 s for cloud, 15 s for local) |
| Duration | 20 requests |
| Metric | p95 end-to-end time from `POST /applications/:id/generate-documents` to response |
| Pass threshold | p95 ≤ 60 s (cloud stub) / p95 ≤ 120 s (local stub) |
| Tool | The load tool already in the repo, or for example k6 or Locust |

### Load-03: AI scoring latency

| Parameter | Value |
|---|---|
| NFR source | spec.md §6 — Latency p95 — AI scoring ≤ 10 s (cloud) / ≤ 30 s (local) |
| Scenario | Worker scores a batch of 50 scraped jobs — scoring queue processes jobs sequentially |
| Precondition | 50 job records are in the database with `scoring_status = pending`; AI stub is running |
| Duration | Until all 50 jobs are scored |
| Metric | p95 time per job from queue pickup to `scoring_status = scored` |
| Pass threshold | p95 ≤ 10 s (cloud stub) / p95 ≤ 30 s (local stub) |
| Tool | The load tool already in the repo, or for example k6 or Locust |

---

## 5. CI placement

| Suite | When to run |
|---|---|
| unit | On every pull request — fast, no I/O dependency |
| component | On every pull request — in-process component rendering, no network |
| integration | On every pull request — ephemeral container starts and stops in CI |
| e2e-through-UI | On a nightly schedule and before each release candidate |
| load | On a weekly schedule and before each release candidate |

---

## 6. Open items

- Load stubs must reproduce the latency profile of the real AI Providers. The stub response times in Load-02 and Load-03 are estimates. Adjust them after the Stage 0 audit (see spec.md §8 OQ-01) measures actual AI Provider latency.
- The labeled 100-job sample for AC-09 deduplication accuracy must be collected from real German job boards before the integration test for AC-09.5 can run.
