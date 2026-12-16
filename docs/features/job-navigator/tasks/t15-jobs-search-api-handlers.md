# T15 — REST handlers — jobs search and Search Profile management

**Layer:** `ports`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T7, T10, T11
**ACs:** [spec.md §5 AC-01](../spec.md), [AC-11](../spec.md)

## Goal

Implement the FastAPI route handlers for jobs and search profiles as defined in [contracts/openapi.yaml](../contracts/openapi.yaml). The jobs list endpoint returns scored jobs sorted by AI score (AC-01) and includes a flag when scoring is unavailable (AC-11).

## Implementation notes

Endpoints to implement:

| Method | Path | Purpose | AC |
|---|---|---|---|
| `GET` | `/jobs` | Search jobs with Search Profile filters, sorted by ai_score | AC-01, AC-11 |
| `GET` | `/jobs/{id}` | Get one job with scoring data | — |
| `GET` | `/search-profiles` | List all search profiles | — |
| `POST` | `/search-profiles` | Create a search profile | — |
| `PUT` | `/search-profiles/{id}` | Update a search profile | — |
| `DELETE` | `/search-profiles/{id}` | Delete a search profile | — |
| `PATCH` | `/search-profiles/{id}/activate` | Activate or deactivate a profile | — |

**AC-01:** `GET /jobs` accepts query parameters matching the `search_profiles` filter columns: `job_titles[]`, `skills[]`, `locations[]`, `salary_min`, `salary_max`, `languages[]`, `experience_levels[]`. Supports `sort=ai_score` (default) and `sort=date`. Supports `limit` and `offset` for pagination.

**AC-11:** When any job in the result has `scoring_status=unavailable`, include `"scoring_unavailable": true` at the top level of the response body, with the message `"AI scoring is temporarily unavailable"`. Jobs with `scoring_status=unavailable` appear in the list without an `ai_score` value (null).

Response includes pagination metadata: `total`, `page`, `limit` (API patterns from common/patterns.md).

## DoD

- `GET /jobs` with filter parameters returns only jobs that match all active filters, sorted by `ai_score DESC` by default (AC-01).
- `GET /jobs` response includes `"scoring_unavailable": true` when any job has `scoring_status=unavailable` (AC-11).
- `GET /jobs` response for jobs with `scoring_status=unavailable` has `ai_score: null` and `ai_score_explanation: null`.
- `POST /search-profiles` creates and returns the Search Profile with all filter fields.
- Pagination metadata (`total`, `limit`, `offset`) is included in all list responses.
- All API tests in `backend/jobs/tests/test_handlers.py` pass with `pytest -x`.
