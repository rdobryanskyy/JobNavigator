---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0001 — Select backend-service, web-frontend and worker as target surfaces

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

The system must serve a web dashboard, a REST API, and run background tasks (scraping 25+ job boards, AI scoring). The upstream JobNavigator v3.1 runs the scheduler in-process (APScheduler inside the FastAPI process). We must decide how many C4 containers (surfaces) to build and whether the background work runs in-process or as a separate worker.

## Decision drivers

- Adapter reliability ≥ 95% per week (spec §6 NFR) — a crashing scraper must not take down the dashboard
- Search latency p95 ≤ 5000 ms from cache (spec §6 NFR) — API must stay responsive while scraping runs
- 25+ adapters run on schedule with rate limits and backoff (spec §6.1)

## Considered options

1. **Backend-service + web-frontend + worker** — three surfaces with a separate worker process for scraping and scoring.
2. **Backend-service + web-frontend** — two surfaces with APScheduler running in-process (upstream design).
3. **Backend-service only** — no separate frontend container, API serves HTML.

## Decision outcome

**Chosen:** Option 1. Three surfaces. The worker is a separate process. The API stays responsive while the worker scrapes and scores. If the worker crashes, the dashboard still works. This supports the adapter reliability and search latency quality goals.

## Consequences

**Positive**
- A crashing scraper or a slow AI scoring task does not affect the dashboard.
- The worker and the API can have different resource limits in Docker Compose.
- The worker can restart independently.

**Negative**
- Three containers in Docker Compose add operational complexity.
- The worker and the API must share the database as the communication channel (no direct IPC).
- Three separate test suites.

**Neutral**
- If the worker proves unnecessary later, it can be merged back into the API process (reversible with 1-2 days of work).

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
