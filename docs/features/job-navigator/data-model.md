---
status: Draft
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-16"
feature_size: "XL"
---

# Data model — job-navigator

## Conventions

| Topic | Decision | Source |
|---|---|---|
| PK strategy | `SERIAL` (auto-increment integer) | SAD §8 crosscutting |
| Table naming | Plural `snake_case` | Confirmed — greenfield |
| Audit columns | `created_at` + `updated_at` `TIMESTAMPTZ NOT NULL DEFAULT now()` | Confirmed — greenfield |
| Delete strategy | Hard delete | Confirmed — greenfield |
| String type | `TEXT` for all variable-length strings | Confirmed — greenfield |
| Migration tool | Alembic (timestamp IDs), staged as `.up.sql` / `.down.sql` | Confirmed — greenfield |
| DB | PostgreSQL 16 | SAD §2 |
| ORM | SQLAlchemy | SAD §2 |
| `CHECK` constraints | None — no repo precedent; validation stays in Pydantic | Greenfield default |

---

## ER diagram

```mermaid
erDiagram
    job_sources ||--o{ job_source_jobs : "indexed by"
    jobs ||--o{ job_source_jobs : "comes from"
    jobs ||--o{ applications : "is targeted by"
    jobs ||--o{ tailored_cvs : "is tailored for"
    jobs ||--o{ cover_letters : "has"
    master_cvs ||--o{ tailored_cvs : "is basis for"
    applications ||--o| tailored_cvs : "has"
    applications ||--o| cover_letters : "has"

    job_sources {
        int id PK
        text name
        text adapter_type
        text url
        text schedule
        boolean is_enabled
        text health_status
        timestamptz last_run_at
        timestamptz last_success_at
        text last_error
        text last_processed_hash
        numeric success_rate
        timestamptz created_at
        timestamptz updated_at
    }

    jobs {
        int id PK
        text title
        text normalized_title
        text company_name
        text normalized_company_name
        text location
        text description
        text url
        text language
        numeric salary_min
        numeric salary_max
        text salary_currency
        text experience_level
        text content_hash UK
        numeric ai_score
        text ai_score_explanation
        text scoring_status
        timestamptz last_updated_from_source
        timestamptz posted_at
        timestamptz created_at
        timestamptz updated_at
    }

    job_source_jobs {
        int job_id FK
        int job_source_id FK
        text source_url
        timestamptz scraped_at
    }

    search_profiles {
        int id PK
        text name
        text_array job_titles
        text_array skills
        text_array locations
        numeric salary_min
        numeric salary_max
        text_array languages
        text_array experience_levels
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    master_cvs {
        int id PK
        text content
        text file_path
        text format
        text file_name
        int version
        timestamptz created_at
        timestamptz updated_at
    }

    applications {
        int id PK
        int job_id FK
        text status
        text notes
        boolean stale_job_acknowledged
        timestamptz submitted_at
        timestamptz created_at
        timestamptz updated_at
    }

    tailored_cvs {
        int id PK
        int application_id FK
        int master_cv_id FK
        int job_id FK
        text content
        text file_path
        text format
        text language
        jsonb fact_sources
        jsonb unverified_facts
        timestamptz created_at
        timestamptz updated_at
    }

    cover_letters {
        int id PK
        int application_id FK
        int job_id FK
        text content
        text file_path
        text format
        text language
        timestamptz created_at
        timestamptz updated_at
    }
```

> Note: `search_profiles` has no FK relationships in the data model. The API layer applies its
> filter values at query time against `jobs`.

---

## Entities

### Aggregate: Source Registry

