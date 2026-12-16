# API Sync Report — job-navigator

**Generated:** 2026-12-16
**Contract:** `contracts/openapi.yaml`
**Sources:** `data-model.md`, `sad.md §6`, `spec.md §4–5`
**Size:** XL (from `.size`) — full surface derived.
**Auth note:** No security scheme. Single-user tool — localhost only (SAD §8, spec §3).
**Data-model gate:** `data-model.md` is present — fields derived from it (default path).

---

## Field-origins table

Each row is `operation.field → data-model origin → confidence`.

| Path | Field | Origin | Confidence |
|---|---|---|---|
| `GET /sources` → `JobSource` | `id` | `job_sources.id SERIAL PK` | High |
| `GET /sources` → `JobSource` | `name` | `job_sources.name TEXT NOT NULL` | High |
| `GET /sources` → `JobSource` | `adapter_type` | `job_sources.adapter_type TEXT NOT NULL` | High |
| `GET /sources` → `JobSource` | `url` | `job_sources.url TEXT NOT NULL` | High |
| `GET /sources` → `JobSource` | `schedule` | `job_sources.schedule TEXT nullable` | High |
| `GET /sources` → `JobSource` | `is_enabled` | `job_sources.is_enabled BOOLEAN NOT NULL DEFAULT true` | High |
| `GET /sources` → `JobSource` | `health_status` | `job_sources.health_status TEXT nullable` | High |
| `GET /sources` → `JobSource` | `last_run_at` | `job_sources.last_run_at TIMESTAMPTZ nullable` | High |
| `GET /sources` → `JobSource` | `last_success_at` | `job_sources.last_success_at TIMESTAMPTZ nullable` | High |
| `GET /sources` → `JobSource` | `last_error` | `job_sources.last_error TEXT nullable` | High |
| `GET /sources` → `JobSource` | `success_rate` | `job_sources.success_rate NUMERIC(5,2) nullable` | High |
| `GET /sources` → `JobSource` | `last_processed_hash` | **Not exposed** — internal idempotency key (sad.md Flow 4); no consumer use case | High |
| `GET /jobs` → `JobSummary` | `id` | `jobs.id SERIAL PK` | High |
| `GET /jobs` → `JobSummary` | `title` | `jobs.title TEXT NOT NULL` | High |
| `GET /jobs` → `JobSummary` | `company_name` | `jobs.company_name TEXT NOT NULL` | High |
| `GET /jobs` → `JobSummary` | `location` | `jobs.location TEXT nullable` | High |
| `GET /jobs` → `JobSummary` | `language` | `jobs.language TEXT nullable` | High |
| `GET /jobs` → `JobSummary` | `salary_min` | `jobs.salary_min NUMERIC nullable` | High |
| `GET /jobs` → `JobSummary` | `salary_max` | `jobs.salary_max NUMERIC nullable` | High |
| `GET /jobs` → `JobSummary` | `salary_currency` | `jobs.salary_currency TEXT nullable` | High |
| `GET /jobs` → `JobSummary` | `experience_level` | `jobs.experience_level TEXT nullable` | High |
| `GET /jobs` → `JobSummary` | `content_hash` | `jobs.content_hash TEXT NOT NULL UNIQUE` | High |
| `GET /jobs` → `JobSummary` | `ai_score` | `jobs.ai_score NUMERIC(5,2) nullable` | High |
| `GET /jobs` → `JobSummary` | `ai_score_explanation` | `jobs.ai_score_explanation TEXT nullable` | High |
| `GET /jobs` → `JobSummary` | `scoring_status` | `jobs.scoring_status TEXT NOT NULL DEFAULT 'pending'` | High |
| `GET /jobs` → `JobSummary` | `last_updated_from_source` | `jobs.last_updated_from_source TIMESTAMPTZ NOT NULL DEFAULT now()` | High |
| `GET /jobs` → `JobSummary` | `posted_at` | `jobs.posted_at TIMESTAMPTZ nullable` | High |
| `GET /jobs` → `JobPage` | `ai_scoring_unavailable` | Derived — true when any job in page has scoring_status=unavailable (AC-11, Flow 8) | High |
| `GET /jobs/{id}` → `JobDetail` | `description` | `jobs.description TEXT nullable` | High |
| `GET /jobs/{id}` → `JobDetail` | `url` | `jobs.url TEXT nullable` | High |
| `GET /jobs/{id}` → `JobDetail` | `sources[].job_source_id` | `job_source_jobs.job_source_id FK → job_sources.id` | High |
| `GET /jobs/{id}` → `JobDetail` | `sources[].source_url` | `job_source_jobs.source_url TEXT nullable` | High |
| `GET /jobs/{id}` → `JobDetail` | `sources[].scraped_at` | `job_source_jobs.scraped_at TIMESTAMPTZ NOT NULL` | High |
| `GET /jobs` → `JobSummary` | `normalized_title` | **Not exposed** — internal fuzzy-match column; no consumer use case | High |
| `GET /jobs` → `JobSummary` | `normalized_company_name` | **Not exposed** — internal fuzzy-match column; no consumer use case | High |
| `GET /search-profiles` → `SearchProfile` | `id` | `search_profiles.id SERIAL PK` | High |
| `GET /search-profiles` → `SearchProfile` | `name` | `search_profiles.name TEXT NOT NULL` | High |
| `GET /search-profiles` → `SearchProfile` | `job_titles` | `search_profiles.job_titles TEXT[] NOT NULL DEFAULT '{}'` | High |
| `GET /search-profiles` → `SearchProfile` | `skills` | `search_profiles.skills TEXT[] NOT NULL DEFAULT '{}'` | High |
| `GET /search-profiles` → `SearchProfile` | `locations` | `search_profiles.locations TEXT[] NOT NULL DEFAULT '{}'` | High |
| `GET /search-profiles` → `SearchProfile` | `salary_min` | `search_profiles.salary_min NUMERIC nullable` | High |
| `GET /search-profiles` → `SearchProfile` | `salary_max` | `search_profiles.salary_max NUMERIC nullable` | High |
| `GET /search-profiles` → `SearchProfile` | `languages` | `search_profiles.languages TEXT[] NOT NULL DEFAULT '{}'` | High |
| `GET /search-profiles` → `SearchProfile` | `experience_levels` | `search_profiles.experience_levels TEXT[] NOT NULL DEFAULT '{}'` | High |
| `GET /search-profiles` → `SearchProfile` | `is_active` | `search_profiles.is_active BOOLEAN NOT NULL DEFAULT true` | High |
| `GET /master-cv` → `MasterCV` | `id` | `master_cvs.id SERIAL PK` | High |
| `GET /master-cv` → `MasterCV` | `content` | `master_cvs.content TEXT nullable` | High |
| `GET /master-cv` → `MasterCV` | `file_path` | `master_cvs.file_path TEXT nullable` | High |
| `GET /master-cv` → `MasterCV` | `format` | `master_cvs.format TEXT NOT NULL — markdown/pdf/docx` | High |
| `GET /master-cv` → `MasterCV` | `file_name` | `master_cvs.file_name TEXT nullable` | High |
| `GET /master-cv` → `MasterCV` | `version` | `master_cvs.version INTEGER NOT NULL` | High |
| `GET /applications` → `Application` | `id` | `applications.id SERIAL PK` | High |
| `GET /applications` → `Application` | `job_id` | `applications.job_id FK → jobs.id NOT NULL` | High |
| `GET /applications` → `Application` | `status` | `applications.status TEXT NOT NULL DEFAULT 'draft'` | High |
| `GET /applications` → `Application` | `notes` | `applications.notes TEXT nullable` | High |
| `GET /applications` → `Application` | `stale_job_acknowledged` | `applications.stale_job_acknowledged BOOLEAN NOT NULL DEFAULT false` | High |
| `GET /applications` → `Application` | `submitted_at` | `applications.submitted_at TIMESTAMPTZ nullable` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `id` | `tailored_cvs.id SERIAL PK` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `application_id` | `tailored_cvs.application_id FK → applications.id NOT NULL UNIQUE` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `master_cv_id` | `tailored_cvs.master_cv_id FK → master_cvs.id NOT NULL` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `job_id` | `tailored_cvs.job_id FK → jobs.id NOT NULL` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `content` | `tailored_cvs.content TEXT nullable` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `file_path` | `tailored_cvs.file_path TEXT nullable` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `format` | `tailored_cvs.format TEXT NOT NULL` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `language` | `tailored_cvs.language TEXT NOT NULL — de or en` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `fact_sources` | `tailored_cvs.fact_sources JSONB nullable (ADR-0007)` | High |
| `POST /applications/{id}/documents` → `TailoredCV` | `unverified_facts` | `tailored_cvs.unverified_facts JSONB nullable (ADR-0007)` | High |
| `POST /applications/{id}/documents` → `CoverLetter` | `id` | `cover_letters.id SERIAL PK` | High |
| `POST /applications/{id}/documents` → `CoverLetter` | `application_id` | `cover_letters.application_id FK → applications.id NOT NULL UNIQUE` | High |
| `POST /applications/{id}/documents` → `CoverLetter` | `job_id` | `cover_letters.job_id FK → jobs.id NOT NULL` | High |
| `POST /applications/{id}/documents` → `CoverLetter` | `content` | `cover_letters.content TEXT nullable` | High |
| `POST /applications/{id}/documents` → `CoverLetter` | `file_path` | `cover_letters.file_path TEXT nullable` | High |
| `POST /applications/{id}/documents` → `CoverLetter` | `format` | `cover_letters.format TEXT NOT NULL` | High |
| `POST /applications/{id}/documents` → `CoverLetter` | `language` | `cover_letters.language TEXT NOT NULL — de or en` | High |

