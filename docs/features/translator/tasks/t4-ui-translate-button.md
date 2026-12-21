---
id: T4
layer: ui
deps: []
acs: [AC-01, AC-02, AC-03, AC-05, AC-06, AC-07, AC-08]
size: M
estimate: 3h
owner: "Tech Lead (Rostyslav Dobryanskyy)"
status: todo
---

# T4 — Implement `TranslateButton.jsx` component

## Goal

Create `frontend/src/components/TranslateButton.jsx`. The component gives the
Job Seeker one button to translate a job description and a "Show original" link
to restore the original text. All toggle state stays in component state — no
extra API call for "Show original" (sad.md §4, AC-02).

## References

- [spec.md §5 AC-01, AC-02, AC-03, AC-05, AC-06, AC-07, AC-08](../spec.md#5-acceptance-criteria)
- [sad.md §4](../sad.md#4-solution-strategy) — client-side toggle; re-translate always from original
- [sad.md §5](../sad.md#5-building-block-view) — component path
- [contracts/openapi.yaml](../contracts/openapi.yaml) — `POST /api/jobs/{job_id}/translate`

## Existing primitives reused

The component uses only these existing design-system tokens and patterns
(no new design tokens needed):

- `Button` (existing) — Translate button and "Show original" link
- `Select` / `DropdownMenu` (existing) — language picker
- CSS loading state class (existing `btn-loading` or `disabled` variant)
- Error toast / inline error (existing pattern from `FeedbackModal.jsx`)
- `fetchWithAuth` (existing API utility)

## Work items

**Props:**

```js
TranslateButton({ jobId, description, onTranslated })
// jobId: string (UUID)
// description: string | null
// onTranslated(text, lang): callback — parent updates the displayed description
```

**State:**

- `selectedLang` — string, default `"en"`
- `loading` — boolean
- `error` — string | null
- `originalText` — string | null (saved on first successful translation)
- `showingOriginal` — boolean

**Behavior:**

1. If `description` is null or `""`, render the button as disabled with tooltip
   "No text to translate". (AC-05)
2. If `description` is not null but the job is still loading, render a disabled
   button with tooltip "Description is still loading, try again later". (AC-06)
   The parent passes this state via `description` being an empty-but-not-null
   sentinel — document the convention in a comment.
3. On "Translate" click:
   - Set `loading = true`. Disable the button. (AC-01)
   - Save `description` as `originalText` on the first translation (AC-08).
   - POST `{ target_lang: selectedLang }` to
     `/api/jobs/{jobId}/translate` via `fetchWithAuth`.
   - On 200: call `onTranslated(translated_text, target_lang)`. (AC-01)
   - On non-200: set `error` to the user-facing message.
     For 503: "Translation temporarily unavailable, try again later." (AC-03)
   - Set `loading = false`.
4. Render "Show original" link when `originalText` is set and
   `!showingOriginal`. On click: call `onTranslated(originalText, null)` and
   set `showingOriginal = true`. (AC-02)
5. When the user clicks "Translate" after "Show original": send `originalText`
   (not the current display text) to the API. (AC-08)
6. Language dropdown lists at least 10 languages: `en`, `de`, `uk`, `es`,
   `fr`, `pl`, `tr`, `ar`, `zh-CN`, `pt`. (AC-07)

## Definition of Done

- Component renders without errors when mounted with a non-empty `description`.
- Clicking "Translate" disables the button and shows a loading indicator
  (AC-01). After success, `onTranslated` is called with the translated text.
- Clicking "Show original" calls `onTranslated` with the original text without
  an API call (AC-02).
- When the API returns 503, an error message is shown to the user (AC-03).
- When `description` is null or empty, the button is disabled with a tooltip
  (AC-05, AC-06).
- Re-translation always sends the original text, not the current translation
  (AC-08).
- The language dropdown contains all 10 required language codes (AC-07).

## Files touched

- `frontend/src/components/TranslateButton.jsx` (new)
