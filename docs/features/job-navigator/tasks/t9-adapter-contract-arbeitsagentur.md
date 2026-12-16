# T9 — Implement adapter contract and Arbeitsagentur reference adapter with health recording

**Layer:** `app`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** L (up to 1 day — includes real HTTP/API integration and fixture creation)
**Deps:** T6
**ACs:** [spec.md §5 AC-04](../spec.md), [AC-12](../spec.md), [AC-13](../spec.md)

## Goal

Define the uniform adapter contract (ADR-0005) and implement the Arbeitsagentur adapter as the reference implementation. The contract must be generic enough to support all board types: REST API (Arbeitsagentur), JavaScript-rendered pages (Playwright), and static HTML. After each adapter run, health data is written to `job_sources` via the Source Registry repository (T6).

The Arbeitsagentur adapter uses the official BA-Jobsuche REST API (not scraping) — this is the first and simplest adapter.

## Implementation notes

1. Define the abstract base class `JobBoardAdapter` in `backend/sources/adapters/base.py`:
   ```python
   class JobBoardAdapter(ABC):
       @abstractmethod
       def search(self, profile: SearchProfile) -> list[RawJob]: ...
       @abstractmethod
       def fetch_details(self, source_url: str) -> RawJob: ...
       @abstractmethod
       def health_check(self) -> AdapterHealth: ...
       @abstractmethod
       def normalize(self, raw: RawJob) -> NormalizedJob: ...
   ```
   - `RawJob` — a dataclass with raw string fields from the source.
   - `NormalizedJob` — a dataclass matching the `jobs` table columns from [data-model.md](../data-model.md).
   - `AdapterHealth` — a dataclass with `status: str` (`working` / `error` / `rate_limited`) and `error: str | None`.

2. Implement `ArbeitsagenturAdapter(JobBoardAdapter)` in `backend/sources/adapters/arbeitsagentur/`:
   - `search` — calls the BA-Jobsuche REST API with filter parameters from the Search Profile.
   - `fetch_details` — calls the BA-Jobsuche job detail endpoint.
   - `health_check` — calls a lightweight endpoint and checks the HTTP response code.
   - `normalize` — maps BA-Jobsuche JSON fields to `NormalizedJob`; computes `normalized_title` and `normalized_company_name` using domain functions from T4.
   - Per-adapter rate limiting: max 10 requests/second with exponential backoff on 429 responses (spec §6.1).

3. Implement `AdapterHealthRecorder` in `backend/sources/registry/health.py`:
   - Called by the worker (T18) after each adapter run.
   - Writes `health_status`, `last_run_at`, `last_success_at`, `last_error`, and updates `success_rate` (rolling 7-day calculation) via `SourceRegistryRepository.record_health`.

4. Record HTML/JSON API fixtures in `backend/sources/tests/fixtures/arbeitsagentur/` for use in unit tests.

## DoD

- `ArbeitsagenturAdapter.search` returns a non-empty list of `NormalizedJob` items for a known test query (using HTTP fixtures, not live API).
- `ArbeitsagenturAdapter.fetch_details` returns a full `NormalizedJob` for a known source URL (using HTTP fixture).
- `ArbeitsagenturAdapter.health_check` returns `AdapterHealth(status="working")` for a 200 response and `AdapterHealth(status="error", error=...)` for a non-200.
- `AdapterHealthRecorder` writes all health fields to `job_sources` after a simulated run.
- All unit tests in `backend/sources/tests/test_arbeitsagentur.py` pass with `pytest -x` (mocked HTTP, no live calls).
