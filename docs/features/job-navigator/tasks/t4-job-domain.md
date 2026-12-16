# T4 — Implement Job domain: normalization, content hash, and scoring_status invariants

**Layer:** `domain`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T1
**ACs:** [spec.md §5 AC-09](../spec.md), [AC-11](../spec.md)

## Goal

Implement the pure domain logic for the Job entity: text normalization (for fuzzy dedup), content hash computation (for exact dedup), and the `ScoringStatus` enum. This module has no database dependency — it is pure Python functions and value objects.

The normalization rules must be consistent across all adapters (ADR-0006). The content hash is the exact deduplication key (data-model.md `jobs.content_hash UNIQUE`).

## Implementation notes

1. `normalize_title(raw: str) -> str` — lower-case, strip punctuation, collapse whitespace.
2. `normalize_company_name(raw: str) -> str` — lower-case, strip legal suffixes (GmbH, AG, SE, Ltd, Inc), strip punctuation, collapse whitespace.
3. `compute_content_hash(normalized_text: str) -> str` — SHA-256 hex digest of the normalized job text. The input is the concatenation of `normalized_title + " " + normalized_company_name + " " + description` (or a defined canonical form).
4. `ScoringStatus` enum with values `PENDING`, `SCORED`, `UNAVAILABLE` — matches the `scoring_status` TEXT column values in [data-model.md](../data-model.md).
5. No SQLAlchemy, no database, no I/O. These are deterministic functions.

Write unit tests that verify:
- `normalize_title` and `normalize_company_name` produce identical output for inputs that differ only in case, whitespace, or punctuation.
- `compute_content_hash` returns the same SHA-256 for the same normalized input and a different SHA-256 for different inputs.
- `ScoringStatus` covers exactly the three values used in the data model.

## DoD

- `normalize_title` and `normalize_company_name` produce consistent output for inputs that differ only in case, whitespace, or punctuation.
- `compute_content_hash` returns a stable SHA-256 for the same input and a different value for different inputs.
- `ScoringStatus` enum covers `pending`, `scored`, and `unavailable` with no other values.
- All unit tests in `backend/jobs/tests/test_domain.py` pass with `pytest -x`.
