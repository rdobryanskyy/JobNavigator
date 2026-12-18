---
id: T11
layer: tests
deps: [T6]
owner: Tech Lead
size: M
status: todo
---

# T11 — Backend integration tests

**Feature:** [job-feedback](../spec.md) | **Layer:** tests
**Spec:** [spec.md §5 AC-13, AC-14](../spec.md#5-acceptance-criteria),
[spec.md §6 NFR (QG-1, QG-2, QG-3)](../spec.md#6-non-functional-requirements)

## What to do

Add integration tests in `backend/tests/test_feedback_integration.py`. These tests use
`TestClient` with a real SQLite `:memory:` database (not mocked repos). They cover the
quality goals and the error/edge-case ACs that unit tests in earlier tasks do not reach
end-to-end.

### Tests to write

**QG-1 — feedback save latency ≤ 200 ms (p95):**
Mock `extract_signals()` to return immediately. POST feedback 20 times. Assert that
all responses arrive in ≤ 200 ms.

**QG-2 — batch re-score throughput ≥ 100 jobs/sec:**
Insert 1000 synthetic jobs with `status='new'` and 5 active signals. Call
`run_batch_rescore()` directly. Assert completion in ≤ 10 seconds.

**QG-3 — LLM graceful degradation:**
Mock `extract_signals()` to raise `TimeoutError`. POST feedback. Assert:
- Response is 200 (not 500).
- `JobFeedback.note_only` is `True` in the database.
- No `Signal` rows exist.

**AC-13 — partial save on batch error:**
Insert 10 jobs. Mock the DB write to fail on job 5. Call `run_batch_rescore()`. Assert:
- Jobs 1–4 have `signal_penalty` set.
- Result dict shows `failed >= 1` and `processed >= 4`.

**AC-14 — penalty cap at 40:**
Insert 1 job. Create 5 active signals that all match the job description. Call
`run_batch_rescore()`. Assert `job.signal_penalty == 40`.

**Rate limit — 429 on 11th feedback:**
POST feedback 11 times in a simulated minute. Assert the 11th returns 429.

## Acceptance criteria

Satisfies: [spec.md §5 AC-13, AC-14](../spec.md#5-acceptance-criteria) and
[spec.md §6 QG-1, QG-2, QG-3](../spec.md#6-non-functional-requirements).

## Definition of done

- `backend/tests/test_feedback_integration.py` exists with all six tests.
- All tests pass in CI (SQLite `:memory:`).
- QG-2 throughput test passes on the development machine.

## Files touched

- `backend/tests/test_feedback_integration.py` (new)
