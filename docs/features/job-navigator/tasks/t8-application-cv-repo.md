# T8 — Implement Application, Tailored CV, Cover Letter, and Master CV repositories

**Layer:** `infra`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T3, T5
**ACs:** [spec.md §5 AC-02](../spec.md), [AC-03](../spec.md), [AC-05](../spec.md), [AC-06](../spec.md), [AC-14](../spec.md)

## Goal

Implement SQLAlchemy models and repositories for `applications`, `tailored_cvs`, `cover_letters`, and `master_cvs`. The Master CV repository has two interfaces: a **read interface** (used by the AI and document modules) and a **write interface** (used only by the Job Seeker's direct API endpoint). This enforces AC-06 and ADR-0010.

## Implementation notes

1. Create models `Application`, `TailoredCV`, `CoverLetter`, `MasterCV` from [data-model.md](../data-model.md).

2. `MasterCVRepository` — two separate classes (ADR-0010):
   - `MasterCVReader` (read-only handle): `get_current() -> MasterCV | None`, `get_by_id(id: int) -> MasterCV | None`.
   - `MasterCVWriter` (write handle): `save(data: SaveMasterCVData) -> MasterCV` — always inserts a new row (append-only versioning); never updates existing rows.
   - AI and document service classes receive only `MasterCVReader`. The write endpoint (T16) uses `MasterCVWriter`.

3. `ApplicationRepository`:
   - `create(job_id: int) -> Application` — status = `draft`.
   - `get_by_id(id: int) -> Application | None`
   - `get_all(filters: ApplicationFilters) -> list[Application]`
   - `update_status(id: int, status: ApplicationStatus, submitted_at: datetime | None) -> Application`
   - `get_applied_for_job(job_id: int) -> Application | None` — queries the partial UNIQUE index; returns the Applied application or None.
   - `set_stale_acknowledged(id: int) -> None`

4. `TailoredCVRepository`:
   - `create(data: CreateTailoredCVData) -> TailoredCV` — data includes `fact_sources` and `unverified_facts` JSONB.
   - `get_by_application(application_id: int) -> TailoredCV | None`

5. `CoverLetterRepository`:
   - `create(data: CreateCoverLetterData) -> CoverLetter`
   - `get_by_application(application_id: int) -> CoverLetter | None`

Write integration tests using all seven factories from [data-model.md §Test fixtures](../data-model.md).

## DoD

- `MasterCVWriter.save` inserts a new row each time; `MasterCVReader.get_current` returns the row with the highest id.
- `ApplicationRepository.get_applied_for_job` returns the Applied application and None when none exists.
- `TailoredCVRepository.create` persists `fact_sources` and `unverified_facts` as JSONB and they can be read back as Python dicts.
- `ApplicationRepository.update_status` updates only the `status` and optionally `submitted_at`; it does not touch other columns.
- All integration tests in `backend/applications/tests/test_repository.py` and `backend/documents/tests/test_repository.py` pass with `pytest -x`.
