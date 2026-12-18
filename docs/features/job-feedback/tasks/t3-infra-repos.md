---
id: T3
layer: infra
deps: [T2]
owner: Tech Lead
size: M
status: todo
---

# T3 — FeedbackRepo + SignalRepo

**Feature:** [job-feedback](../spec.md) | **Layer:** infra
**Spec:** [spec.md §5 AC-01, AC-03, AC-04, AC-05, AC-07, AC-08, AC-12](../spec.md#5-acceptance-criteria)
**Data model:** [data-model.md §Entities and §Indexes](../data-model.md#entities)
**ADR:** [0001](../adr/0001-dedicated-postgresql-tables-for-signal-storage.md),
[0005](../adr/0005-persist-signals-only-after-user-confirmation.md)

## What to do

Add two repository modules. Each has one responsibility: account-scoped persistence.
No business rules live here — call `signal_domain.py` from the service layer, not the repo.

### `backend/analyzer/feedback_repo.py` (new)

```
create_feedback(db, account_id, job_id, text) -> JobFeedback
set_note_only(db, feedback_id, value: bool) -> JobFeedback
get_feedback_for_job(db, account_id, job_id) -> list[JobFeedback]
delete_feedback(db, feedback_id, account_id) -> None
```

### `backend/analyzer/signal_repo.py` (new)

```
create_signal(db, account_id, category, normalized_value, source_feedback_id) -> Signal
get_signals(db, account_id, enabled_only=False) -> list[Signal]
get_signal(db, signal_id, account_id) -> Signal | None
update_signal(db, signal_id, account_id, **fields) -> Signal
delete_signal(db, signal_id, account_id) -> None   # cascades job_signals
count_active_signals(db, account_id) -> int
find_duplicate(db, account_id, category, normalized_value) -> Signal | None
upsert_job_signal(db, job_id, signal_id) -> None   # ON CONFLICT DO NOTHING
delete_job_signals_for_job(db, job_id, account_id) -> None
get_job_signals(db, job_id, account_id) -> list[Signal]
```

All queries must filter by `account_id`. Use the existing AccountScoped mixin where possible.

## Acceptance criteria

Satisfies: [spec.md §5 AC-01, AC-03, AC-04, AC-05, AC-07, AC-08, AC-12](../spec.md#5-acceptance-criteria).

## Definition of done

- Both repo modules exist and implement all listed methods.
- Integration tests in `backend/tests/test_feedback_repo.py` and
  `backend/tests/test_signal_repo.py` run against SQLite `:memory:`.
- Tests cover: create, read, update, delete, dedup-find, count-active, upsert-job-signal
  (idempotent), and account-isolation (a query with a different account_id returns nothing).
- All tests pass.

## Files touched

- `backend/analyzer/feedback_repo.py` (new)
- `backend/analyzer/signal_repo.py` (new)
- `backend/tests/test_feedback_repo.py` (new)
- `backend/tests/test_signal_repo.py` (new)
