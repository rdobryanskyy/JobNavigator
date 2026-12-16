# T12 — Implement document generation service: language detection, Tailored CV and Cover Letter, fact tracing, and Master CV read-only guard

**Layer:** `app`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** L (up to 1 day — fact tracing algorithm is the most complex piece)
**Deps:** T8, T11
**ACs:** [spec.md §5 AC-02](../spec.md), [AC-05](../spec.md), [AC-06](../spec.md), [AC-10](../spec.md)

## Goal

Implement the document generation service. It orchestrates: Master CV guard, language detection, Local AI generation, and fact tracing. The result is a Tailored CV (with `fact_sources` and `unverified_facts`) and a Cover Letter, both saved to the Application.

This service is the most security-sensitive part of the codebase:
- It must never write to Master CV (ADR-0010, AC-06).
- It must flag AI-hallucinated facts so the Job Seeker can review them at Approval (ADR-0007).
- It must warn when the job is stale (AC-10).

## Implementation notes

1. `DocumentGenerationService.__init__` receives `MasterCVReader` (not `MasterCVWriter`). This enforces ADR-0010 structurally — there is no code path that writes to Master CV in this service.

2. `generate(application_id: int, job_id: int, language: str | None) -> GenerationResult`:
   - **Guard AC-05:** call `MasterCVReader.get_current()`. If None → raise `MasterCVAbsentError`.
   - **Guard AC-10:** check `job.last_updated_from_source`. If older than 7 days → include `stale_warning: StaleWarning(days_since_update=N, source_url=...)` in the result. Do NOT block generation — the caller decides.
   - **Language detection (ADR-0009, AC-02):** if `language` is None, detect from the job description text using `langdetect` or similar. Default to `"de"` for bilingual jobs (spec AC-02).
   - **Generation:** call `AIProviderRouter.generate_document` with a structured prompt containing the job description and Master CV content.
   - **Fact tracing (ADR-0007):** call `FactTracer.trace(generated_cv_text, master_cv_content) -> FactTraceResult` which returns `fact_sources` (map of CV fact → Master CV section) and `unverified_facts` (list of CV facts not found in Master CV).
   - **Save:** call `TailoredCVRepository.create` and `CoverLetterRepository.create`.

3. `FactTracer` in `backend/documents/fact_tracer.py`:
   - Splits the generated CV into fact-sized chunks (sentences or bullet points).
   - For each chunk, finds the best-matching section in the Master CV using fuzzy string similarity.
   - If similarity < threshold (default 70%), the fact goes into `unverified_facts`.
   - `fact_sources` is a JSON dict: `{fact_text: master_cv_section_id}`.

4. `LanguageDetector` in `backend/documents/language.py`:
   - Wraps `langdetect` or `lingua-language-detector`.
   - Falls back to `"de"` on detection failure or bilingual input.

## DoD

- `generate` raises `MasterCVAbsentError` when no Master CV exists (AC-05).
- `generate` returns a `GenerationResult` with `stale_warning` when `last_updated_from_source > 7 days` (AC-10).
- The returned `TailoredCV.fact_sources` has an entry for every fact in the generated CV body (AC-02, ADR-0007).
- `TailoredCV.unverified_facts` is non-empty when the AI includes a fact not found in the Master CV (AC-06 enforcement).
- `DocumentGenerationService` never calls any `MasterCVWriter` method — verified by test with a strict mock.
- All unit tests in `backend/documents/tests/test_generation.py` pass with `pytest -x` (Local AI and repositories mocked).
