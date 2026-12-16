# T17 — REST handlers — Applications and approval workflow

**Layer:** `ports`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T8, T13
**ACs:** [spec.md §5 AC-03](../spec.md), [AC-07](../spec.md), [AC-08](../spec.md)

## Goal

Implement the FastAPI route handlers for the Application resource as defined in [contracts/openapi.yaml](../contracts/openapi.yaml). These handlers expose the five-state machine (T5, T13) to the SPA. The critical behaviors are: HTTP 409 for duplicate Applied applications (AC-08) and HTTP 400 for invalid transitions (AC-03, AC-07).

## Implementation notes

Endpoints to implement:

| Method | Path | Purpose | AC |
|---|---|---|---|
| `GET` | `/applications` | List all applications with status and job info | AC-03 |
| `POST` | `/applications` | Create a new Application for a job | AC-08 |
| `GET` | `/applications/{id}` | Get one application with full status history | — |
| `POST` | `/applications/{id}/approve` | Approve the Application | AC-03 |
| `POST` | `/applications/{id}/mark-applied` | Mark as Applied | AC-07 |
| `POST` | `/applications/{id}/withdraw` | Withdraw the Application | AC-03 |

**AC-08:** `POST /applications` with a `job_id` that already has an Applied Application → HTTP 409 `{"error": "duplicate_application", "existing_application_id": int, "submitted_at": str}`.

**AC-03:** Invalid state transitions (from `ApplicationService`) → HTTP 400 with `{"error": "invalid_transition", "current_status": str, "requested_status": str, "reason": str}`.

**AC-07:** `POST /applications/{id}/mark-applied` when status is not `APPROVED` → HTTP 400 with `{"error": "not_approved", "reason": "Application must be in Approved status before marking as Applied."}`.

`GET /applications` includes job title, company name, status, `created_at`, and `submitted_at` for each application. Sorted by status priority and date.

## DoD

- `POST /applications` returns HTTP 409 with `existing_application_id` and `submitted_at` when a duplicate Applied Application exists for the same job (AC-08).
- `POST /applications/{id}/approve` transitions status to `approved` and returns the updated Application (AC-03).
- `POST /applications/{id}/mark-applied` returns HTTP 400 when status is not `approved` (AC-07).
- `POST /applications/{id}/withdraw` returns HTTP 400 when status is `applied` (AC-03).
- `GET /applications` returns all applications sorted by status and date.
- All API tests in `backend/applications/tests/test_handlers.py` pass with `pytest -x`.
