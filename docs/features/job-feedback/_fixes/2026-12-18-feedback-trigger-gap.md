# Fix Record — 2026-12-18-feedback-trigger-gap

## Symptom

The user cannot find a button to leave feedback when they view a job on the detail panel (right side). The "Add feedback…" item exists only in the left-rail row menu (⋯ on each row).

## Root cause

**Gap.** No AC covered the trigger placement for the feedback modal. The implementation added the item to the row menu but not to the detail-panel head menu. Users view jobs on the detail panel and look for the button there.

## Triage

- **Outcome:** Gap (no AC covers the behavior).
- **Owning AC:** AC-01 (US-01) — the happy path says "opens the feedback modal" but does not say where.
- **New AC:** AC-16 — added with `<!-- added-by-fix: 2026-12-18 -->` marker.

## Pinning test

**File:** `frontend/src/__tests__/feedbackTrigger.test.js`

**Failing line (RED):** line 37 — `expect(headMenuBlock).toContain('Add feedback')`

The test reads `JobFeed.jsx` source and checks that "Add feedback" appears in both the row menu block and the head menu block. Before the fix, the head menu block did not contain it.

## Code fix

**File:** `frontend/src/screens/JobFeed.jsx`

Added one line to the detail-panel head menu array (after "Copy résumé with tracked links"):

```js
['Add feedback…', '', () => setFeedbackJob(d)],
```

## Spec patch

Added AC-16 to `docs/features/job-feedback/spec.md` § 5. Both menus must show "Add feedback…" and open the same FeedbackModal.

## Follow-ups

- None. The fix is one line. No drive-by refactors.
