# T20 — Source Registry UI: CRUD, enable/disable toggle, and health status display

**Layer:** `ui`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T14
**ACs:** [spec.md §5 AC-04](../spec.md), [AC-12](../spec.md), [AC-13](../spec.md)

## Goal

Implement the Source Registry page (US-01, US-10). The user manages job board sources: adds, edits, enables, disables, and monitors their health. Validation at the form level blocks saves for empty URL or unsupported adapter_type (AC-04). Health data (status badge, last success time, error message) is shown per source (AC-12).

## Implementation notes

Reuse the following from the upstream codebase (confirmed in T1 Stage 0 audit):
- Existing table or list layout components.
- Existing form modal component (or equivalent).
- Existing status badge component.

New or extended components:
1. `SourceRegistryPage` — main page. Fetches `GET /sources`. Shows a table with one row per source.
2. `SourceRow` — one row in the table. Columns: Name, Adapter Type, URL, Status Badge, Last Success, Error, Enable/Disable Toggle, Edit Button, Delete Button.
3. `HealthStatusBadge` — color-coded badge. `working` = green, `error` = red, `rate_limited` = yellow. Shows `last_success_at` as a relative time ("2 hours ago") and `last_error` text on hover or expand (AC-12).
4. `SourceFormModal` — add/edit form modal. Fields: Name, Adapter Type (select from supported values), URL, Schedule. Client-side validation: URL not empty, Adapter Type in allowed list. Shows an inline error per field without submitting (AC-04). On submit: calls `POST /sources` or `PUT /sources/{id}`.
5. `EnableToggle` — a toggle switch. On change: calls `PATCH /sources/{id}/enable`. Updates the row state immediately on success (optimistic update). Reverts on API error (AC-13).

Data fetching:
- `useSources` React hook that calls `GET /sources` and returns the source list.
- Mutations use `fetch` or the upstream API client confirmed in T1.

## DoD

- Source Registry page renders all sources with `HealthStatusBadge`, `last_success_at`, and `last_error` per row (AC-12).
- `SourceFormModal` shows an inline validation error and blocks form submission when `url` is empty (AC-04).
- `SourceFormModal` shows an inline validation error and blocks submission when `adapter_type` is not in the supported list (AC-04).
- `EnableToggle` calls `PATCH /sources/{id}/enable` and updates the row status without a full page reload (AC-13).
- Delete button removes the source and updates the list.
- Empty state message is shown when no sources exist.
