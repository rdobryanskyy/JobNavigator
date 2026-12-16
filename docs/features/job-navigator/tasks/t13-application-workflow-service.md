# T13 — Implement application workflow service: creation, approval, and duplicate Applied guard

**Layer:** `app`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T5, T8
**ACs:** [spec.md §5 AC-03](../spec.md), [AC-07](../spec.md), [AC-08](../spec.md)

## Goal

Implement the application workflow service that orchestrates the five-state machine (T5) with the application repository (T8). The service enforces AC-08 (no duplicate Applied applications for the same job) and delegates transition validation to the domain object (T5).

## Implementation notes

1. `ApplicationService.create(job_id: int) -> Application`:
   - Check `ApplicationRepository.get_applied_for_job(job_id)`. If found → raise `DuplicateApplicationError(existing_id, submitted_at)` (AC-08).
   - Call `ApplicationRepository.create(job_id)` → returns Draft application.

2. `ApplicationService.attach_documents(application_id: int) -> Application`:
   - Called after document generation (T12) completes.
   - Verify that both `TailoredCVRepository.get_by_application` and `CoverLetterRepository.get_by_application` return a record.
   - Call `ApplicationStateMachine.transition(DRAFT, DOCUMENTS_READY, has_documents=True)`.
   - Call `ApplicationRepository.update_status(id, DOCUMENTS_READY)`.

3. `ApplicationService.approve(application_id: int) -> Application`:
   - Verify status is `DOCUMENTS_READY`. Call `ApplicationStateMachine.transition(DOCUMENTS_READY, APPROVED)`.
   - Call `ApplicationRepository.update_status(id, APPROVED)`.

4. `ApplicationService.mark_applied(application_id: int) -> Application`:
   - Verify status is `APPROVED` (AC-07 — Autofill is blocked unless Approved).
   - Call `ApplicationStateMachine.transition(APPROVED, APPLIED)`.
   - Call `ApplicationRepository.update_status(id, APPLIED, submitted_at=datetime.utcnow())`.

5. `ApplicationService.withdraw(application_id: int) -> Application`:
   - Call `ApplicationStateMachine.transition(current_status, WITHDRAWN)` — this raises `InvalidTransitionError` if status is `APPLIED`.
   - Call `ApplicationRepository.update_status(id, WITHDRAWN)`.

6. `ApplicationService.get_all(filters) -> list[Application]`: delegates to repository.

## DoD

- `create` raises `DuplicateApplicationError` with the existing Application ID and `submitted_at` when an Applied Application exists for the same job (AC-08).
- `attach_documents` raises `InvalidTransitionError` when documents are not yet attached.
- `approve` transitions status to `APPROVED` and returns the updated Application.
- `mark_applied` raises `InvalidTransitionError` when status is not `APPROVED` (AC-07 enforcement).
- `withdraw` raises `InvalidTransitionError` when status is `APPLIED` (AC-03).
- All unit tests in `backend/applications/tests/test_service.py` pass with `pytest -x` (repositories mocked).
