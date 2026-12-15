---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0003 — Fork and extend JobNavigator v3.1

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

We need a platform for job search, AI scoring, CV generation, and application management. The upstream JobNavigator v3.1 (vesaias/JobNavigator) already has these features. We must decide: fork and extend or build from scratch.

## Decision drivers

- MVP ASAP — IT hiring cycles are 2-4 weeks (spec §1 Context)
- Upstream already has dashboard, PostgreSQL storage, AI scoring, CV tailoring, 13 ATS handlers (description.md §1)
- Risk: upstream features may not work as claimed (spec §8 OQ)

## Considered options

1. **Fork and extend upstream** — use the upstream codebase, add German adapters, hybrid AI, and approval workflow.
2. **Build from scratch with same stack** — build everything from zero with Python/FastAPI/React.

## Decision outcome

**Chosen:** Option 1. Fork and extend. The upstream saves weeks of building proven infrastructure. Stage 0 audit will verify which features work. If the fork is not viable, the spec §8 OQ has a fallback: reconsider the approach before design.

## Consequences

**Positive**
- Weeks of infrastructure already exist (dashboard, DB, AI, scraping).
- Faster time to MVP.
- Can cherry-pick future upstream improvements.

**Negative**
- We inherit upstream conventions, bugs, and technical debt.
- Upstream code quality is unknown until Stage 0 audit.
- Merge conflicts when upstream updates diverge from our extensions.

**Neutral**
- Stage 0 audit is the validation gate. It runs before implementation.

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
