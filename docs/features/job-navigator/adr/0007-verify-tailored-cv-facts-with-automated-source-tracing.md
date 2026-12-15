---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0007 — Verify Tailored CV facts with automated source tracing

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

The system generates a Tailored CV from the Master CV and the job description. AI may hallucinate: add experience the Job Seeker does not have, or change facts. The spec requires 100% factual accuracy (§6 NFR) and that each fact in the Tailored CV has a source in the Master CV (AC-06, §6.1 abuse case). We must decide how to enforce this.

## Decision drivers

- Factual accuracy 100% (spec §6 NFR)
- AC-06: Master CV is read-only for all automated processes
- §6.1 abuse case: AI hallucination in CV

## Considered options

1. **Automated source tracing + human review** — the system traces each fact in the Tailored CV back to a section of the Master CV. Facts without a source are flagged. The Job Seeker reviews and fixes flagged facts during Approval.
2. **Human review only** — no automated tracing. The Job Seeker compares manually.
3. **AI self-check** — a second AI pass validates the first pass output.

## Decision outcome

**Chosen:** Option 1. Automated source tracing + human review. The automated check catches hallucinations before the Job Seeker sees the document. The human review (Approval step) catches what the automated check misses. This is a two-layer defense.

## Consequences

**Positive**
- Two-layer defense: automated + human.
- Flagged facts speed up human review (the Job Seeker knows where to look).
- 100% factual accuracy is achievable with both layers.

**Negative**
- The source tracing algorithm must handle paraphrasing (the AI may rephrase Master CV text).
- Complex to implement: requires structured Master CV data with section markers.

**Neutral**
- If the automated check is too strict (flags correct paraphrases), the similarity threshold can be adjusted.

## Links

- Spec: [[../spec.md]] AC-06, §6 NFR
- SAD: [[../sad.md]] §10
