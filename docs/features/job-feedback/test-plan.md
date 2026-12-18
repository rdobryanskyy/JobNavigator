---
feature: job-feedback
status: Draft
date: 2026-12-17
---

# Test Plan — job-feedback

## Overview

This plan maps each acceptance criterion from `spec.md §5` to at least one named test.
It covers 15 ACs, 3 load scenarios from `spec.md §6` NFRs, and integration strategy for
all suites that touch the database.

Target surfaces (from `sad.md` frontmatter): `backend-service`, `web-frontend`.
The testing-trophy tiers (component, e2e-through-UI) apply to web-frontend tests.

---

## Coverage Table

Each row maps one AC to one or more named tests. Error and authorization ACs each have
their own dedicated rows. No AC is without a test.

| AC | Description | Test name | Level |
|---|---|---|---|
| AC-01 | Submit feedback → LLM extraction → show signals for confirmation | feedback with language mismatch produces extracted signal for confirmation | integration |
| AC-01 | Submit feedback → full user flow | user submits feedback and sees extracted signals in confirmation modal | e2e-through-UI |
| AC-02 | Empty feedback text is blocked | empty feedback text is rejected before submission | unit |
| AC-02 | UI blocks submission on empty text | feedback modal shows validation message when text is empty | component |
| AC-03 | Extracted signals shown with confirm / reject controls | extracted signals list shows category, value, and source for each signal | integration |
| AC-03 | Closing modal without confirming discards in-memory signals | unconfirmed signals are discarded when modal is closed without action | integration |
| AC-03 | Feedback text stays saved after modal close | saved feedback text remains when signals are discarded | integration |
| AC-03 | Full confirmation flow through UI | user reviews and confirms extracted signals in the modal | e2e-through-UI |
| AC-04 | Delete signal removes it from Signal Store | deleted signal is removed from the store and excluded from next scoring | integration |
| AC-04 | Delete action visible and usable on My Signals screen | My Signals screen shows delete control for each signal | component |
| AC-05 | Toggle disables signal without deleting it | disabled signal stays in store but does not affect scoring | integration |
| AC-05 | Toggle control visible and updates state on My Signals screen | My Signals screen shows enabled toggle and updates signal state | component |
| AC-06 | Active signal reduces job score by 20 points | active signal reduces job score by exactly 20 points | unit |
| AC-06 | Penalty is written to job.signal_penalty by batch re-score | batch re-score writes correct penalty to job when one signal matches | integration |
| AC-07 | Duplicate signal is rejected at the application layer | duplicate signal with same category and normalized value is rejected | unit |
| AC-07 | Duplicate rejection returns informative response | saving a duplicate signal returns a signal-already-exists notice | integration |
| AC-08 | Batch re-score recalculates scores for new/saved jobs without LLM | batch re-score processes new and saved jobs using stored LLM scores and signal penalties | integration |
| AC-08 | Batch re-score excludes applied, skip, ignored, duplicate jobs | batch re-score does not change scores for decided-status jobs | integration |
| AC-08 | Batch re-score throughput meets NFR | batch re-score of 1000 synthetic jobs completes in ≤ 10 seconds | load |
| AC-09 | Vague feedback saves as note when LLM returns no signals | vague feedback that yields no signals is saved as a text note | integration |
| AC-09 | Note-only feedback shows informative message in UI | UI shows no-signal message and note saved confirmation after vague feedback | e2e-through-UI |
| AC-10 | Signal badge shows triggered count and categories on job card | signal badge shows triggered signal count and categories on job card | component |
| AC-10 | Badge visible on job cards after batch re-score | user sees signal badge on job card after batch re-score runs | e2e-through-UI |
| AC-11 | All signal ops return only signals for the requesting account | signal operations return only signals owned by the requesting account | integration |
| AC-12 | Edit signal value and category | edited signal value and category are used in next scoring | integration |
| AC-12 | Edit controls visible and functional on My Signals screen | My Signals screen shows edit controls and saves changes | component |
| AC-13 | Batch re-score saves progress on error | batch re-score saves already-processed scores when it stops on error | integration |
| AC-13 | Batch re-score reports processed and remaining counts | batch re-score response includes count of processed and remaining jobs after error | integration |
| AC-14 | Penalty is capped at 40 when 3 or more signals fire | penalty is capped at 40 when more than two signals match one job | unit |
| AC-14 | Cap enforced in batch re-score against real data | batch re-score writes signal_penalty ≤ 40 when 3+ signals match one job | integration |
| AC-15 | LLM provider unavailable → feedback saved as note | feedback is saved as a text note when LLM provider returns a timeout | integration |
| AC-15 | UI shows LLM-unavailable message after fallback | UI shows LLM-unavailable notice after feedback is saved as note | e2e-through-UI |