---

## Drift checklist

### Check 1 — Endpoint ↔ data model

Each request field and response field has an origin in a `data-model.md` column. See the field-origins table above. All fields are traced. ✓

Internal columns that are not exposed:
- `job_sources.last_processed_hash` — Worker idempotency key; no consumer use case.
- `jobs.normalized_title`, `jobs.normalized_company_name` — Internal fuzzy-match columns; not shown to users.

Verdict: **✓ PASS**

---

### Check 2 — Error code ↔ sequence alt-branches

Each `alt`/`else` branch in `sad.md §6` maps to an error response:

| Flow | Alt branch | Error code | HTTP status | Endpoint |
|---|---|---|---|---|
| Flow 2 | Master CV is missing | `master_cv.missing` | 422 | `POST /applications/{id}/documents` |
| Flow 2 | (Approval) invalid state | `application.invalid_transition` | 422 | `POST /applications/{id}/approve` |
| Flow 3 | Config is invalid (empty URL or unsupported adapter type) | `source.validation_error` | 422 | `POST /sources`, `PUT /sources/{id}` |
| Flow 3 / Flow 5 | Source not found | `resource.not_found` | 404 | `GET /sources/{id}`, `PUT /sources/{id}`, `DELETE /sources/{id}` |
| Flow 6 | Content is empty or file format is unsupported | `master_cv.validation_error` | 422 | `POST /master-cv` |
| Flow 7 | Applied Application already exists for this job | `application.duplicate` | 409 | `POST /applications` |
| Flow 7 | Job not found when creating Application | `job.not_found` | 404 | `POST /applications` |
| Flow 8 | AI Provider unavailable | `scoring_status=unavailable` on jobs + `ai_scoring_unavailable=true` in `GET /jobs` response | 200 (flag in response) | `GET /jobs` |
| Flow 9 | Job not updated for more than 7 days | `job.stale_warning` | 409 | `POST /applications/{id}/documents` |
| Flow 1 / All | No results / resource not found | `resource.not_found` | 404 | All `GET /{id}` endpoints |
| ADR-0008 | Withdraw an Applied Application | `application.invalid_transition` | 422 | `POST /applications/{id}/withdraw` |

