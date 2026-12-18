---
id: T8
layer: ui
deps: [T6]
owner: Tech Lead
size: M
status: todo
---

# T8 — FeedbackModal UI

**Feature:** [job-feedback](../spec.md) | **Layer:** ui
**Spec:** [spec.md §5 AC-01, AC-02, AC-03, AC-09, AC-15](../spec.md#5-acceptance-criteria)
**SAD:** [sad.md §5 Building block view (frontend/src/screens/)](../sad.md#5-building-block-view)
**API:** `POST /api/jobs/{job_id}/feedback`, `POST /api/signals/confirm`

## What to do

Create `frontend/src/components/FeedbackModal.jsx`.
Add a feedback button to the job card in `frontend/src/screens/JobFeed.jsx`.

### FeedbackModal states

The modal moves through these states:

1. **Write** — a `<textarea>` for the feedback text.
   - Empty submit → show inline error "Введіть текст відгуку" (AC-02). No API call.
   - Submit with text → call `POST /api/jobs/{job_id}/feedback`. Show a spinner.

2. **Review** — the extracted signal list returned by the API.
   - Each signal shows category, normalized_value, and the source text.
   - Each signal has an Accept / Reject toggle (all accepted by default).
   - A "Save signals" button calls `POST /api/signals/confirm` with the accepted list.
   - If the user closes the modal at this step, no signals are saved (ADR-0005 — in-memory only).

3. **Note** — shown when the API returns a note response (AC-09, AC-15).
   - Message: "Не вдалось витягнути конкретний сигнал. Відгук збережено як нотатку."
   - Suggests writing more specific text.

4. **Done** — confirmation shown after `POST /api/signals/confirm` succeeds.
   - Shows how many signals were saved and how many were duplicates.

### Existing patterns to reuse

Use existing `ui/` primitives (Modal, Button, Spinner) from the project.
Use Axios-based API client pattern from other screens.

### JobFeed.jsx change

Add a feedback icon button to each job card. On click, open `<FeedbackModal jobId={job.id} />`.
Do not change the layout of the existing card.

## Acceptance criteria

Satisfies: [spec.md §5 AC-01, AC-02, AC-03, AC-09, AC-15](../spec.md#5-acceptance-criteria).

## Definition of done

- `frontend/src/components/FeedbackModal.jsx` implements all four states.
- `frontend/src/screens/JobFeed.jsx` has a feedback button that opens the modal.
- Empty text submit shows the validation error without an API call.
- Closing the Review step does not persist signals.
- Note state shown when the API returns a note response.
- Manual browser test passes all AC-01–AC-03, AC-09, AC-15 happy and error paths.

## Files touched

- `frontend/src/components/FeedbackModal.jsx` (new)
- `frontend/src/screens/JobFeed.jsx` (add feedback button)
