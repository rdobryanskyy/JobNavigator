---
feature: job-feedback
size: M
route: standard
updated_at: "2026-12-17"
---

# Epic — job-feedback

**Spec:** [spec.md](../spec.md) | **SAD:** [sad.md](../sad.md) | **Data model:** [data-model.md](../data-model.md) | **API contract:** [contracts/openapi.yaml](../contracts/openapi.yaml)

**ADRs (all Accepted):**
- [0001 Dedicated PostgreSQL tables for signal storage](../adr/0001-dedicated-postgresql-tables-for-signal-storage.md)
- [0002 Extract signals via separate LLM call](../adr/0002-extract-signals-via-separate-llm-call.md)
- [0003 Match signals to jobs via text search](../adr/0003-match-signals-to-jobs-via-text-search.md)
- [0004 Store signal penalty as separate column](../adr/0004-store-signal-penalty-as-separate-column.md)
- [0005 Persist signals only after user confirmation](../adr/0005-persist-signals-only-after-user-confirmation.md)

## Summary

The Job Seeker writes free-text feedback on a job. The system uses an LLM to extract structured
Signals. The Job Seeker confirms each Signal before it is stored. The Batch Re-scorer does an
arithmetic re-score (no LLM) of all new/saved jobs by matching active Signal values against job
descriptions. Each matched Signal adds a 20-point penalty (cap 40). The My Signals screen gives
the Job Seeker full control over the Signal Store.

**Surfaces:** `backend-service` + `web-frontend`

**Task count:** 11 tasks, 4 parallel branches.

## DAG

```mermaid
flowchart TD
    T1["T1 migration<br/>ORM models + seed migration"] --> T2
    T2["T2 domain<br/>Signal invariants"] --> T3
    T3["T3 infra<br/>FeedbackRepo + SignalRepo"] --> T4
    T3 --> T5
    T4["T4 app<br/>signal_extractor.py"] --> T6
    T5["T5 app<br/>batch_rescore.py"] --> T6
    T6["T6 ports<br/>routes_feedback.py"] --> T7
    T6 --> T8
    T6 --> T9
    T6 --> T10
    T6 --> T11
    T7["T7 wiring<br/>router + APScheduler job"]
    T8["T8 ui<br/>FeedbackModal"]
    T9["T9 ui<br/>Signals screen"]
    T10["T10 ui<br/>JobFeed signal badge"]
    T11["T11 tests<br/>backend integration"]
```

**Parallel branches:**
- T4 (extractor) and T5 (rescore) start at the same time after T3.
- T7, T8, T9, T10, T11 start at the same time after T6.
