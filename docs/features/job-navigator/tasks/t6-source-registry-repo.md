# T6 — Implement Source Registry repository: CRUD and health persistence

**Layer:** `infra`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T2, T4
**ACs:** [spec.md §5 AC-04](../spec.md), [AC-12](../spec.md), [AC-13](../spec.md)

## Goal

Implement the SQLAlchemy model and repository for `job_sources`. The repository provides CRUD operations and the health-recording methods that the scraping worker writes after each adapter run. The Source Registry UI (T20) and adapter health monitoring (AC-12) depend on the data this repository stores.

## Implementation notes

1. Create the SQLAlchemy model `JobSource` mapped to the `job_sources` table from [data-model.md §job_sources](../data-model.md).
2. Create `SourceRegistryRepository` with these methods:
   - `get_all() -> list[JobSource]`
   - `get_by_id(id: int) -> JobSource | None`
   - `create(data: CreateSourceData) -> JobSource`
   - `update(id: int, data: UpdateSourceData) -> JobSource`
   - `set_enabled(id: int, enabled: bool) -> JobSource`
   - `delete(id: int) -> None`
   - `record_health(id: int, status: str, error: str | None, last_run_at: datetime, last_success_at: datetime | None, success_rate: float) -> None`
   - `update_last_processed_hash(id: int, hash: str) -> None`
3. Use SQLAlchemy sessions from the upstream session factory confirmed in T1.
4. Validation of `url` (not empty) and `adapter_type` (supported values) stays in the service/port layer (AC-04), not in the repository.

Write integration tests using a test PostgreSQL database (from Docker Compose) with the `JobSourceFactory` from [data-model.md §Test fixtures](../data-model.md).

## DoD

- `create`, `get_all`, `get_by_id`, `update`, `set_enabled`, and `delete` work correctly in integration tests.
- `record_health` writes `health_status`, `last_run_at`, `last_success_at`, `last_error`, and `success_rate` correctly.
- `update_last_processed_hash` writes `last_processed_hash` correctly.
- All integration tests in `backend/sources/tests/test_repository.py` pass with `pytest -x`.
