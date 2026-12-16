# T11 — Implement AI Provider abstraction: cloud scoring, local generation, and graceful fallback

**Layer:** `app`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T8, T9
**ACs:** [spec.md §5 AC-11](../spec.md)

## Goal

Implement the AI Provider abstraction layer (ADR-0004). The system uses two AI providers: cloud (Claude / ChatGPT / Gemini) for job scoring and classification, and local (LM Studio / Ollama) for CV and Cover Letter generation. If the cloud provider is unavailable, scoring falls back to the local provider. If neither is available, jobs get `scoring_status=unavailable` and the dashboard shows a banner (AC-11).

**Data boundary (spec §6.1, ADR-0004):** The cloud provider receives only job text and skill keywords — never Master CV content or PII. The local provider receives Master CV content; it stays on the local machine.

## Implementation notes

1. Define `AIProvider` abstract base class in `backend/ai/provider.py`:
   - `score_job(job_text: str, skills: list[str]) -> ScoringResult` — cloud-safe (no PII).
   - `generate_document(prompt: str, master_cv_content: str) -> str` — local only (PII).

2. `CloudAIProvider(AIProvider)` in `backend/ai/cloud.py`:
   - Implements `score_job` via the configured cloud provider (Claude by default, selectable via env var).
   - `generate_document` raises `NotSupportedError` — cloud provider never receives PII (ADR-0004).
   - On timeout or HTTP error: raise `AIProviderUnavailableError`.

3. `LocalAIProvider(AIProvider)` in `backend/ai/local.py`:
   - Implements both `score_job` and `generate_document` via LM Studio / Ollama HTTP API (`host.docker.internal:1234`).
   - Used as scoring fallback when cloud is unavailable.

4. `AIProviderRouter` in `backend/ai/provider.py`:
   - `score_job`: try `CloudAIProvider` first; on `AIProviderUnavailableError` fall back to `LocalAIProvider`; if both fail return `ScoringResult(status=ScoringStatus.UNAVAILABLE)` without raising.
   - `generate_document`: always use `LocalAIProvider` (data boundary — PII stays local).

5. API keys and model names come from environment variables. Never hardcode them (spec §6.1 security).

## DoD

- `CloudAIProvider.score_job` with a mocked HTTP client returns `ScoringResult(score=float, explanation=str, status=ScoringStatus.SCORED)`.
- `LocalAIProvider.score_job` with a mocked HTTP client returns a valid `ScoringResult`.
- `AIProviderRouter.score_job` falls back to `LocalAIProvider` when `CloudAIProvider` raises `AIProviderUnavailableError`.
- `AIProviderRouter.score_job` returns `ScoringResult(status=ScoringStatus.UNAVAILABLE)` when both providers raise, without itself raising.
- `CloudAIProvider.generate_document` raises `NotSupportedError` — cloud provider never generates documents.
- All unit tests in `backend/ai/tests/test_provider.py` pass with `pytest -x` (all HTTP calls mocked).
