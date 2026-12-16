# T21 — CV and Application UI: Master CV upload, document generation, and approval workflow

**Layer:** `ui`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** L (up to 1 day — includes Master CV section, generation form, and approval review)
**Deps:** T16, T17
**ACs:** [spec.md §5 AC-02](../spec.md), [AC-03](../spec.md), [AC-05](../spec.md), [AC-14](../spec.md)

## Goal

Implement the CV management section and the application approval workflow (US-04, US-05, US-07, US-08). Three sub-pages: Master CV management, document generation and review, and application tracker.

## Implementation notes

**Sub-page 1: Master CV section**
- `MasterCVPage` — shows the current Master CV (content or file name, version, `created_at`). Two actions: "Upload file" (PDF/DOCX) and "Edit as Markdown".
- `MasterCVUploadForm` — file input or Markdown textarea. On submit: calls `POST /master-cv`. Shows a confirmation message with the new version number on success (AC-14).
- `MasterCVAbsentBanner` — a persistent banner on the job list and job detail pages when no Master CV exists. Text: "Upload a Master CV to generate application documents." (supports AC-05).

**Sub-page 2: Document generation and review**
- `GenerateDocumentsForm` — triggered from a job detail view. Shows:
  - Language selector (German / English / Auto-detect). Default auto-detect; for bilingual jobs, default is German (AC-02).
  - "Generate" button. Calls `POST /applications/{id}/generate-documents?language=<lang>`.
  - If response has `error: master_cv_absent` → shows the `MasterCVAbsentBanner` inline and blocks generation (AC-05).
- `DocumentReviewPanel` — shows the generated Tailored CV and Cover Letter. For the Tailored CV: each fact is annotated with its source section from `fact_sources`. Facts in `unverified_facts` are highlighted in yellow with the label "Not found in Master CV — please review" (AC-02, supports AC-06 human review).
- "Approve" button in `DocumentReviewPanel` — calls `POST /applications/{id}/approve` and transitions the Application status to Approved (AC-03). The button is disabled after approval.

**Sub-page 3: Application tracker**
- `ApplicationTrackerPage` — lists all applications with job title, company, status badge, `created_at`, and `submitted_at`. Sorted by status priority (In Progress first) then date.
- `ApplicationStatusBadge` — color-coded badge for each of the five statuses.
- `WithdrawButton` — calls `POST /applications/{id}/withdraw`. Disabled when status is `applied` (AC-03).

## DoD

- `MasterCVUploadForm` shows a confirmation message with the new version number after a successful upload (AC-14).
- `GenerateDocumentsForm` shows the `MasterCVAbsentBanner` and blocks the Generate button when no Master CV exists (AC-05).
- Language selector appears before generation; German is the default for bilingual jobs (AC-02).
- `DocumentReviewPanel` highlights `unverified_facts` in yellow with "Not found in Master CV — please review".
- "Approve" button calls `POST /applications/{id}/approve` and updates the Application status to Approved in the UI (AC-03).
- Application tracker lists all applications with correct status badges.
