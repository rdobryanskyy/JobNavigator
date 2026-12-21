---
id: T3
layer: tests
deps: [T2]
acs: [AC-01, AC-03, AC-04, AC-05, AC-06, AC-07]
size: M
estimate: 3h
owner: "Tech Lead (Rostyslav Dobryanskyy)"
status: todo
---

# T3 — Write backend tests for translator

## Goal

Write `backend/tests/test_translator.py`. The file contains unit tests for
`translator.py` and integration tests for `routes_translator.py`. Run with
`DATABASE_URL=sqlite:///:memory: pytest backend/tests/test_translator.py -v`.

## References

- [spec.md §5 AC-01, AC-03, AC-04, AC-05, AC-06, AC-07](../spec.md#5-acceptance-criteria)
- [spec.md §6 NFR](../spec.md#6-non-functional-requirements) — 5000-char limit, XSS 0 vectors
- [sad.md §10 QG-3, QG-4](../sad.md#10-quality-requirements) — XSS unit test, 422 on 5001 chars
- [data-model.md §5](../data-model.md#5-test-fixtures) — existing Job factory pattern

## Work items

**Unit tests — `translator.translate()`:**

1. `test_translate_empty_text` — `translate("", "en")` raises `ValueError`.
2. `test_translate_none_text` — `translate(None, "en")` raises `ValueError`.
3. `test_translate_too_long` — `translate("x" * 5001, "en")` raises `ValueError`.
4. `test_translate_xss_sanitized` — mock `GoogleTranslator.translate` to return
   `"<script>alert(1)</script><p>OK</p>"`. Assert the return value does NOT
   contain `<script>`.
5. `test_translate_service_error` — mock `GoogleTranslator.translate` to raise
   `Exception("throttled")`. Assert `TranslationServiceError` is raised.
6. `test_translate_happy_path` — mock `GoogleTranslator.translate` to return
   `"<p>Hello</p>"`. Assert the return value equals `"<p>Hello</p>"`.

**Integration tests — `POST /api/jobs/{job_id}/translate`:**

7. `test_route_happy_path_200` — job with description ≤ 5000 chars. Assert `200`
   and body has `translated_text` and `target_lang`. (AC-01, AC-07)
8. `test_route_job_not_found_404` — unknown UUID. Assert `404`.
9. `test_route_description_empty_422` — job with `description=""`. Assert `422`
   and `code == "translator.description_empty"`. (AC-05)
10. `test_route_description_too_long_422` — job with description 5001 chars.
    Assert `422` and `code == "translator.description_too_long"`. (spec §6 NFR)
11. `test_route_service_unavailable_503` — mock `translator.translate` to raise
    `TranslationServiceError`. Assert `503` and
    `code == "translator.service_unavailable"`. (AC-03)
12. `test_route_unauthenticated_401` — request without Bearer token. Assert `401`.
    (AC-04)
13. `test_route_all_10_langs` — parametrize over the 10 required language codes
    (`en`, `de`, `uk`, `es`, `fr`, `pl`, `tr`, `ar`, `zh-CN`, `pt`). Assert `200`
    for each. (AC-07)
14. `test_route_description_loading_422` — job with `description=None`. Assert
    `422` and `code == "translator.description_empty"`. (AC-06)

## Definition of Done

- All 14 tests pass: `pytest backend/tests/test_translator.py -v` exits 0.
- No test calls the real Google Translate API (all external calls are mocked).
- Coverage on `backend/analyzer/translator.py` and
  `backend/api/routes_translator.py` is 100%.

## Files touched

- `backend/tests/test_translator.py` (new)