#### `job_sources`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `SERIAL` | PK | |
| `name` | `TEXT` | NOT NULL | Display name for the source |
| `adapter_type` | `TEXT` | NOT NULL | Adapter module key, e.g. `"arbeitsagentur"` |
| `url` | `TEXT` | NOT NULL | Base URL; must not be empty (AC-04) |
| `schedule` | `TEXT` | | Cron expression or interval string |
| `is_enabled` | `BOOLEAN` | NOT NULL DEFAULT `true` | Toggle; disabled sources are not scraped |
| `health_status` | `TEXT` | | Last recorded status: `"working"` / `"error"` / `"rate_limited"` |
| `last_run_at` | `TIMESTAMPTZ` | | Timestamp of the last scrape attempt |
| `last_success_at` | `TIMESTAMPTZ` | | Timestamp of the last successful scrape |
| `last_error` | `TEXT` | | Error message from the last failed run |
| `last_processed_hash` | `TEXT` | | Hash of the last processed batch — idempotency key across scraping runs (SAD §6 Flow 4) |
| `success_rate` | `NUMERIC(5,2)` | | Rolling 7-day success rate in percent |
| `created_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |

**Aggregate root:** root.
**Access patterns:** `GET /sources` with health status → no additional index (table stays small, ≤100 rows).

---

### Aggregate: Job

#### `jobs`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `SERIAL` | PK | |
| `title` | `TEXT` | NOT NULL | Original job title from the source |
| `normalized_title` | `TEXT` | NOT NULL | Lower-cased, punctuation-stripped title for fuzzy match (AC-09) |
| `company_name` | `TEXT` | NOT NULL | Original company name |
| `normalized_company_name` | `TEXT` | NOT NULL | Normalized company name for fuzzy match (AC-09) |
| `location` | `TEXT` | | City or region |
| `description` | `TEXT` | | Full job description text |
| `url` | `TEXT` | | URL from the first source; nullable (sources have different URLs) |
| `language` | `TEXT` | | Detected language: `"de"` or `"en"` (AC-02) |
| `salary_min` | `NUMERIC` | | Lower salary bound |
| `salary_max` | `NUMERIC` | | Upper salary bound |
| `salary_currency` | `TEXT` | | e.g. `"EUR"` |
| `experience_level` | `TEXT` | | e.g. `"senior"`, `"lead"` |
| `content_hash` | `TEXT` | NOT NULL, UNIQUE | SHA of normalized job text — exact deduplication key (AC-09, ADR-0006) |
| `ai_score` | `NUMERIC(5,2)` | | Relevance score from AI Provider (0–100) |
| `ai_score_explanation` | `TEXT` | | Human-readable explanation of the score |
| `scoring_status` | `TEXT` | NOT NULL DEFAULT `'pending'` | `"pending"` / `"scored"` / `"unavailable"` (AC-11, SAD §6 Flow 8) |
| `last_updated_from_source` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | Last time the source refreshed this job — staleness check (AC-10, SAD §6 Flow 9) |
| `posted_at` | `TIMESTAMPTZ` | | Date the job was posted on the board |
| `created_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |

**Aggregate root:** root.
**Access patterns:**
- Exact dedup check by content hash → `UNIQUE` constraint on `content_hash` (implicit index).
- Fuzzy dedup stage 2 — candidates by company + title → `idx_jobs_dedup` on `(normalized_company_name, normalized_title)`.
- Filter unscored jobs / list jobs without AI scores → `idx_jobs_scoring_status` on `(scoring_status)`.
- Staleness check for document generation → `idx_jobs_last_updated` on `(last_updated_from_source)`.
- Sort by AI relevance score → `idx_jobs_ai_score` on `(ai_score DESC NULLS LAST)`.

#### `job_source_jobs`

Many-to-many join: each job can come from multiple sources (deduplication merges them).

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `job_id` | `INTEGER` | NOT NULL, FK → `jobs(id)` | PK component |
| `job_source_id` | `INTEGER` | NOT NULL, FK → `job_sources(id)` | PK component |
| `source_url` | `TEXT` | | URL for this job on this specific source |
| `scraped_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | When this source last provided the job |

**PK:** `(job_id, job_source_id)` — composite; PK index covers `job_id` as leading key.
**Aggregate root:** child of `jobs` and `job_sources`.
**Access patterns:** join from `job_sources` to `jobs` → `idx_job_source_jobs_source` on `(job_source_id)`.

---

### Aggregate: Search Profile

#### `search_profiles`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `SERIAL` | PK | |
| `name` | `TEXT` | NOT NULL | User-given name for the profile |
| `job_titles` | `TEXT[]` | NOT NULL DEFAULT `'{}'` | Desired job titles (US-02) |
| `skills` | `TEXT[]` | NOT NULL DEFAULT `'{}'` | Required or desired skills |
| `locations` | `TEXT[]` | NOT NULL DEFAULT `'{}'` | Target cities or regions |
| `salary_min` | `NUMERIC` | | Minimum acceptable salary |
| `salary_max` | `NUMERIC` | | Maximum salary filter |
| `languages` | `TEXT[]` | NOT NULL DEFAULT `'{}'` | `"de"`, `"en"` |
| `experience_levels` | `TEXT[]` | NOT NULL DEFAULT `'{}'` | e.g. `"senior"`, `"lead"` |
| `is_active` | `BOOLEAN` | NOT NULL DEFAULT `true` | Only active profiles are used in searches |
| `created_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |

