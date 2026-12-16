---
slug: job-navigator
size: XL
surfaces: [backend-service, web-frontend, worker]
owner: "Rostyslav Dobryanskyy"
updated_at: "2026-12-16"
---

# Epic — job-navigator

> Upstream artifacts:
> [spec.md](../spec.md) · [sad.md](../sad.md) · [data-model.md](../data-model.md) · [contracts/openapi.yaml](../contracts/openapi.yaml)
> ADRs: [0001](../adr/0001-select-three-target-surfaces.md) [0002](../adr/0002-keep-react-spa-for-web-frontend.md) [0003](../adr/0003-fork-and-extend-jobnavigator-v3.md) [0004](../adr/0004-use-hybrid-ai-cloud-scoring-local-generation.md) [0005](../adr/0005-use-per-board-adapters-with-uniform-contract.md) [0006](../adr/0006-use-two-stage-deduplication.md) [0007](../adr/0007-verify-tailored-cv-facts-with-automated-source-tracing.md) [0008](../adr/0008-use-five-state-machine-for-application-lifecycle.md) [0009](../adr/0009-generate-bilingual-documents-with-auto-language-detection.md) [0010](../adr/0010-enforce-master-cv-read-only-for-automated-processes.md)

## Summary

The job-navigator feature aggregates IT jobs from 25+ German job boards, generates tailored CVs and cover letters, and controls the application lifecycle with mandatory human approval.

The feature spans three surfaces (ADR-0001):
- **backend-service** — Python 3.12 / FastAPI REST API
- **worker** — APScheduler background process for scraping and AI scoring
- **web-frontend** — React 18 SPA (Vite)

The database is PostgreSQL 16. The AI stack is hybrid: cloud AI for scoring, local AI for document generation (ADR-0004).

**23 tasks across 9 layers.** Parallel branches exist at every phase. See the DAG below.

## Task list

| ID | Title | Layer | Estimate | Owner |
|---|---|---|---|---|
| [T1](t1-fork-stage0-audit.md) | Fork upstream; run Stage 0 audit; establish Docker Compose skeleton | wiring | L | Rostyslav Dobryanskyy |
| [T2](t2-migrations-01-03.md) | Promote staged migrations 01-03 to Alembic (sources + jobs) | migration | S | Rostyslav Dobryanskyy |
| [T3](t3-migrations-04-08.md) | Promote staged migrations 04-08 to Alembic (profiles + CVs + applications) | migration | S | Rostyslav Dobryanskyy |
| [T4](t4-job-domain.md) | Implement Job domain: normalization, content hash, scoring_status | domain | M | Rostyslav Dobryanskyy |
| [T5](t5-application-state-machine.md) | Implement Application five-state machine with transition guards | domain | M | Rostyslav Dobryanskyy |
| [T6](t6-source-registry-repo.md) | Implement Source Registry repository: CRUD and health persistence | infra | M | Rostyslav Dobryanskyy |
| [T7](t7-job-repo.md) | Implement Job repository: dedup lookups, search filters, score update | infra | M | Rostyslav Dobryanskyy |
| [T8](t8-application-cv-repo.md) | Implement Application, Tailored CV, Cover Letter, and Master CV repositories | infra | M | Rostyslav Dobryanskyy |
| [T9](t9-adapter-contract-arbeitsagentur.md) | Implement adapter contract and Arbeitsagentur reference adapter | app | L | Rostyslav Dobryanskyy |
| [T10](t10-deduplication-service.md) | Implement two-stage deduplication service | app | M | Rostyslav Dobryanskyy |
| [T11](t11-ai-provider-abstraction.md) | Implement AI Provider abstraction with graceful fallback | app | M | Rostyslav Dobryanskyy |
| [T12](t12-document-generation-service.md) | Implement document generation service with fact tracing | app | L | Rostyslav Dobryanskyy |
| [T13](t13-application-workflow-service.md) | Implement application workflow service | app | M | Rostyslav Dobryanskyy |
| [T14](t14-sources-api-handlers.md) | REST handlers — Source Registry | ports | M | Rostyslav Dobryanskyy |
| [T15](t15-jobs-search-api-handlers.md) | REST handlers — jobs search and Search Profile | ports | M | Rostyslav Dobryanskyy |
| [T16](t16-cv-doc-api-handlers.md) | REST handlers — Master CV upload and document generation | ports | M | Rostyslav Dobryanskyy |
| [T17](t17-applications-api-handlers.md) | REST handlers — Applications and approval workflow | ports | M | Rostyslav Dobryanskyy |
| [T18](t18-background-worker.md) | Background worker: APScheduler scraping and AI scoring queue | app | M | Rostyslav Dobryanskyy |
| [T19](t19-dashboard-ui.md) | Web dashboard UI: job list, AI scores, filters, staleness warning | ui | L | Rostyslav Dobryanskyy |
| [T20](t20-source-registry-ui.md) | Source Registry UI: CRUD, enable/disable, health status | ui | M | Rostyslav Dobryanskyy |
| [T21](t21-cv-application-ui.md) | CV and Application UI: upload, generation, approval | ui | L | Rostyslav Dobryanskyy |
| [T22](t22-integration-tests.md) | Integration test suite: factories, API tests, worker pipeline | tests | L | Rostyslav Dobryanskyy |
| [T23](t23-docker-compose-wiring.md) | Docker Compose wiring: all containers, env vars, health checks | wiring | M | Rostyslav Dobryanskyy |

