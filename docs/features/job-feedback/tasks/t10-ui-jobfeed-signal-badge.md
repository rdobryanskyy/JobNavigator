---
id: T10
layer: ui
deps: [T6]
owner: Tech Lead
size: S
status: todo
---

# T10 — JobFeed signal badge + adjusted score ordering

**Feature:** [job-feedback](../spec.md) | **Layer:** ui
**Spec:** [spec.md §5 AC-06, AC-10](../spec.md#5-acceptance-criteria)
**SAD:** [sad.md §6 Flow 6](../sad.md#6-runtime-view),
[sad.md §4 ADR-0004 (signal_penalty column)](../sad.md#4-solution-strategy)
**API:** `GET /api/jobs/{job_id}/signals`

## What to do

Change `frontend/src/screens/JobFeed.jsx` to show signal information on job cards.

### Changes

1. **Feed ordering (AC-06):** The backend already returns jobs ordered by
   `best_cv_score - signal_penalty`. Confirm that the existing feed query does this. If not,
   update the API call parameters to request the correct ordering.

2. **Signal badge (AC-10):** When a job has `signal_penalty > 0`, show a small badge on the
   card. The badge text is the number of triggered signals (e.g., "2 signals").

3. **Tooltip on hover (AC-10):** On hover over the badge, call
   `GET /api/jobs/{job_id}/signals` and show the triggered signal categories in a tooltip.
   Show a spinner while loading. Cache the result for the session (do not call the API again
   on the next hover for the same job).

4. **Adjusted score display:** Show the adjusted score (`best_cv_score - signal_penalty`) on
   the card. Keep the original `best_cv_score` visible in a secondary style (e.g., strikethrough
   or small grey text) so the Job Seeker can see what the LLM assigned before the penalty.

### Existing components to reuse

Use the existing `Badge` and `Tooltip` primitives from the project `ui/` library.
Do not add new npm packages.

## Acceptance criteria

Satisfies: [spec.md §5 AC-06, AC-10](../spec.md#5-acceptance-criteria).

## Definition of done

- Jobs with `signal_penalty > 0` show the badge.
- Hovering the badge shows category names in a tooltip.
- Feed is sorted by adjusted score (descending).
- Original LLM score is still visible.
- Manual browser test passes AC-06 and AC-10.

## Files touched

- `frontend/src/screens/JobFeed.jsx`