**Aggregate root:** root. Standalone — no FK to `jobs`. Filters are applied at query time.
**Access patterns:** single-user tool; the full table fits in one scan. No additional indexes.

---

### Aggregate: Master CV

#### `master_cvs`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `SERIAL` | PK | Also serves as version ordering (monotonically increasing) |
| `content` | `TEXT` | | CV content for text formats (Markdown); nullable when file is uploaded |
| `file_path` | `TEXT` | | Relative path to the stored file for binary formats (PDF, DOCX) |
| `format` | `TEXT` | NOT NULL | `"markdown"`, `"pdf"`, `"docx"` |
| `file_name` | `TEXT` | | Original filename from the upload |
| `version` | `INTEGER` | NOT NULL | Monotonically increasing; set by the service layer on insert |
| `created_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | Each upload inserts a new row |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |

**Aggregate root:** root.
**Access patterns:** get current Master CV → `SELECT ... ORDER BY id DESC LIMIT 1`. PK index covers this.
**AC-06 enforcement:** Master CV is read-only for all automated processes. The service layer gives AI code paths a read-only handle. No DB constraint is added; the constraint is structural in the Python layer (ADR-0010).
**Versioning note:** each save inserts a new row. No in-place update. `content` and `file_path` are mutually exclusive in practice; the application layer validates that at least one is present.

<!-- TBD: add a CHECK constraint on (content IS NOT NULL OR file_path IS NOT NULL) if the repo adopts CHECK constraints after Stage 0 audit. -->

---

### Aggregate: Application

#### `applications`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `SERIAL` | PK | |
| `job_id` | `INTEGER` | NOT NULL, FK → `jobs(id)` | The job this application targets |
| `status` | `TEXT` | NOT NULL DEFAULT `'draft'` | State machine: `"draft"` / `"documents_ready"` / `"approved"` / `"applied"` / `"withdrawn"` (ADR-0008, AC-03) |
| `notes` | `TEXT` | | User notes added during the approval review |
| `stale_job_acknowledged` | `BOOLEAN` | NOT NULL DEFAULT `false` | Set to `true` when the user confirms a stale job warning (AC-10, SAD §6 Flow 9) |
| `submitted_at` | `TIMESTAMPTZ` | | Set by the service layer when status transitions to `"applied"` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |

**Aggregate root:** root.
**Access patterns:**
- Duplicate guard: check for existing Applied application for a job → `idx_applications_job_id` on `(job_id)`.
- Filter by status → `idx_applications_status` on `(status)`.
- Enforce one Applied application per job → `idx_applications_job_applied` partial UNIQUE on `(job_id) WHERE status = 'applied'` (AC-08).

**State machine guard:** the transition from `Withdrawn` to any other status is blocked at the service layer, not in the DB (ADR-0008). The partial UNIQUE index enforces the domain invariant from AC-08 at the DB level.

#### `tailored_cvs`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `SERIAL` | PK | |
| `application_id` | `INTEGER` | NOT NULL UNIQUE, FK → `applications(id)` | One tailored CV per application |
| `master_cv_id` | `INTEGER` | NOT NULL, FK → `master_cvs(id)` | The Master CV version used for generation |
| `job_id` | `INTEGER` | NOT NULL, FK → `jobs(id)` | Denormalized — avoids a join through applications for common queries |
| `content` | `TEXT` | | Generated CV content for text formats |
| `file_path` | `TEXT` | | Path to the rendered file (PDF, DOCX) |
| `format` | `TEXT` | NOT NULL | `"markdown"`, `"pdf"`, `"docx"` |
| `language` | `TEXT` | NOT NULL | `"de"` or `"en"` (AC-02, ADR-0009) |
| `fact_sources` | `JSONB` | | Mapping of CV facts to Master CV sections — fact traceability (ADR-0007) |
| `unverified_facts` | `JSONB` | | Facts flagged as not traceable to Master CV; shown to the user at Approval |
| `created_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |

**Aggregate root:** child of `applications`.
**Access patterns:**
- Get tailored CV for an application → UNIQUE index on `(application_id)`.
- FK index on `master_cv_id` → `idx_tailored_cvs_master_cv`.
- FK index on `job_id` → `idx_tailored_cvs_job`.

