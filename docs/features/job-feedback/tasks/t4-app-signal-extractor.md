---
id: T4
layer: app
deps: [T3]
owner: Tech Lead
size: M
status: todo
---

# T4 — signal_extractor.py

**Feature:** [job-feedback](../spec.md) | **Layer:** app
**Spec:** [spec.md §5 AC-01, AC-03, AC-07, AC-09, AC-15](../spec.md#5-acceptance-criteria)
**SAD:** [sad.md §4 strategic choice 2](../sad.md#4-solution-strategy),
[sad.md §6 Flow 1, Flow 3, Flow 4](../sad.md#6-runtime-view)
**ADR:** [0002](../adr/0002-extract-signals-via-separate-llm-call.md),
[0005](../adr/0005-persist-signals-only-after-user-confirmation.md)

## What to do

Create `backend/analyzer/signal_extractor.py`. This module does the LLM call and handles
all error branches. It does NOT persist signals — signals are returned in-memory and the route
layer persists them after user confirmation (ADR-0005).

### `extract_signals(text: str, llm_client, logger) -> list[dict]`

1. Build a prompt with a prompt fence around `text` (use the pattern from `cv_scorer.py`).
   Pass `text` as a user message, not as part of the system prompt.
2. Call `llm_client` with `purpose = "signal_extraction"` so `llm_logger.py` logs the call.
3. Parse the LLM response as JSON. Expect a list of objects with `category` and `normalized_value`.
4. Validate each object: `category` must be one of the six enum values in
   [openapi.yaml §SignalCategory](../contracts/openapi.yaml).
5. Return the validated list (may be empty).

**Error branches:**
- LLM timeout or connection error → log the error, return `[]` with a `fallback="note"` marker.
- LLM returns an empty list or unparseable JSON → log a warning, return `[]` with `fallback="note"`.
- The route layer checks the `fallback` field and calls `feedback_repo.set_note_only()` when present.

### Integration point

The route handler calls `extract_signals()` after `feedback_repo.create_feedback()`. It then
returns the extracted list to the SPA for confirmation. No signal rows are written at this point.

## Acceptance criteria

Satisfies: [spec.md §5 AC-01, AC-03, AC-09, AC-15](../spec.md#5-acceptance-criteria).

## Definition of done

- `backend/analyzer/signal_extractor.py` exists with `extract_signals()`.
- Unit tests in `backend/tests/test_signal_extractor.py` use `monkeypatch` to mock `llm_client`:
  - Happy path: LLM returns valid JSON → list of dicts with correct fields.
  - LLM timeout → empty list + `fallback="note"`.
  - LLM returns empty list → empty list + `fallback="note"`.
  - Invalid category in response → that object is filtered out; valid objects remain.
- All tests pass.

## Files touched

- `backend/analyzer/signal_extractor.py` (new)
- `backend/tests/test_signal_extractor.py` (new)
