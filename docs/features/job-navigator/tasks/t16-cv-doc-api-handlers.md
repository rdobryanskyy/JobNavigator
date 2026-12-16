# T16 — REST handlers — Master CV upload and document generation

**Layer:** `ports`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T8, T12
**ACs:** [spec.md §5 AC-02](../spec.md), [AC-05](../spec.md), [AC-06](../spec.md), [AC-10](../spec.md), [AC-14](../spec.md)

## Goal

Implement the FastAPI route handlers for Master CV management and document generation as defined in [contracts/openapi.yaml](../contracts/openapi.yaml). These handlers are the entry point for the CV generation workflow. The document generation endpoint calls `DocumentGenerationService` (T12) and surfaces its results to the SPA.

## Implementation notes

Endpoints to implement:

| Method | Path | Purpose | AC |
|---|---|---|---|
| `GET` | `/master-cv` | Get the current Master CV | — |
| `POST` | `/master-cv` | Upload or save a new Master CV version | AC-14 |
| `POST` | `/applications/{id}/generate-documents` | Trigger document generation | AC-02, AC-05, AC-06, AC-10 |
| `GET` | `/applications/{id}/tailored-cv` | Get the Tailored CV for an application | — |
| `GET` | `/applications/{id}/cover-letter` | Get the Cover Letter for an application | — |

**AC-14:** `POST /master-cv` accepts multipart upload (PDF, DOCX) or JSON body (Markdown text). Saves via `MasterCVWriter`. Returns HTTP 201 with the new version and confirmation message.

**AC-05:** `POST /applications/{id}/generate-documents` returns HTTP 422 when no Master CV exists. Response body: `{"error": "master_cv_absent", "message": "Upload a Master CV before generating documents."}`.

**AC-10:** When `DocumentGenerationService` returns `stale_warning`, include it in the response body. The endpoint does NOT block generation — the warning is informational. The SPA shows the warning and lets the user confirm.

**AC-02:** Response body includes `language` (detected or user-selected), `fact_sources`, and `unverified_facts`.

**AC-06:** `generate-documents` only calls `MasterCVReader` through `DocumentGenerationService`. The write endpoint (`POST /master-cv`) uses `MasterCVWriter`. These are separate injection paths — the generation endpoint cannot write to Master CV.

The `language` query parameter on `generate-documents` is optional. If provided, it overrides auto-detection (AC-02).

## DoD

- `POST /master-cv` saves a new version and returns HTTP 201 with confirmation (AC-14).
- `POST /applications/{id}/generate-documents` returns HTTP 422 with `error: master_cv_absent` when no Master CV exists (AC-05).
- `POST /applications/{id}/generate-documents` returns HTTP 200 with `stale_warning` when the job is older than 7 days (AC-10).
- The response body includes `fact_sources` and `unverified_facts` from the generated Tailored CV (AC-02, AC-06).
- All API tests in `backend/documents/tests/test_handlers.py` pass with `pytest -x`.