Verdict: **✓ PASS**

---

### Check 3 — Validation ↔ constraint in data model

| Validation rule | Constraint source | Endpoint |
|---|---|---|
| URL must not be empty | `job_sources.url TEXT NOT NULL`; AC-04 | `POST /sources`, `PUT /sources/{id}` — `minLength: 1` on `url` |
| Format must be markdown, pdf, or docx | `master_cvs.format TEXT NOT NULL`; `tailored_cvs.format TEXT NOT NULL`; `cover_letters.format TEXT NOT NULL` | `DocumentFormat` enum |
| Application status must be one of the five values | `applications.status TEXT NOT NULL DEFAULT 'draft'`; ADR-0008 | `ApplicationStatus` enum |
| Scoring status must be pending, scored, or unavailable | `jobs.scoring_status TEXT NOT NULL DEFAULT 'pending'`; AC-11 | `ScoringStatus` enum |
| Health status must be working, error, or rate_limited | `job_sources.health_status TEXT nullable`; AC-12 | `HealthStatus` enum |
| Language must be de or en | `jobs.language TEXT nullable`; `tailored_cvs.language TEXT NOT NULL`; `cover_letters.language TEXT NOT NULL`; AC-02 | `DocumentLanguage` enum |
| Search profile name must not be empty | `search_profiles.name TEXT NOT NULL` | `SearchProfileCreate` required `name` |
| Stale threshold: 7 days | AC-10, sad.md Flow 9 | `POST /applications/{id}/documents` → 409 `job.stale_warning` |
| One Applied Application per job | partial UNIQUE index on `applications(job_id) WHERE status = 'applied'`; AC-08 | `POST /applications` → 409 `application.duplicate` |
| One Tailored CV per Application | UNIQUE on `tailored_cvs(application_id)` | Structural — service layer enforces; not a separate API validation |
| One Cover Letter per Application | UNIQUE on `cover_letters(application_id)` | Structural — service layer enforces; not a separate API validation |

