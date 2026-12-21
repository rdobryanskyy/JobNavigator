---
id: T5
layer: ui
deps: [T4]
acs: [AC-01, AC-05]
size: S
estimate: 1h
owner: "Tech Lead (Rostyslav Dobryanskyy)"
status: todo
---

# T5 — Integrate `TranslateButton` into `JobFeed.jsx`

## Goal

Mount `TranslateButton` in the job detail panel inside `JobFeed.jsx`. The
detail panel already shows `job.description`. After translation, the panel
shows the translated text and a language label (AC-01).

## References

- [spec.md §5 AC-01, AC-05](../spec.md#5-acceptance-criteria)
- [sad.md §5](../sad.md#5-building-block-view) — integration point: `frontend/src/screens/JobFeed.jsx`

## Work items

1. Import `TranslateButton` in `JobFeed.jsx`.
2. Add local state `displayedDescription` (init: `job.description`) and
   `displayedLang` (init: `null`) in the detail-panel section.
3. Mount `<TranslateButton>` below the description block:
   ```jsx
   <TranslateButton
     jobId={job.id}
     description={job.description}
     onTranslated={(text, lang) => {
       setDisplayedDescription(text);
       setDisplayedLang(lang);
     }}
   />
   ```
4. Render `displayedDescription` in the description block (instead of
   `job.description`).
5. When `displayedLang` is set, show a small language label badge above the
   description (e.g. "Translated to: English"). When `displayedLang` is `null`,
   show nothing. (AC-01)
6. Reset `displayedDescription` and `displayedLang` to initial values when the
   selected job changes (effect on `job.id`).

## Definition of Done

- The job detail panel shows `TranslateButton` for every job.
- After a successful translation, the description area shows the translated
  text and the language label.
- Clicking "Show original" in `TranslateButton` returns the description to the
  original text and removes the language label.
- When `job.description` is null or empty, the button is disabled in the panel
  (AC-05 — handled by `TranslateButton` props, verify end-to-end).
- Switching to a different job resets the display to the original description.

## Files touched

- `frontend/src/screens/JobFeed.jsx` (modify)
