---
status: Accepted
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: []
updated_at: "2026-12-17"
feature_size: "M"
ticket: ""
---

# 0005 — Persist extracted signals only after user confirmation

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Tech Lead (Rostyslav Dobryanskyy)

## Context

LLM extraction returns candidate Signal from the feedback text. The spec requires Job Seeker to confirm each Signal before the system uses it (AC-03). The design must decide when to persist the extracted Signal in the database: immediately (with a "pending" status) or only after confirmation.

## Decision drivers

- AC-03: "Job Seeker може підтвердити або відхилити кожен. Якщо Job Seeker закриває модальне вікно без підтвердження або відхилення, система видаляє непідтверджені Signal" — unconfirmed signals must not persist.
- Simplicity: a "pending" state adds a column, a cleanup job, and edge cases (what if the user never comes back?).
- AC-07: dedup by (category, normalized_value) — if pending signals exist in DB, the dedup check must exclude them, or they may block a future confirmed signal with the same value.

## Considered options

1. **Persist only after confirmation** — API returns extracted signals in the response body (in-memory). Frontend shows them. Job Seeker confirms. Frontend sends confirmed signals in a second request. Only confirmed signals get a row in the `signals` table.
2. **Persist immediately as "pending"** — write all extracted signals with `status = pending`. A second request changes status to `active`. A cleanup job deletes stale pending signals.
3. **Persist and auto-activate** — write all extracted signals as active immediately. Job Seeker can deactivate later on "My Signals".

## Decision outcome

**Chosen:** Option 1 — persist only after confirmation. This is the simplest approach. No cleanup job, no pending state, no dedup complications. The two-request flow (extract -> confirm) maps directly to the spec AC-03.

## Consequences

**Positive**
- No pending state in the data model.
- No cleanup job for abandoned extractions.
- Dedup check in the `signals` table always sees only confirmed, real signals.

**Negative**
- If the user closes the browser between extraction and confirmation, the extracted signals are lost. The user must submit feedback again. The feedback text itself is already saved.

**Neutral**
- The extraction result can be cached in localStorage if the team wants to survive browser refreshes in a future version.

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
- Related ADR: [[0001-dedicated-postgresql-tables-for-signal-storage.md]]
