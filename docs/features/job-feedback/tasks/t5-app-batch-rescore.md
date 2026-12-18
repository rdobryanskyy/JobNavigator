---
id: T5
layer: app
deps: [T3]
owner: Tech Lead
size: M
status: todo
---

# T5 — batch_rescore.py

**Feature:** [job-feedback](../spec.md) | **Layer:** app
**Spec:** [spec.md §5 AC-06, AC-08, AC-13, AC-14](../spec.md#5-acceptance-criteria),
[spec.md §6 NFR (throughput ≥ 100 jobs/sec)](../spec.md#6-non-functional-requirements)
**SAD:** [sad.md §4 strategic choice 3–4](../sad.md#4-solution-strategy),
[sad.md §6 Flow 2, Flow 7](../sad.md#6-runtime-view)
**ADR:** [0003](../adr/0003-match-signals-to-jobs-via-text-search.md),
[0004](../adr/0004-store-signal-penalty-as-separate-column.md)

## What to do

Create `backend/analyzer/batch_rescore.py`. This module contains one public function.
No LLM calls happen here.

### `run_batch_rescore(db, account_id, job_limit: int = 1000) -> dict`

**Algorithm:**

1. Load all active signals for the account via `signal_repo.get_signals(db, account_id, enabled_only=True)`.
2. If there are no active signals, set `signal_penalty = 0` for all new/saved jobs and return early.
3. Load up to `job_limit` jobs with `status IN ('new', 'saved')` for the account.
4. For each job:
   a. Clear existing `job_signals` rows for this job and account.
   b. For each active signal, check whether `signal.normalized_value.lower()` appears in
      `job.description.lower()` (text search per ADR-0003).
   c. Collect matched signal IDs.
   d. Compute `penalty = compute_penalty(len(matched_ids))` using `signal_domain.compute_penalty()`.
   e. Write `job.signal_penalty = penalty`.
   f. Write one `job_signals` row per matched signal via `signal_repo.upsert_job_signal()`.
5. Commit after each job. Catch exceptions per job: on error, log and continue. Count failures.
6. Return `{"processed": N, "failed": F, "total": T}`.

**Partial-save guarantee (AC-13):** Already-processed jobs keep their new penalty even when
the batch stops due to an error.

## Acceptance criteria

Satisfies: [spec.md §5 AC-06, AC-08, AC-13, AC-14](../spec.md#5-acceptance-criteria).

## Definition of done

- `backend/analyzer/batch_rescore.py` exists with `run_batch_rescore()`.
- Unit tests in `backend/tests/test_batch_rescore.py` cover:
  - Happy path: 3 signals, 2 jobs matching 1 signal each → penalty = 20 for each.
  - Penalty cap: 1 job matches 3 signals → penalty = 40.
  - No active signals → all job penalties set to 0.
  - Per-job error (mock a DB write failure on one job): other jobs still processed; result shows failed=1.
  - `job_limit` respected: only N jobs loaded.
- Integration test in `backend/tests/test_batch_rescore_integration.py` runs against SQLite
  `:memory:` with 1000 synthetic jobs and asserts completion in ≤ 10 seconds.
- All tests pass.

## Files touched

- `backend/analyzer/batch_rescore.py` (new)
- `backend/tests/test_batch_rescore.py` (new)
- `backend/tests/test_batch_rescore_integration.py` (new)
