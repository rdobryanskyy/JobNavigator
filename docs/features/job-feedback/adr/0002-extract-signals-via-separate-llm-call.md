---
status: Accepted
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: []
updated_at: "2026-12-17"
feature_size: "M"
ticket: ""
---

# 0002 — Extract signals via separate LLM call

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Tech Lead (Rostyslav Dobryanskyy)

## Context

The system must extract structured Signal (category + normalized_value) from free-text feedback. The existing `cv_scorer.py` already calls LLM for job scoring with a detailed rubric prompt. The design must decide whether signal extraction shares the scoring LLM call or uses a separate call.

## Decision drivers

- QG-3 (reliability): graceful degradation when LLM fails — a separate call path isolates the fallback (save as note) from scoring.
- QG-4: signal extraction latency ≤ 30 s p95 — a separate call has its own timeout and retry, independent of scoring.
- QG-1: feedback save latency ≤ 200 ms — the save itself is synchronous (DB write). The LLM call runs after the save returns.
- AC-09/AC-15: graceful degradation when LLM fails — a separate call path makes the fallback (save as note) simpler.
- Existing scorer prompt is 1000+ tokens and uses prompt caching — a signal extraction prompt is smaller and has different structure.

## Considered options

1. **Separate LLM call** — a new `signal_extractor.py` module with its own prompt, using the existing `llm_client.py` dispatcher.
2. **Embed in scoring rubric** — add signal-awareness to the scorer prompt, so scoring and extraction happen in one call.
3. **Manual extraction** — no LLM; Job Seeker picks category and value from a form.

## Decision outcome

**Chosen:** Option 1 — separate LLM call. This decouples extraction from scoring: different prompts, different latency budgets, independent error handling. The existing `llm_client.py` dispatcher supports this with no changes.

## Consequences

**Positive**
- Independent error handling: LLM failure during extraction does not affect scoring (and the reverse also holds).
- Smaller, focused prompt gives better extraction quality.
- Reuses existing `llm_client.py` and `llm_logger.py` without change.

**Negative**
- One more LLM call per feedback submission (cost and latency).
- A second prompt to maintain.

**Neutral**
- If a future version embeds signals into scoring, the extraction module stays as the primary path.

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
