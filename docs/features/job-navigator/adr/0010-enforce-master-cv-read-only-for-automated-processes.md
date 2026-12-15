---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0010 — Enforce Master CV read-only for automated processes

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

The Master CV is the single source of truth for the Job Seeker's experience, skills, and education. AI generates Tailored CVs from the Master CV + a job description. The spec (AC-06) requires that no automated process can modify the Master CV. Only the Job Seeker can edit it.

## Decision drivers

- AC-06: Master CV is read-only for all automated processes
- Factual accuracy 100% (spec §6 NFR) — if AI could edit Master CV, it could corrupt the source of truth
- §6.1 abuse case: AI hallucination must not persist in the canonical document

## Considered options

1. **Enforce read-only at the domain layer** — the Master CV service exposes only read methods to the AI/document modules. Write methods are available only through the Job Seeker's direct API (upload/edit endpoints with no AI caller).
2. **Enforce read-only at the database layer** — a database role or view with read-only access for the AI process.
3. **No enforcement** — trust the code not to write to Master CV from AI paths.

## Decision outcome

**Chosen:** Option 1. Domain-layer enforcement. The Master CV service has two interfaces: a read interface (used by the AI/document modules) and a write interface (used by the Job Seeker's direct API endpoints). The separation is in the service layer, not in the database. This is simpler than database-level roles and more reliable than trust.

## Consequences

**Positive**
- Clear separation of read and write interfaces.
- AI modules cannot accidentally write to Master CV.
- The domain layer documents the invariant.

**Negative**
- Requires discipline: new code must use the correct interface.
- Code review must enforce the boundary.

**Neutral**
- Database-level enforcement can be added later as a second layer if needed.

## Links

- Spec: [[../spec.md]] AC-06
- SAD: [[../sad.md]] §11
- Related ADR: [[0007-verify-tailored-cv-facts-with-automated-source-tracing]]
