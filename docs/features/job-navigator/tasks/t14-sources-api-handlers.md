# T14 — REST handlers — Source Registry: CRUD, enable/disable, and health status

**Layer:** `ports`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T6, T9
**ACs:** [spec.md §5 AC-04](../spec.md), [AC-12](../spec.md), [AC-13](../spec.md)

## Goal

Implement the FastAPI route handlers for the Source Registry resource as defined in [contracts/openapi.yaml](../contracts/openapi.yaml). These handlers validate input (AC-04), return adapter health data (AC-12), and persist source changes (AC-13).

## Implementation notes

Endpoints to implement (see [contracts/openapi.yaml §/sources](../contracts/openapi.yaml)):

| Method | Path | Purpose | AC |
|---|---|---|---|
| `GET` | `/sources` | List all sources with health data | AC-12 |
| `POST` | `/sources` | Create a new source | AC-04, AC-13 |
| `GET` | `/sources/{id}` | Get one source | — |
| `PUT` | `/sources/{id}` | Update a source | AC-04, AC-13 |
| `DELETE` | `/sources/{id}` | Delete a source | — |
| `PATCH` | `/sources/{id}/enable` | Enable or disable a source | AC-13 |

**AC-04 validation (block save with reasons):**
- `url` must not be empty → HTTP 400 with field name and reason.
- `adapter_type` must be one of the supported values (registered adapters) → HTTP 400 with field name and supported values list.

**AC-12 response:** `GET /sources` response body must include `health_status`, `last_success_at`, `last_error`, and `success_rate` per source.

Use Pydantic schemas for all request and response bodies. Validation errors from Pydantic return 422; business rule errors return 400 with a JSON body `{"field": str, "reason": str}`.

## DoD

- `POST /sources` with an empty `url` returns HTTP 400 with the field name and reason (AC-04).
- `POST /sources` with an unsupported `adapter_type` returns HTTP 400 with the field name and supported values (AC-04).
- `GET /sources` returns `health_status`, `last_success_at`, `last_error`, and `success_rate` for each source (AC-12).
- `PUT /sources/{id}` and `PATCH /sources/{id}/enable` persist changes and return the updated source (AC-13).
- All API tests in `backend/sources/tests/test_handlers.py` pass with `pytest -x` (service mocked; uses FastAPI test client).
