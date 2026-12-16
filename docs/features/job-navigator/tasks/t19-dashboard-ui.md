# T19 — Web dashboard UI: job list with AI scores, filters, and staleness warning

**Layer:** `ui`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** L (up to 1 day — includes filter form, job cards, score display, and two notification states)
**Deps:** T15
**ACs:** [spec.md §5 AC-01](../spec.md), [AC-10](../spec.md), [AC-11](../spec.md)

## Goal

Implement the main job list page (US-02, US-03). The user sees all jobs from enabled sources, filtered by Search Profile values and sorted by AI score. Two notification states must be handled: AI scoring unavailable (AC-11) and stale job warning before document generation (AC-10).

This is an SPA page (React 18, Vite). The existing upstream dashboard components and tokens are the starting point (ADR-0002, ADR-0003).

## Implementation notes

Reuse the following from the upstream codebase (confirmed in T1 Stage 0 audit):
- Existing `JobCard` component (or equivalent) — extend to show `ai_score`, `ai_score_explanation`, and `scoring_status`.
- Existing filter sidebar — extend to support `job_titles[]`, `skills[]`, `locations[]`, `salary_min`, `salary_max`, `languages[]`, `experience_levels[]`.
- Existing pagination component.

New components to add:
1. `ScoringUnavailableBanner` — a dismissible top banner. Renders when `scoring_unavailable: true` in the `GET /jobs` response (AC-11). Text: "AI scoring is temporarily unavailable. Jobs are shown without scores."
2. `StaleJobWarningModal` — a confirmation modal. Triggers before the user can request document generation on a job where `stale_warning` is returned by `POST /applications/{id}/generate-documents` (AC-10). Shows days since last update and the source URL. Two buttons: "Check source" (opens source URL) and "Proceed anyway".
3. `AIScoreDisplay` — inline component in `JobCard`. Shows the numeric score and a one-line explanation. Shows a placeholder text when `ai_score` is null.

Data fetching:
- `useJobs` React hook that calls `GET /jobs` with the current filter values and returns the job list, pagination, and `scoring_unavailable` flag.
- Filter state is in the URL query string for bookmarking and navigation.

## DoD

- Job list page renders jobs from `GET /jobs` with all Search Profile filter parameters applied (AC-01).
- `ScoringUnavailableBanner` appears when the API response includes `scoring_unavailable: true` (AC-11).
- Jobs with `ai_score: null` show a placeholder ("Score not available") in the `AIScoreDisplay` (AC-11).
- `StaleJobWarningModal` appears when the user clicks "Generate documents" on a stale job; it shows the number of days since last update and the source URL (AC-10).
- Filter state round-trips correctly through the URL query string.
- Component renders correctly with no jobs (empty state message shown).
