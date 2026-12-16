# T5 — Implement Application five-state machine with transition guards

**Layer:** `domain`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T1
**ACs:** [spec.md §5 AC-03](../spec.md), [AC-07](../spec.md), [AC-08](../spec.md)

## Goal

Implement the five-state Application lifecycle as a domain object (ADR-0008). The states are `Draft`, `Documents Ready`, `Approved`, `Applied`, and `Withdrawn`. Each transition has a guard. Invalid transitions raise a domain exception with a reason.

This module has no database dependency. It is pure domain logic.

## Implementation notes

The state machine rules (from [spec.md §5 AC-03](../spec.md)):

| From | To | Guard | Spec |
|---|---|---|---|
| Draft | Documents Ready | Tailored CV and Cover Letter must be attached | AC-03 |
| Documents Ready | Approved | Human review action — no automatic guard | AC-03 |
| Approved | Applied | No additional guard | AC-03 |
| Any (except Applied) | Withdrawn | Applied status blocks withdrawal | AC-03 |
| Applied | Withdrawn | **Blocked** | AC-03 |
| Withdrawn | Any | **Blocked** — Withdrawn is a terminal state except at the domain level | ADR-0008 |

Additional invariant (AC-08): only one `Applied` Application may exist per job. This invariant is checked at the repository level (partial UNIQUE index) and at the service level (T13). The domain object does not check this — it only validates the transition itself.

AC-07: Autofill is blocked unless status is `Approved`. The domain enforces this by making `Approved` the only state from which the Autofill action is allowed. No MVP runtime flow is needed (spec §3).

1. Create `ApplicationStatus` enum: `DRAFT`, `DOCUMENTS_READY`, `APPROVED`, `APPLIED`, `WITHDRAWN`.
2. Create `ApplicationStateMachine` with method `transition(current: ApplicationStatus, to: ApplicationStatus, **context) -> ApplicationStatus`.
3. Raise `InvalidTransitionError(current, to, reason)` for blocked transitions.
4. The `context` kwarg for `DRAFT → DOCUMENTS_READY` must include `has_documents: bool`.

Write unit tests for every allowed transition and every blocked transition.

## DoD

- All allowed transitions return the new status without raising.
- All blocked transitions raise `InvalidTransitionError` with a non-empty reason string.
- Withdrawal from `Applied` raises `InvalidTransitionError`.
- Transition from `Withdrawn` to any state raises `InvalidTransitionError`.
- `Draft → Documents Ready` raises `InvalidTransitionError` when `has_documents=False`.
- All unit tests in `backend/applications/tests/test_domain.py` pass with `pytest -x`.
