---
feature: translator
artifact: openapi.yaml
generated_at: "2026-12-21"
size: S
data_model_source: "docs/features/translator/data-model.md (present; schema_change: false)"
---

# API Sync Report — translator

## 1. Field-origins table

Each row maps one operation field to its origin in the upstream artifacts.

| Operation | Field | Origin | Confidence |
|---|---|---|---|
| `translateJobDescription` → path | `job_id` | `jobs.id UUID PK` — data-model.md §2, Job entity | High |
| `translateJobDescription` → request | `target_lang` | Application-level validation — spec §6 NFR (input size limit), AC-07 (language list). No DB column — stateless call | High |
| `translateJobDescription` → 200 | `translated_text` | Derived from `jobs.description Text` via deep-translator + nh3.clean(). ADR-0002. | High |
| `translateJobDescription` → 200 | `target_lang` | Echoed from request input. sad.md §4 ("Frontend shows language label after translation"). | High |
| `Error.code` | `translator.job_not_found` | Standard pattern — job PK lookup in route. AC-04 implies auth check; 404 is the downstream result when the row is absent. | Medium — no explicit §6 alt branch (see OQ-01) |
| `Error.code` | `translator.description_empty` | AC-05 (description absent or empty → disable button / inform user). Data-model.md §2: `description Text NULL`. | High |
| `Error.code` | `translator.description_too_long` | spec §6 NFR "≤ 5000 characters per request". sad.md §6 Flow 1 "Перевіряє довжину (≤ 5000 символів)". QG-4. | High |
| `Error.code` | `translator.service_unavailable` | AC-03 "service throttled or unavailable → show error message". sad.md §8 "HTTPException(503, detail=…)". | High |
| `Error.code` | `auth.unauthorized` | AC-04 "unauthenticated request → rejected". sad.md §8 "Existing token-based middleware". | High |

---

## 2. Drift checklist (two directions)

### 2.1 Forward direction (contract → sources)

| Check | Result | Notes |
|---|---|---|
| Each endpoint maps to a §4 user story | ✓ | `POST /api/jobs/{job_id}/translate` covers US-01, US-02, US-05. US-03 (Show original) is frontend-only — no endpoint needed (sad.md §4 confirms this). US-04 is the error case of US-01. |
| Each request/response field comes from data-model.md or the existing schema | ✓ | `job_id` ← `jobs.id`. `target_lang` is application-level, no DB column. `translated_text` derived from `jobs.description`. All origins named in §1. |
| Constraints copied correctly | ✓ | `len(description) ≤ 5000` → 422 `translator.description_too_long`. `target_lang` minLength: 2, maxLength: 10 (BCP 47 codes). `description TEXT NULL` → 422 `translator.description_empty` when null or empty. |
| Each error code exists in the error conventions of the repo | ✓ | Pattern `module.error_name` follows the job-feedback contracts convention. 503 HTTPException matches sad.md §8. 401 is raised by existing middleware. |

### 2.2 Back-feed direction (sources → contract)

| AC or §6 element | Covered by contract | Notes |
|---|---|---|
| AC-01 (US-01) happy path — loading indicator, language label | ✓ | 200 response `{translated_text, target_lang}`. Loading behavior is frontend-only. |
| AC-02 (US-03) Show original | ✓ | Intentionally no endpoint. sad.md §4 and §6 Flow 2 confirm frontend-only state toggle. |
| AC-03 (US-04) service unavailable | ✓ | 503 `translator.service_unavailable` |
| AC-04 (US-01) unauthenticated rejected | ✓ | 401 `auth.unauthorized` (global BearerAuth middleware) |
| AC-05 (US-01) empty description → disable button | ✓ | 422 `translator.description_empty`. The disable-button behavior is frontend-only; the backend returns 422 if the caller bypasses the UI check. |
| AC-06 (US-01) description still loading | ✓ | 422 `translator.description_empty` (backend perspective — description is null). The frontend distinguishes AC-05 vs AC-06 by checking job status field, not via a separate error code. |
| AC-07 (US-02) language dropdown ≥ 10 languages | ✓ | `target_lang` description lists all 10 required codes. Enum not used — deep-translator accepts 100+ codes and restricting the contract to 10 would break valid use. |
| AC-08 (US-05) re-translate from original, not from current translation | ✓ | Contract note in operation description. No backend change needed — API is stateless and always uses `jobs.description`. |
| spec §6 NFR latency p95 ≤ 3000 ms | ✗ | Not expressible in OpenAPI. Covered by QG-1 in sad.md §10. No drift. |
| spec §6 NFR input size ≤ 5000 chars | ✓ | 422 `translator.description_too_long`. sad.md §6 Flow 1 step confirms the check. |
| spec §6 NFR XSS = 0 | ✓ | `translated_text` description states nh3.clean() applied (ADR-0002). Not representable as a schema constraint; covered by unit tests (QG-3). |

---

## 3. Open questions (Save-as-OQ)

| ID | Finding | Owner stage | Due | Action |
|---|---|---|---|---|
| OQ-01 | §6 Flow 1 has no `alt`/`else` branches. The error responses (404, 422, 503, 401) are derived from spec §5 ACs and sad.md §8 conventions, not from sequence error branches. This is a gap in the sequences artifact, not in the contract. The contract is correct. | `sequences` | Before tasks start | Add alt branches to §6 Flow 1 for the four error outcomes (job not found, description invalid, description too long, service unavailable). |

---

## 4. Summary

| Item | Result |
|---|---|
| Endpoints | 1 (matches user stories — US-03 and US-04 are frontend-only or error cases) |
| Schemas | 3 (`TranslateRequest`, `TranslateResponse`, `Error`) |
| Fields with high-confidence origin | 7 / 8 (88%) |
| Fields with medium-confidence origin | 1 / 8 — `translator.job_not_found` (no §6 alt branch; derived from standard pattern) |
| Drift findings — core | 4/4 ✓ |
| Async events | None — feature is stateless |
| Open questions | 1 (OQ-01 — sequence gap, non-blocking) |
| Next step | `/sdd:tasks translator` |
