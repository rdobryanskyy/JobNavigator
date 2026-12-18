---
id: T9
layer: ui
deps: [T6]
owner: Tech Lead
size: M
status: todo
---

# T9 — Signals screen UI

**Feature:** [job-feedback](../spec.md) | **Layer:** ui
**Spec:** [spec.md §5 AC-04, AC-05, AC-08, AC-12](../spec.md#5-acceptance-criteria)
**SAD:** [sad.md §5 Building block view (frontend/src/screens/Signals.jsx)](../sad.md#5-building-block-view)
**API:** `GET /api/signals`, `PATCH /api/signals/{id}`, `DELETE /api/signals/{id}`,
`POST /api/signals/{id}/toggle`, `POST /api/rescore`, `GET /api/rescore/status`

## What to do

Create `frontend/src/screens/Signals.jsx` and add it to the app routing.

### Screen layout

**Signal list:** One row per signal. Each row shows:
- Category badge (colour-coded by category type).
- `normalized_value` text.
- An enabled/disabled toggle (AC-05).
- An edit button — inline edit of `category` and `normalized_value` only (AC-12).
- A delete button with a confirmation step (AC-04).

**Re-score section** (bottom of screen or sidebar):
- Last re-score time (from `GET /api/rescore/status`).
- "Re-score all" button (AC-08) — calls `POST /api/rescore`. Shows a spinner during the call.
- After the call, shows the result: "Оброблено N вакансій".

**Empty state:** "No signals yet. Write feedback on a job to create your first signal."

### Edit behaviour (AC-12)

Inline edit opens two fields: a `<select>` for category and a `<textarea>` for
`normalized_value`. On save, calls `PATCH /api/signals/{id}`. On cancel, restores the
previous values. Only these two fields are editable.

### Routing

Add a route `/signals` to the existing React Router configuration. Add a nav link in the
existing navigation component.

## Acceptance criteria

Satisfies: [spec.md §5 AC-04, AC-05, AC-08, AC-12](../spec.md#5-acceptance-criteria).

## Definition of done

- `frontend/src/screens/Signals.jsx` exists.
- Route `/signals` is reachable from the navigation.
- Toggle, edit, delete, and re-score actions work in a manual browser test.
- Last re-score time is shown and updates after a re-score run.

## Files touched

- `frontend/src/screens/Signals.jsx` (new)
- `frontend/src/App.jsx` or the routing file (add `/signals` route and nav link)
