---
id: T1
layer: domain
deps: []
acs: [AC-05]
size: S
estimate: 2h
owner: "Tech Lead (Rostyslav Dobryanskyy)"
status: todo
---

# T1 — Implement `translator.py` domain module

## Goal

Create `backend/analyzer/translator.py`. This module exposes one public function:
`translate(text: str, target_lang: str) -> str`. It validates the input, calls
Google Translate via deep-translator, sanitizes the returned HTML with nh3, and
returns the sanitized translation.

## References

- [spec.md §5 AC-05](../spec.md#ac-05-us-01--domain-invariant) — empty text check
- [spec.md §6 NFR](../spec.md#6-non-functional-requirements) — 5000-character limit, XSS 0 vectors
- [sad.md §5](../sad.md#5-building-block-view) — module path `backend/analyzer/translator.py`
- [ADR-0001](../adr/0001-use-deep-translator-with-google-translate.md) — deep-translator GoogleTranslator
- [ADR-0002](../adr/0002-sanitize-translated-html-with-nh3.md) — nh3.clean()

## Work items

1. Add `deep-translator` and `nh3` to `requirements.txt`.
2. Create `backend/analyzer/translator.py`:
   - Define `TranslationServiceError(Exception)` for external-service failures.
   - Implement `translate(text, target_lang)`:
     - Raise `ValueError("description_empty")` when `text` is `None` or `""`
       after strip.
     - Raise `ValueError("description_too_long")` when `len(text) > 5000`.
     - Call `GoogleTranslator(source="auto", target=target_lang).translate(text)`.
     - Wrap any exception from deep-translator in `TranslationServiceError`.
     - Call `nh3.clean(translated)` on the result.
     - Return the sanitized string.
3. Add structured log line: `module=translator`, `target_lang`, `duration_ms`,
   `success` (true/false).

## Definition of Done

- `backend/analyzer/translator.py` exists and passes `flake8`.
- `translate("", "en")` raises `ValueError("description_empty")`.
- `translate("x" * 5001, "en")` raises `ValueError("description_too_long")`.
- When `GoogleTranslator.translate()` raises, `translate()` raises
  `TranslationServiceError`.
- The return value passes through `nh3.clean()` before it is returned.

## Files touched

- `backend/analyzer/translator.py` (new)
- `requirements.txt` (add `deep-translator`, `nh3`)
