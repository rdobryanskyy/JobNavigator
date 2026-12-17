---
status: Accepted
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: []
updated_at: "2026-12-17"
feature_size: "M"
ticket: ""
---

# 0004 — Store signal penalty as separate column on Job

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Tech Lead (Rostyslav Dobryanskyy)

## Context

The scoring system stores the LLM score in `Job.best_cv_score` (Float) and per-resume scores in `Job.cv_scores` (JSON). Signal penalties must adjust these scores without losing the original LLM values. The batch re-score must be arithmetic (no LLM), and the feed must sort by adjusted score.

## Decision drivers

- QG-2: batch re-score throughput ≥ 100 jobs/sec — a single column UPDATE is fast.
- AC-08: batch re-score takes the stored LLM score and subtracts signal penalties — the original score must stay intact.
- AC-14: penalty cap at 40 — the system must store the total penalty and enforce the cap.
- Existing feed sorting uses `best_cv_score` — the sort expression must include the penalty.

## Considered options

1. **Separate `signal_penalty` column** — new Integer column (default 0) on Job. Feed sorts by `best_cv_score - signal_penalty`. Batch re-score writes only this column.
2. **Modify `best_cv_score` in place** — overwrite the original score with the adjusted value. Store the original score in a new `original_cv_score` column.
3. **Compute on the fly** — no stored penalty. Load active signals and compute matches for each feed request.

## Decision outcome

**Chosen:** Option 1 — separate `signal_penalty` column. The original `best_cv_score` stays intact. Batch re-score writes only `signal_penalty`. Feed sorts by `best_cv_score - signal_penalty`. This gives fast batch updates (one column) and preserves the original score for display and re-scoring.

## Consequences

**Positive**
- Original LLM score is preserved — no data loss when signals change.
- Fast batch update: one column write per job.
- Simple feed sort expression: `ORDER BY (best_cv_score - signal_penalty) DESC`.

**Negative**
- One more column on the jobs table.
- Feed sort requires an expression, not a plain column sort.

**Neutral**
- If a future version adds positive signals (bonus), the column can store a net adjustment (penalty - bonus).

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
- Related ADR: [[0001-dedicated-postgresql-tables-for-signal-storage.md]]
