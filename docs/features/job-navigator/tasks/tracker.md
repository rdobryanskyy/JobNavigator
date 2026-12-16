---
slug: job-navigator
updated_at: "2026-12-16"
---

# Tracker — job-navigator

| ID | Title | Layer | Status | Owner |
|---|---|---|---|---|
| T1 | Fork upstream; run Stage 0 audit; establish Docker Compose skeleton | wiring | done | Rostyslav Dobryanskyy |
| T2 | Promote staged migrations 01-03 to Alembic (sources + jobs) | migration | done | Rostyslav Dobryanskyy |
| T3 | Promote staged migrations 04-08 to Alembic (profiles + CVs + applications) | migration | done | Rostyslav Dobryanskyy |
| T4 | Implement Job domain: normalization, content hash, scoring_status | domain | done | Rostyslav Dobryanskyy |
| T5 | Implement Application five-state machine with transition guards | domain | done | Rostyslav Dobryanskyy |
| T6 | Implement Source Registry repository: CRUD and health persistence | infra | done | Rostyslav Dobryanskyy |
| T7 | Implement Job repository: dedup lookups, search filters, score update | infra | done | Rostyslav Dobryanskyy |
| T8 | Implement Application, Tailored CV, Cover Letter, and Master CV repositories | infra | done | Rostyslav Dobryanskyy |
| T9 | Implement adapter contract and Arbeitsagentur reference adapter | app | done | Rostyslav Dobryanskyy |
| T10 | Implement two-stage deduplication service | app | done | Rostyslav Dobryanskyy |
| T11 | Implement AI Provider abstraction with graceful fallback | app | done | Rostyslav Dobryanskyy |
| T12 | Implement document generation service with fact tracing | app | done | Rostyslav Dobryanskyy |
| T13 | Implement application workflow service | app | done | Rostyslav Dobryanskyy |
| T14 | REST handlers — Source Registry | ports | done | Rostyslav Dobryanskyy |
| T15 | REST handlers — jobs search and Search Profile | ports | done | Rostyslav Dobryanskyy |
| T16 | REST handlers — Master CV upload and document generation | ports | done | Rostyslav Dobryanskyy |
| T17 | REST handlers — Applications and approval workflow | ports | done | Rostyslav Dobryanskyy |
| T18 | Background worker: APScheduler scraping and AI scoring queue | app | done | Rostyslav Dobryanskyy |
| T19 | Web dashboard UI: job list, AI scores, filters, staleness warning | ui | done | Rostyslav Dobryanskyy |
| T20 | Source Registry UI: CRUD, enable/disable, health status | ui | done | Rostyslav Dobryanskyy |
| T21 | CV and Application UI: upload, generation, approval | ui | done | Rostyslav Dobryanskyy |
| T22 | Integration test suite: factories, API tests, worker pipeline | tests | done | Rostyslav Dobryanskyy |
| T23 | Docker Compose wiring: all containers, env vars, health checks | wiring | done | Rostyslav Dobryanskyy |

**Status values:** `todo` · `in_progress` · `done` · `blocked`
