---
id: T7
layer: wiring
deps: [T6]
owner: Tech Lead
size: S
status: todo
---

# T7 — Register router + APScheduler daily re-score job

**Feature:** [job-feedback](../spec.md) | **Layer:** wiring
**SAD:** [sad.md §7 Deployment view](../sad.md#7-deployment-view)

## What to do

### 1. Register the feedback router

In the FastAPI app entry point (find the file that calls `app.include_router()` for existing
routes), add:

```python
from backend.api.routes_feedback import router as feedback_router
app.include_router(feedback_router)
```

### 2. Add the daily APScheduler job

In `backend/scheduler.py`, add a cron trigger that runs `run_batch_rescore()` every day at
02:00 UTC for each active account. Follow the existing scrape-scheduler pattern.

```python
scheduler.add_job(
    run_daily_rescore,
    CronTrigger(hour=2, minute=0, timezone="UTC"),
    id="daily_rescore",
    replace_existing=True,
)
```

`run_daily_rescore()` loads all accounts from the database and calls
`run_batch_rescore(db, account_id)` for each. Log the result via `activity.py`.

## Acceptance criteria

Satisfies: [spec.md §5 AC-08](../spec.md#5-acceptance-criteria) (auto-trigger part).

## Definition of done

- The feedback router is registered. All routes in `routes_feedback.py` are reachable
  at `http://localhost:8000`.
- The APScheduler job fires at 02:00 UTC (verify with a scheduler integration test that
  calls the job function directly and checks the result dict).
- Existing scheduler jobs are not affected.
- `pytest` passes.

## Files touched

- `backend/main.py` (or the file that registers routers — read it first)
- `backend/scheduler.py`
