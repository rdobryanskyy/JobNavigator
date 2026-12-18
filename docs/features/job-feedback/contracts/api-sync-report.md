# API Sync Report — job-feedback

**Generated:** 2026-12-17
**Contract:** `docs/features/job-feedback/contracts/openapi.yaml`
**Sources:** `data-model.md`, `sad.md §6`, `spec.md §4/§5`
**Size:** M (from `.size` file)

---

## Field-Origins Table

| Path | Field | Origin | Confidence |
|---|---|---|---|
| POST /api/jobs/{job_id}/feedback → request | `text` | `job_feedback.text TEXT NOT NULL` (data-model.md) | High |
| POST /api/jobs/{job_id}/feedback → response | `feedback.id` | `job_feedback.id UUID` (data-model.md) | High |
| POST /api/jobs/{job_id}/feedback → response | `feedback.account_id` | `job_feedback.account_id UUID` (data-model.md) | High |
| POST /api/jobs/{job_id}/feedback → response | `feedback.job_id` | `job_feedback.job_id UUID` (data-model.md) | High |
| POST /api/jobs/{job_id}/feedback → response | `feedback.text` | `job_feedback.text TEXT` (data-model.md) | High |
| POST /api/jobs/{job_id}/feedback → response | `feedback.note_only` | `job_feedback.note_only BOOLEAN DEFAULT false` (data-model.md, AC-09, AC-15) | High |
| POST /api/jobs/{job_id}/feedback → response | `feedback.created_at` | `job_feedback.created_at TIMESTAMPTZ` (data-model.md) | High |
| POST /api/jobs/{job_id}/feedback → response | `extracted_signals` | sad.md §6 Flow 1: "API-->>SPA: shows signals for confirmation" (ADR-0005) | High |
| POST /api/jobs/{job_id}/feedback → response 400 | `code: feedback.empty_text` | sad.md §6 Flow 3: `alt text is empty` branch; AC-02 | High |
| POST /api/jobs/{job_id}/feedback → response 429 | `code: feedback.rate_limit_exceeded` | spec §6.1: "rate limit 10 feedback/min per account" | High |
| POST /api/signals → request | `job_id` | `job_feedback.job_id UUID` (data-model.md) — links confirmed signals to job | High |
| POST /api/signals → request | `source_feedback_id` | `signals.source_feedback_id UUID NULL` (data-model.md) | High |
| POST /api/signals → request | `signals[*].category` | `signals.category VARCHAR(32)` enum (data-model.md) | High |
| POST /api/signals → request | `signals[*].normalized_value` | `signals.normalized_value TEXT` (data-model.md) | High |
| POST /api/signals → response | `saved[*]` | `signals` table all columns (data-model.md) | High |
| POST /api/signals → response | `skipped_duplicates` | UNIQUE(account_id, category, normalized_value) on signals (data-model.md, AC-07) | High |
| POST /api/signals → response 422 | `code: signal.limit_exceeded` | spec §6.1: "ліміт 100 активних Signal на акаунт" | High |
| GET /api/signals → response | `items[*]` | `signals` table all columns (data-model.md) | High |
| GET /api/signals → response | cursor pagination | skill template convention (CursorPage wrapper) | High |
| PATCH /api/signals/{id} → request | `category` | `signals.category VARCHAR(32)` (data-model.md, AC-12) | High |
| PATCH /api/signals/{id} → request | `normalized_value` | `signals.normalized_value TEXT` (data-model.md, AC-12) | High |
| PATCH /api/signals/{id} → request | `enabled` | `signals.enabled BOOLEAN` (data-model.md, AC-05) | High |
| PATCH /api/signals/{id} → response 403 | `code: signal.not_owned` | AC-11: "operations filtered by account_id"; sad.md §6 §notes (account scoping via AccountScoped mixin) | Medium — no explicit §6 sequence branch; derives from AC-11 |
| PATCH /api/signals/{id} → response 404 | `code: signal.not_found` | sad.md §6 Flow 5: implied by "delete/toggle/edit" actions on a signal that may not exist | Medium — not an explicit `alt` branch in sequences |
| DELETE /api/signals/{id} → 204 | — | sad.md §6 Flow 5: `alt delete signal` branch; AC-04 | High |
| DELETE /api/signals/{id} → response 403 | `code: signal.not_owned` | AC-11 (same as PATCH) | Medium |
| DELETE /api/signals/{id} → response 404 | `code: signal.not_found` | Implied by delete action (same as PATCH) | Medium |
| POST /api/signals/rescore → response | `status` | AC-08 (complete) + AC-13 (partial) | High |
| POST /api/signals/rescore → response | `processed` | AC-13: "кількість оброблених та необроблених вакансій" | High |
| POST /api/signals/rescore → response | `remaining` | AC-13: "кількість оброблених та необроблених вакансій" | High |
| POST /api/signals/rescore → response 207 | `code` via RescoreResult | sad.md §6 Flow 7: `alt write error or job limit reached` branch | High |
| GET /api/jobs/{job_id}/signals → response | `items[*].signal_id` | `job_signals.signal_id UUID` (data-model.md) | High |
| GET /api/jobs/{job_id}/signals → response | `items[*].category` | `signals.category` via join (data-model.md) | High |
| GET /api/jobs/{job_id}/signals → response | `items[*].normalized_value` | `signals.normalized_value` via join (data-model.md) | High |