#### `cover_letters`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `SERIAL` | PK | |
| `application_id` | `INTEGER` | NOT NULL UNIQUE, FK → `applications(id)` | One cover letter per application |
| `job_id` | `INTEGER` | NOT NULL, FK → `jobs(id)` | Denormalized — avoids a join through applications |
| `content` | `TEXT` | | Generated cover letter content |
| `file_path` | `TEXT` | | Path to the rendered file |
| `format` | `TEXT` | NOT NULL | `"markdown"`, `"pdf"`, `"docx"` |
| `language` | `TEXT` | NOT NULL | `"de"` or `"en"` (ADR-0009) |
| `created_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL DEFAULT `now()` | |

**Aggregate root:** child of `applications`.
**Access patterns:**
- Get cover letter for an application → UNIQUE index on `(application_id)`.
- FK index on `job_id` → `idx_cover_letters_job`.

---

## Indexes

| Index | Table | Columns | Type | Query it serves |
|---|---|---|---|---|
| `uq_jobs_content_hash` | `jobs` | `(content_hash)` | UNIQUE | Flow 4: exact deduplication by content hash (AC-09, ADR-0006) |
| `idx_jobs_dedup` | `jobs` | `(normalized_company_name, normalized_title)` | B-tree | Flow 4 stage 2: fuzzy dedup candidates query |
| `idx_jobs_scoring_status` | `jobs` | `(scoring_status)` | B-tree | Flow 1 & 8: filter unscored jobs; list jobs without AI scores (AC-11) |
| `idx_jobs_last_updated` | `jobs` | `(last_updated_from_source)` | B-tree | Flow 9: staleness check on document generation (AC-10) |
| `idx_jobs_ai_score` | `jobs` | `(ai_score DESC NULLS LAST)` | B-tree | Flow 1: sort job list by AI relevance score (AC-01) |
| `idx_job_source_jobs_source` | `job_source_jobs` | `(job_source_id)` | B-tree | FK index — join from `job_sources` to `jobs` |
| `idx_applications_job_id` | `applications` | `(job_id)` | B-tree | Flow 7: duplicate guard — find existing application for a job (AC-08) |
| `idx_applications_status` | `applications` | `(status)` | B-tree | Flow 7: filter applications by status |
| `idx_applications_job_applied` | `applications` | `(job_id) WHERE status = 'applied'` | PARTIAL UNIQUE | AC-08 invariant — enforce one Applied application per job |
| `uq_tailored_cvs_application` | `tailored_cvs` | `(application_id)` | UNIQUE | One-to-one: get tailored CV for an application (Flow 2) |
| `idx_tailored_cvs_master_cv` | `tailored_cvs` | `(master_cv_id)` | B-tree | FK index — find tailored CVs by Master CV version |
| `idx_tailored_cvs_job` | `tailored_cvs` | `(job_id)` | B-tree | FK index — find tailored CVs for a job |
| `uq_cover_letters_application` | `cover_letters` | `(application_id)` | UNIQUE | One-to-one: get cover letter for an application (Flow 2) |
| `idx_cover_letters_job` | `cover_letters` | `(job_id)` | B-tree | FK index — find cover letters for a job |

> The PK on `job_source_jobs (job_id, job_source_id)` already indexes `job_id` as the leading
> key — no separate index on `job_id` is needed.

---

## Test fixtures

The repo uses Python / pytest. The standard form is `factory_boy` factories plus pytest fixtures.
The upstream Stage 0 audit will confirm the exact fixture form; these factories follow the expected
pattern.

**PII guard:** no real names, emails, or phone numbers. Use `example.test` domains only.

| Factory | What it builds |
|---|---|
| `JobSourceFactory` | A `job_sources` row with `is_enabled=True`, `health_status="working"`, and `adapter_type="test_board"` |
| `JobFactory` | A `jobs` row with a deterministic `content_hash`, `scoring_status="scored"`, and `ai_score=85.0` |
| `SearchProfileFactory` | A `search_profiles` row with `job_titles=["Solution Architect"]` and `languages=["de"]` |
| `MasterCVFactory` | A `master_cvs` row with `format="markdown"`, `version=1`, and `content` set to a short Markdown string |
| `ApplicationFactory` | A `applications` row in `status="draft"` for a `JobFactory` job |
| `TailoredCVFactory` | A `tailored_cvs` row for an `ApplicationFactory` application, with minimal `fact_sources` and empty `unverified_facts` |
| `CoverLetterFactory` | A `cover_letters` row for an `ApplicationFactory` application, with `language="de"` |

Example contact data for fixtures: `Test User`, `test-company@example.test`, `Test GmbH`.
