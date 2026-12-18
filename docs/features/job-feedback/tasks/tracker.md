---
feature: job-feedback
updated_at: "2026-12-18"
---

# Tracker — job-feedback

| ID | Title | Layer | Owner | Size | Status | Blocks |
|---|---|---|---|---|---|---|
| T1 | Add ORM models and seed migration | migration | Tech Lead | S | done | T2 |
| T2 | Signal entity invariants | domain | Tech Lead | S | done | T3 |
| T3 | FeedbackRepo + SignalRepo | infra | Tech Lead | M | done | T4, T5 |
| T4 | signal_extractor.py | app | Tech Lead | M | done | T6 |
| T5 | batch_rescore.py | app | Tech Lead | M | done | T6 |
| T6 | routes_feedback.py | ports | Tech Lead | M | done | T7, T8, T9, T10, T11 |
| T7 | Register router + APScheduler job | wiring | Tech Lead | S | done | — |
| T8 | FeedbackModal UI | ui | Tech Lead | M | done | — |
| T9 | Signals screen UI | ui | Tech Lead | M | done | — |
| T10 | JobFeed signal badge + feed ordering | ui | Tech Lead | S | done | — |
| T11 | Backend integration tests | tests | Tech Lead | M | done | — |