---

## Drift Check

### 1. Contract ↔ Data Model (forward — field accuracy)

| Check | Result | Notes |
|---|---|---|
| `SignalCategory` enum matches `signals.category VARCHAR(32)` values in data-model.md | PASS | Six values: language_gap, domain_mismatch, seniority_mismatch, location_mismatch, certification_missing, other. |
| All `JobFeedback` fields match `job_feedback` table columns | PASS | id, account_id, job_id, text, note_only, created_at. No updated_at (spec §8: no editing). |
| All `Signal` fields match `signals` table columns | PASS | id, account_id, category, normalized_value, source_feedback_id, enabled, created_at, updated_at. |
| `TriggeredSignal` derives from `job_signals` join `signals` | PASS | signal_id from job_signals; category and normalized_value from signals. |
| `job_feedback.account_id` nullable (FK → accounts ON DELETE CASCADE) | PASS | Marked nullable in data-model.md; documented in schema description. |
| Dedup constraint `UNIQUE(account_id, category, normalized_value)` reflected in contract | PASS | Reflected as 200 with skipped_duplicates (not an error — AC-07). |
| `job_signals` idempotency via UNIQUE(job_id, signal_id) | PASS | Noted in POST /api/signals/rescore description (ON CONFLICT DO NOTHING). |
| `job.signal_penalty` column not exposed as a new endpoint | PASS | Column is on the existing `jobs` table. See OQ-01 below. |

### 2. Contract ↔ Sequences (forward — flow accuracy)

| §6 Flow | Contract coverage | Result |
|---|---|---|
| Flow 1: "SPA->>API: saves feedback" | POST /api/jobs/{job_id}/feedback | PASS |
| Flow 1: "API-->>SPA: shows signals for confirmation" | extracted_signals in 200 response | PASS |
| Flow 1: "SPA->>API: saves confirmed signals" | POST /api/signals | PASS |
| Flow 2: Batch Re-score trigger | POST /api/signals/rescore | PASS |
| Flow 3: `alt text is empty` | 400 feedback.empty_text | PASS |
| Flow 3: `alt LLM unavailable` | 200 with feedback.note_only = true (AC-15) | PASS |
| Flow 3: `alt LLM returns no signals` | 200 with feedback.note_only = true (AC-09) | PASS |
| Flow 4: `alt user closes modal` | No endpoint needed — signals are in-memory (ADR-0005) | PASS — N/A |
| Flow 4: `alt duplicate signal found` | 200 with skipped_duplicates in POST /api/signals | PASS |
| Flow 5: `alt delete signal` | DELETE /api/signals/{signal_id} → 204 | PASS |
| Flow 5: `alt toggle signal off (or on)` | PATCH /api/signals/{signal_id} enabled | PASS |
| Flow 5: `alt edit signal value or category` | PATCH /api/signals/{signal_id} category/normalized_value | PASS |
| Flow 6: "get triggered signals for job" | GET /api/jobs/{job_id}/signals | PASS |
| Flow 6: "get jobs ordered by best_cv_score - signal_penalty" | OQ-01 — existing endpoint, not in this contract | SEE OQ-01 |
| Flow 7: `alt total penalty exceeds 40` | Penalty cap logic — backend only, no HTTP surface | PASS — N/A |
| Flow 7: `alt write error or job limit reached` | 207 partial in POST /api/signals/rescore | PASS |

### 3. AC Coverage (back-feed — each AC maps to ≥1 operation or response)

