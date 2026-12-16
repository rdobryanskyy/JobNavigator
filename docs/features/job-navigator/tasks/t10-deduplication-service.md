# T10 — Implement two-stage deduplication service: content hash then fuzzy company and title match

**Layer:** `app`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T7, T9
**ACs:** [spec.md §5 AC-09](../spec.md)

## Goal

Implement the two-stage deduplication pipeline (ADR-0006, spec AC-09). The service takes a `NormalizedJob` from an adapter, determines whether it already exists in the database, and either merges the source or inserts a new record.

**Stage 1:** Exact Content Hash match — fast O(1) lookup by UNIQUE index.
**Stage 2:** Fuzzy match by normalized company name and title — similarity ≥ 80%.

## Implementation notes

1. `DeduplicationService.process(job: NormalizedJob, source_id: int, source_url: str) -> JobRecord`:
   - Compute content hash using `compute_content_hash` from T4.
   - **Stage 1:** call `JobRepository.get_by_content_hash`. If found → call `JobRepository.add_source` and return.
   - **Stage 2:** call `JobRepository.get_fuzzy_dedup_candidates(job.normalized_company, job.normalized_title)`. For each candidate, compute `rapidfuzz.fuzz.token_sort_ratio` between the candidate's normalized fields and the new job's. If any candidate reaches ≥ 80% → call `JobRepository.add_source` and return.
   - If no match → call `JobRepository.create` to insert a new Job.

2. Use `rapidfuzz` (or `python-Levenshtein`) for fuzzy matching. Do not use an AI model for this step.

3. **Retry policy:** if the repository raises a database error, retry up to 3 times with exponential backoff (1 s, 2 s, 4 s). After 3 failures, log the job to a dead-letter log file (append-only JSON lines at `backend/worker/dead_letter.jsonl`) and continue processing the next job. Do not raise or stop the worker.

4. The service is stateless. The worker (T18) calls it in a loop for each scraped job.

## DoD

- Exact Content Hash match merges the new source into the existing Job without inserting a new row.
- Fuzzy match at ≥ 80% similarity merges the source into the matched Job without inserting a new row.
- Two inputs with < 80% similarity from each other both insert new Job rows.
- After 3 consecutive repository errors the job is appended to `dead_letter.jsonl` and the method returns without raising.
- All unit tests in `backend/jobs/tests/test_deduplication.py` pass with `pytest -x` (mocked repository).
