---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0008 — Use a five-state machine for Application lifecycle

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

An Application is a document package (Tailored CV + Cover Letter) prepared for one job. The spec (AC-03) defines specific states and transitions. We must decide the state machine that governs the Application lifecycle and when transitions are allowed.

## Decision drivers

- AC-03: Application states are Draft → Documents Ready → Approved → Applied
- AC-03: Job Seeker can withdraw from any state except Applied
- AC-07: Browser Autofill is blocked unless Application is Approved
- AC-08: duplicate Applications for the same job are blocked

## Considered options

1. **Five-state machine: Draft → Documents Ready → Approved → Applied + Withdrawn** — explicit states with guarded transitions.
2. **Three-state machine: Pending → Approved → Applied** — simpler, fewer states.
3. **Free-form status field** — a text field with no enforced transitions.

## Decision outcome

**Chosen:** Option 1. Five states. This directly implements spec AC-03. Each transition has a guard: Documents Ready requires generated documents, Approved requires human review, Applied requires Approved status, Withdrawn is allowed from any state except Applied. The state machine is enforced in the domain layer.

## Consequences

**Positive**
- Clear lifecycle with explicit guards.
- Directly implements spec AC-03 and AC-07.
- Each state has a clear definition of what is allowed.

**Negative**
- More states = more transition logic to implement and test.
- The Withdrawn state from multiple origins adds transition complexity.

**Neutral**
- If a new state is needed later (for example, "Interview Scheduled"), it can be added with a migration.

## Links

- Spec: [[../spec.md]] AC-03, AC-07, AC-08
- SAD: [[../sad.md]] §11