| AC | Covers | Contract entry | Result |
|---|---|---|---|
| AC-01 | US-01 happy path | POST /api/jobs/{job_id}/feedback → 200 | PASS |
| AC-02 | US-01 empty text | POST /api/jobs/{job_id}/feedback → 400 feedback.empty_text | PASS |
| AC-03 | US-02 view extracted signals | extracted_signals in POST feedback 200; POST /api/signals | PASS |
| AC-04 | US-03 delete signal | DELETE /api/signals/{signal_id} → 204 | PASS |
| AC-05 | US-03 toggle signal | PATCH /api/signals/{signal_id} enabled | PASS |
| AC-06 | US-04 signal penalty in scoring | Backend scoring logic — no new HTTP endpoint (uses existing job list endpoint, see OQ-01) | SEE OQ-01 |
| AC-07 | US-04 duplicate dedup | POST /api/signals → 200 with skipped_duplicates | PASS |
| AC-08 | US-05 batch re-score | POST /api/signals/rescore → 200 status=complete | PASS |
| AC-09 | US-01 LLM no signals | POST /feedback → 200 note_only=true, extracted_signals=[] | PASS |
| AC-10 | US-06 signal badge | GET /api/jobs/{job_id}/signals → 200 items | PASS |
| AC-11 | All ops account-scoped | AccountScoped ORM mixin (not a runtime flow — sad.md §6 notes). 403 signal.not_owned on PATCH/DELETE | PASS |
| AC-12 | US-03 edit signal | PATCH /api/signals/{signal_id} category/normalized_value | PASS |
| AC-13 | US-05 partial re-score | POST /api/signals/rescore → 207 status=partial with processed/remaining | PASS |
| AC-14 | US-04 penalty cap 40 | Backend arithmetic only — no HTTP surface. Cap applied inside batch_rescore.py | PASS — N/A |
| AC-15 | US-01 LLM unavailable | POST /feedback → 200 note_only=true (same path as AC-09) | PASS |

### 4. Each Operation Maps to a §4 User Story

| operationId | User story | Result |
|---|---|---|
| submitFeedback | US-01 | PASS |
| confirmSignals | US-02, US-03 | PASS |
| listSignals | US-03 | PASS |
| updateSignal | US-03 (AC-05, AC-12) | PASS |
| deleteSignal | US-03 (AC-04) | PASS |
| triggerRescore | US-05 | PASS |
| getJobTriggeredSignals | US-06 | PASS |

---

## Open Questions (OQs)

### OQ-01 — Existing `GET /api/jobs` endpoint modification for US-04

**Type:** Sequence gap — existing endpoint not covered by this contract.

**Description:** US-04 (AC-06, AC-10, Flow 6) requires the job feed to sort jobs by
`best_cv_score - signal_penalty` and to include `signal_penalty` in each job response.
This is a modification of the existing `GET /api/jobs` endpoint, not a new endpoint.
The job-feedback contract intentionally does not redefine existing endpoints.

**Impact:** The implementer must update the existing `GET /api/jobs` route to include
`signal_penalty` in the response schema and to apply the sort expression. Without this
change, US-04 will not work even after all new endpoints are deployed.

**Owner:** implement
**Due:** before sdd:implement starts
**Action:** Save-as-OQ — the upstream stage (implement) is responsible for modifying the
existing jobs route. No change to this contract is required.

---

### OQ-02 — 404 and 403 responses on PATCH/DELETE not in §6 sequences

**Type:** Sequence gap — authorization and not-found branches are missing from §6 flows.

**Description:** sad.md §6 Flow 5 does not show explicit `alt` branches for
`signal.not_found` (404) and `signal.not_owned` (403). These responses derive from
AC-11 and standard REST conventions, not from an explicit sequence branch.

**Impact:** Low. The AccountScoped mixin enforces account scoping uniformly. The 404 and
403 responses are correct and follow the repo error-handling convention
(HTTPException in routes). The contract is accurate.

**Owner:** sequences (optional update — low priority)
**Due:** before sdd:tasks
**Action:** Save-as-OQ. The sequences skill owner may add `alt signal not found` and
`alt signal not owned` branches to Flow 5. The contract is not blocked.

---

## Self-Check

| Check | Result |
|---|---|
| OpenAPI version is 3.1.0 | PASS |
| `BearerAuth` declared globally; no public endpoints | PASS |
| All error responses use `{code, message, details?}` envelope | PASS |
| `nullable: true` not used — `type: [string, 'null']` / `oneOf` used instead | PASS |
| Each operation has a request example, success example, and error example | PASS |
| All shared types use `$ref` | PASS |
| List endpoint uses cursor pagination (`after`, `before`, `limit`, `next_cursor`) | PASS |
| All `code` values follow `module.error_name` convention | PASS |
| No real PII in examples — placeholder UUIDs and example text only | PASS |
| Each field origin is recorded in this report | PASS |
| 4-point drift check complete — 2 OQs, 0 blocking findings | PASS |
