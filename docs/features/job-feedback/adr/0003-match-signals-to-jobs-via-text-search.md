---
status: Accepted
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: []
updated_at: "2026-12-17"
feature_size: "M"
ticket: ""
---

# 0003 — Match signals to jobs via text search for batch re-score

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Tech Lead (Rostyslav Dobryanskyy)

## Context

Batch Re-score must determine which active Signal match which Job so that it can apply the -20 penalty per match (capped at -40). The spec requires arithmetic re-score without LLM calls. The system needs a matching strategy that works without LLM and achieves ≥ 100 jobs/sec throughput.

## Decision drivers

- Spec constraint: "Batch Re-score... arithmetic... no new LLM call" — LLM-based matching is excluded by the spec.
- QG-2: throughput ≥ 100 jobs/sec — the matching strategy must be fast.
- Signal `normalized_value` is a human-readable phrase (e.g., "German C1 required, have B1") — keyword matching against job description is a viable approach.
- AC-06: system must correctly identify when a job "requires knowledge of environmental law" and match it to a "domain_mismatch: environmental law" signal.

## Considered options

1. **Case-insensitive text search** — search for `normalized_value` keywords in `job.description` using Python `str.lower()` + `in` operator or SQL `ILIKE`.
2. **Regex pattern matching** — compile signal values into regex patterns for more flexible matching.
3. **TF-IDF / embedding similarity** — compute cosine similarity between signal embeddings and job description embeddings.

## Decision outcome

**Chosen:** Option 1 — case-insensitive text search. This is the simplest approach that meets the spec constraint and throughput target. The `normalized_value` from LLM extraction contains the key terms (e.g., "German C1", "environmental law"). A substring search in the job description is fast and effective for the typical signal categories.

## Consequences

**Positive**
- Very fast: string operations on loaded text, no external calls.
- Simple to implement and debug.
- Transparent: the user can see exactly what the signal value is and why it matched.

**Negative**
- May miss semantic matches (e.g., "Umweltrecht" in a German-language job description vs "environmental law" signal value). Mitigated: LLM extraction can produce both German and English terms.
- May produce false positives on common words. Mitigated: user can disable inaccurate signals.

**Neutral**
- A future version could add embedding similarity as an upgrade path, with text search as the fallback.

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
