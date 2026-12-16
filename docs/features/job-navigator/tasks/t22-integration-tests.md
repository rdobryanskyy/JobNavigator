# T22 — Integration test suite: pytest factories, API endpoint tests, and worker pipeline tests

**Layer:** `tests`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** L (up to 1 day — covering all 14 ACs with integration tests is substantial)
**Deps:** T14, T15, T16, T17, T18
**ACs:** AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07, AC-08, AC-09, AC-10, AC-11, AC-12, AC-13, AC-14

## Goal

Write the integration test suite that covers all 14 acceptance criteria with at least one test each. Set up the test infrastructure: factory_boy factories, database fixtures, and the FastAPI test client. This task is the gate that proves the full feature is wired correctly end-to-end.

## Implementation notes

**Test infrastructure** in `backend/tests/conftest.py`:
- `db_session` fixture — creates an isolated test database session; rolls back after each test.
- `api_client` fixture — FastAPI `TestClient` with the app wired with the test session.
- `test_db` fixture — applies all Alembic migrations before the test session; tears down after.

**Factories** in `backend/tests/factories.py` using `factory_boy`:
Implement all seven factories from [data-model.md §Test fixtures](../data-model.md):
- `JobSourceFactory`, `JobFactory`, `SearchProfileFactory`, `MasterCVFactory`, `ApplicationFactory`, `TailoredCVFactory`, `CoverLetterFactory`.
- Use `example.test` domains; no real PII (spec §6.1 security).

**Integration tests** in `backend/tests/integration/` — one file per AC:

| Test file | AC | What it tests |
|---|---|---|
| `test_ac01_job_search.py` | AC-01 | `GET /jobs` with filter parameters returns filtered and sorted jobs |
| `test_ac02_document_generation.py` | AC-02 | Generated Tailored CV has `fact_sources`; language is detected correctly |
| `test_ac03_approval_workflow.py` | AC-03 | Full flow: Draft → Documents Ready → Approved → Applied |
| `test_ac04_source_validation.py` | AC-04 | `POST /sources` with empty URL returns 400 |
| `test_ac05_master_cv_guard.py` | AC-05 | `POST .../generate-documents` returns 422 when no Master CV exists |
| `test_ac06_master_cv_read_only.py` | AC-06 | Master CV row count stays the same after document generation |
| `test_ac07_autofill_guard.py` | AC-07 | `POST .../mark-applied` returns 400 when status is not Approved |
| `test_ac08_duplicate_guard.py` | AC-08 | `POST /applications` returns 409 when Applied application exists |
| `test_ac09_deduplication.py` | AC-09 | Two jobs with the same content hash produce one database row; source count is 2 |
| `test_ac10_stale_warning.py` | AC-10 | `POST .../generate-documents` includes `stale_warning` for a job last updated 8 days ago |
| `test_ac11_scoring_unavailable.py` | AC-11 | `GET /jobs` includes `scoring_unavailable: true` when any job has `scoring_status=unavailable` |
| `test_ac12_adapter_health.py` | AC-12 | `GET /sources` returns `health_status`, `last_success_at`, and `last_error` |
| `test_ac13_source_crud.py` | AC-13 | `PUT /sources/{id}` and `PATCH /sources/{id}/enable` persist changes |
| `test_ac14_master_cv_upload.py` | AC-14 | `POST /master-cv` saves a new version; `GET /master-cv` returns the new version |

**Worker pipeline test** in `backend/tests/integration/test_worker_pipeline.py`:
- Simulate a scraping run with a mocked adapter that returns two identical jobs.
- Assert that the second job is merged (deduplicated) into the first.
- Assert that health data is recorded after the run.

## DoD

- `pytest -x --cov=backend --cov-report=term-missing` passes with ≥ 80% coverage.
- Each of AC-01 through AC-14 has at least one integration test named `test_ac<NN>_*`.
- All seven factory_boy factories exist in `backend/tests/factories.py` and use no real PII.
- The test database setup applies all Alembic migrations before the test session and tears down cleanly.
