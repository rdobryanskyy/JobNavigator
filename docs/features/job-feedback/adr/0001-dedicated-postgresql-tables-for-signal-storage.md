---
status: Accepted
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: []
updated_at: "2026-12-17"
feature_size: "M"
ticket: ""
---

# 0001 — Use dedicated PostgreSQL tables for signal storage

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Tech Lead (Rostyslav Dobryanskyy)

## Context

Feature job-feedback stores structured Signal entities that Job Seeker confirms from LLM extraction. Each Signal has a lifecycle: create, read, update (edit value/category), toggle (enable/disable), and delete. The system must also match Signal against Job for penalty calculation and track which Signal matched which Job.

## Decision drivers

- QG-2: batch re-score throughput ≥ 100 jobs/sec — SQL joins are faster than JSON parsing in a loop.
- AC-07: dedup by exact match on (category, normalized_value) — a UNIQUE constraint enforces this at the DB level.
- AC-03/AC-04/AC-05/AC-12: full CRUD + toggle on individual Signal entities — dedicated rows support this natively.
- AC-10: display matched Signal on job cards — a join table (`job_signals`) makes this a single query.

## Considered options

1. **Dedicated PostgreSQL tables** — `signals`, `job_feedback`, `job_signals` with proper FK, indexes and UNIQUE constraints.
2. **JSON column on Job** — store matched signals as a JSON array on each Job row.
3. **Settings store** — store signals as a JSON blob in the existing Settings table.

## Decision outcome

**Chosen:** Option 1 — dedicated PostgreSQL tables. SQL indexes, UNIQUE constraints, and JOIN queries give the performance and correctness that the spec requires. The existing AccountScoped mixin applies to new tables without extra work.

## Consequences

**Positive**
- UNIQUE constraint enforces dedup at the DB level (AC-07).
- JOIN queries for feed display are fast (AC-10, QG-2).
- Each Signal has a stable UUID for CRUD operations (AC-03/04/05/12).

**Negative**
- Three new tables add DDL to `create_tables()`.
- More complex schema than a JSON blob.

**Neutral**
- If the team moves to Alembic later, these tables get migrations like all other tables.

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
