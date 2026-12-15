---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0006 — Use two-stage deduplication with Content Hash and fuzzy match

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

The system aggregates jobs from 25+ boards. The same job often appears on multiple boards with different URLs, slightly different formatting, or minor text variations. We must decide how to deduplicate them. The spec (AC-09) requires ≥ 90% duplicate detection and defines two stages.

## Decision drivers

- Deduplication accuracy ≥ 90% (spec §6 NFR)
- AC-09: exact match by Content Hash, then fuzzy match by company + title (≥80% similarity)
- URL is not a reliable dedup key (different boards have different URLs for the same job)

## Considered options

1. **Two-stage: Content Hash + fuzzy company/title match** — exact SHA hash on normalized text, then fuzzy string similarity on company name + job title.
2. **URL-based dedup only** — match by canonical URL.
3. **ML-based semantic similarity** — vector embeddings + cosine similarity.

## Decision outcome

**Chosen:** Option 1. Two-stage deduplication. Stage 1 catches exact copies (same text from different boards). Stage 2 catches near-duplicates with minor text differences (different wording but same company + same position, with ≥80% similarity threshold). This directly implements spec AC-09.

## Consequences

**Positive**
- Catches both exact and near-duplicates.
- Content Hash is fast (SHA on normalized text).
- The ≥80% fuzzy threshold is tunable.

**Negative**
- Fuzzy matching may produce false positives (different jobs at the same company with similar titles).
- Normalization rules (lowercasing, whitespace, HTML stripping) must be consistent across all adapters.

**Neutral**
- If ≥90% accuracy is not reached, the threshold or the normalization rules can be adjusted without a data migration.

## Links

- Spec: [[../spec.md]] AC-09
- SAD: [[../sad.md]] §10
