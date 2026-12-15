---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0004 — Use hybrid AI with cloud scoring and local generation

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

The system uses AI for three tasks: (1) job scoring/classification, (2) CV generation, (3) Cover Letter generation. The spec defines a data boundary (§6.1): Master CV content stays on the local machine. Cloud AI receives only job texts and skill keywords. We must decide which AI provider handles which task.

## Decision drivers

- Factual accuracy 100% (spec §6 NFR) — CV generation needs strong local model
- Cloud AI budget ≤ $50/month (spec §6 NFR)
- Data boundary: PII stays local (spec §6.1)
- AI scoring latency p95 ≤ 10 s cloud / ≤ 30 s local (spec §6 NFR)

## Considered options

1. **Hybrid: cloud scoring + local generation** — cloud AI for scoring/classification, local AI for CV/Cover Letter generation.
2. **All-local** — LM Studio/Ollama for all tasks.
3. **All-cloud** — Claude/ChatGPT/Gemini for all tasks (PII crosses the boundary).

## Decision outcome

**Chosen:** Option 1. Hybrid. Cloud AI is stronger at structured evaluation (scoring). Local AI keeps PII safe (generation). Cloud cost stays low because scoring uses short prompts (job text + skills, not full CV). If cloud is down, scoring falls back to local.

## Consequences

**Positive**
- Best scoring quality (cloud models).
- PII stays local (no Master CV data to cloud).
- Cloud cost stays within $50/month (scoring only).

**Negative**
- Two AI providers to configure and maintain.
- Cloud provider downtime affects scoring (graceful degradation to local).
- Local model quality must be strong enough for good CV generation.

**Neutral**
- If cloud budget allows, some generation tasks can be moved to cloud later (with the data-boundary audit).

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