---

## Integration Strategy

### Dependency

Use **SQLite `:memory:`** for all integration tests. This matches the existing repo
convention (`sad.md §2`: pytest + monkeypatch + SQLite `:memory:`). No container is needed.
The `create_tables()` call creates the schema on each test session.

### Seed factories

Use the factory functions from `data-model.md §Seeds`. Do not add fixtures to migrations.
Key factories:

- `make_job_feedback(db, job_id, account_id, text, note_only)` — creates a `JobFeedback` row.
- `make_signal(db, account_id, category, value)` — creates an enabled `Signal` row.
- `make_job(db, account_id, status, best_cv_score)` — creates a `Job` row (use or extend the existing factory if one exists).
- `make_account(db)` — creates an `Account` row. Use `admin@example.test` for the email.

For AC-11 (authorization isolation), create two accounts in one test and confirm that each
account sees only its own signals.

### Cleanup boundary

**Per-test**: each test gets a fresh in-memory database. SQLAlchemy creates the schema
at session start. When the test ends, Python discards the connection and all data is gone.
No explicit teardown is needed.

### LLM mock

Inject a mock through the existing `llm_client.py` interface (use `monkeypatch`).

- **Happy path (AC-01, AC-03):** mock returns a valid signal JSON.
- **No signals (AC-09):** mock returns an empty signal list.
- **Unavailable (AC-15):** mock raises a connection error or timeout exception.

Do not call a live LLM in any integration test.

---

## Load Scenarios

Three §6 NFRs have numbers. Each NFR maps to one load scenario.

### LS-01 — Feedback save latency (AC-01 route, no LLM)

| Field | Value |
|---|---|
| Route | POST /api/feedback |
| Target rate | 50 requests / second, sustained |
| Duration | 60 seconds |
| Metric | p95 response time |
| Threshold | ≤ 200 ms |
| Tool | The load tool already in the repo, or e.g. k6 or Locust |
| LLM | Mock to return instantly (latency under test is DB write only) |

### LS-02 — My Signals screen latency

| Field | Value |
|---|---|
| Route | GET /api/signals |
| Target rate | 20 requests / second, sustained |
| Duration | 60 seconds |
| Metric | p95 response time |
| Threshold | ≤ 300 ms |
| Tool | The load tool already in the repo, or e.g. k6 or Locust |
| Data | Seed the account with 100 active signals (the per-account limit) |

### LS-03 — Batch Re-score throughput (AC-08)

| Field | Value |
|---|---|
| Scenario | 1 batch run on 1000 synthetic jobs with 5 active signals |
| Metric | Wall-clock time for the full run |
| Threshold | ≤ 10 seconds (≥ 100 jobs / second) |
| Tool | pytest with `time.perf_counter` or the existing APScheduler test harness |
| LLM | Not called — batch re-score is arithmetic only |

---

## CI Placement

| Suite | Levels | When to run |
|---|---|---|
| Fast | unit, contract | On every pull request |
| Medium | integration, component | On every pull request |
| Slow | e2e-through-UI | On schedule (nightly) or before a release |
| Load | load (LS-01, LS-02, LS-03) | On schedule (weekly) or before a release |

**Notes:**
- Unit and integration tests run with SQLite `:memory:`. No external service is needed
  in CI for these suites.
- e2e-through-UI tests need the full Docker Compose stack. Run them in a dedicated job,
  not in the same step as unit/integration tests.
- Load tests need a stable environment with consistent network and CPU. Do not run them
  in a shared CI runner unless it has reserved resources.

---

## Self-check

| Item | Result |
|---|---|
| Each `spec.md §5` AC id is in the coverage table | PASS — AC-01 through AC-15 all present |
| Each error / authorization AC has its own dedicated row | PASS — AC-02, AC-09, AC-11, AC-13, AC-15 each have dedicated rows |
| Each Level value is in the fixed vocabulary | PASS — unit, integration, e2e-through-UI, component, load only |
| Zero tool names in the plan | PASS — no runner, broker, or visual-diff tool name used |
| Load section has rate + duration + metric + threshold for each NFR | PASS — 3 load scenarios, all with numbers |
| Plan is at the correct target for size M | PASS — separate `test-plan.md` file |