## Dependency DAG

```mermaid
flowchart TD
    T1["T1 Fork & Stage-0 audit\n(wiring)"]
    T2["T2 Migrations 01-03\n(migration)"]
    T3["T3 Migrations 04-08\n(migration)"]
    T4["T4 Job domain\n(domain)"]
    T5["T5 Application state machine\n(domain)"]
    T6["T6 Source Registry repo\n(infra)"]
    T7["T7 Job repo\n(infra)"]
    T8["T8 Application/CV repo\n(infra)"]
    T9["T9 Adapter & Arbeitsagentur\n(app)"]
    T10["T10 Deduplication service\n(app)"]
    T11["T11 AI Provider abstraction\n(app)"]
    T12["T12 Document generation\n(app)"]
    T13["T13 Application workflow\n(app)"]
    T14["T14 Sources API\n(ports)"]
    T15["T15 Jobs & Search API\n(ports)"]
    T16["T16 CV & doc API\n(ports)"]
    T17["T17 Applications API\n(ports)"]
    T18["T18 Background worker\n(app)"]
    T19["T19 Dashboard UI\n(ui)"]
    T20["T20 Source Registry UI\n(ui)"]
    T21["T21 CV & Application UI\n(ui)"]
    T22["T22 Integration tests\n(tests)"]
    T23["T23 Docker Compose wiring\n(wiring)"]

    T1 --> T2
    T2 --> T3
    T1 --> T4
    T1 --> T5
    T2 --> T6
    T2 --> T7
    T3 --> T8
    T4 --> T6
    T4 --> T7
    T5 --> T8
    T5 --> T13
    T6 --> T9
    T6 --> T14
    T7 --> T10
    T7 --> T15
    T8 --> T11
    T8 --> T12
    T8 --> T13
    T8 --> T16
    T8 --> T17
    T9 --> T10
    T9 --> T11
    T9 --> T14
    T9 --> T18
    T10 --> T15
    T10 --> T18
    T11 --> T12
    T11 --> T15
    T11 --> T18
    T12 --> T16
    T13 --> T17
    T14 --> T20
    T14 --> T22
    T15 --> T19
    T15 --> T22
    T16 --> T21
    T16 --> T22
    T17 --> T21
    T17 --> T22
    T18 --> T22
    T22 --> T23
```

## Parallel branches

- **T4 and T5** run in parallel with **T2** (all depend only on T1).
- **T6 and T7** run in parallel after T2 + T4.
- **T8** starts after T3 + T5.
- **T9, T10, T11, T12, T13** each have independent chains; T9 and T11 can start in parallel after their deps.
- **T14, T15, T16, T17** run in parallel after their respective service deps.
- **T19, T20, T21** run in parallel (UI tasks; deps do not overlap).
- **T22** starts after all ports and worker tasks complete.

## AC coverage

| AC | Tasks that satisfy it |
|---|---|
| AC-01 (US-02) | T7, T15, T18, T19 |
| AC-02 (US-04) | T8, T12, T16, T21 |
| AC-03 (US-05) | T5, T13, T17, T21 |
| AC-04 (US-01) | T6, T9, T14, T20 |
| AC-05 (US-04) | T8, T12, T16, T21 |
| AC-06 (US-08) | T8, T12, T16 |
| AC-07 (US-06) | T5, T13, T17 |
| AC-08 (US-07) | T5, T7, T13, T17 |
| AC-09 (US-09) | T4, T7, T10, T18 |
| AC-10 (US-04) | T12, T16, T19 |
| AC-11 (US-03) | T11, T15, T18, T19 |
| AC-12 (US-10) | T6, T9, T14, T18, T20 |
| AC-13 (US-01) | T6, T9, T14, T20 |
| AC-14 (US-08) | T8, T16, T21 |