Verdict: **✓ PASS**

---

### Check 4 (back-feed) — AC and user-story coverage

Each spec.md §5 AC maps to ≥1 operation or response:

| AC | User story | Covered by |
|---|---|---|
| AC-01 — search returns normalized, sorted jobs | US-02 | `GET /jobs` with filter params + `ai_sort` + `ai_score` in response |
| AC-02 — auto-detect language, bilingual default de | US-04 | `POST /applications/{id}/documents` → `language` param; `TailoredCV.language` and `CoverLetter.language` |
| AC-03 — transition Draft→Documents Ready→Approved; Withdrawn from any except Applied | US-05 | `ApplicationStatus` enum; `POST /applications/{id}/approve`; `POST /applications/{id}/withdraw` + 422 on Applied |
| AC-04 — block save on invalid source config | US-01 | `POST /sources` → 422 `source.validation_error`; `PUT /sources/{id}` → 422 |
| AC-05 — block document generation when no Master CV | US-04 | `POST /applications/{id}/documents` → 422 `master_cv.missing` |
| AC-06 — Master CV read-only for automated processes | US-08 | Structural enforcement in the service layer (ADR-0010). `POST /master-cv` description documents this. No runtime API surface needed. ✓ |
| AC-07 — Browser Autofill blocked unless Approved | US-06 | Not in MVP (spec §3). The `ApplicationStatus` enum and `POST /applications/{id}/approve` enforce the state machine invariant. The Chrome extension is out of scope for this contract. Noted as OQ below. |
| AC-08 — block duplicate application for Applied job | US-07 | `POST /applications` → 409 `application.duplicate` with `existing_application_id` and `submitted_at` |
| AC-09 — two-stage deduplication | US-09 | Internal Worker logic (Content Hash + fuzzy match). No API surface — deduplication happens before jobs reach the API. `content_hash` is exposed in `JobSummary` for transparency. ✓ |
| AC-10 — warn on job older than 7 days | US-04 | `POST /applications/{id}/documents` → 409 `job.stale_warning` with `days_since_update` and `source_url`; `stale_acknowledged` query param to proceed |
| AC-11 — show jobs without AI score when provider unavailable | US-03 | `GET /jobs` → `scoring_status` per job + `ai_scoring_unavailable` flag on `JobPage` |
| AC-12 — show adapter status with last success time and error | US-10 | `GET /sources` → `health_status`, `last_success_at`, `last_error`, `success_rate` on `JobSource` |
| AC-13 — save valid source config and show updated status | US-01 | `POST /sources` → 201; `PUT /sources/{id}` → 200 with updated `JobSource` |
| AC-14 — save new Master CV version and show confirmation | US-08 | `POST /master-cv` → 201 with new `MasterCV` |

Verdict: **✓ PASS**

---

## Open questions (OQ)

### OQ-1 — AC-07 (US-06): Browser Autofill guard

**Stage owner:** `specify` (the guard is an AC of the spec)

The spec marks Browser Autofill (US-06) as not in MVP (spec §3). AC-07 states that the system must block Autofill for non-Approved Applications. The `ApplicationStatus` state machine already enforces this structurally: only an `approved` Application can be submitted. The Chrome extension does not exist in MVP and has no API surface to design.

**Action:** Accept — the state machine invariant in `ApplicationStatus` satisfies AC-07 for MVP. Revisit when the Chrome extension enters scope.
**Due:** before Browser Autofill release.

---

## Lint recommendation

Run `spectral lint docs/features/job-navigator/contracts/openapi.yaml` before implementation starts.

Install: `npm install -g @stoplight/spectral-cli`

If the project does not have a Spectral ruleset, add `.spectral.yaml` at the repo root:

```yaml
extends: ["spectral:oas"]
```
