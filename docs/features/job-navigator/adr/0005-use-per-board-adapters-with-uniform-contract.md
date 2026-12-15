---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0005 — Use per-board adapters with uniform contract

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

The system must integrate 25+ German job boards. Each board has a different structure: some have APIs (Arbeitsagentur), some are JavaScript-rendered (Playwright), some are static HTML. We must decide the integration pattern.

## Decision drivers

- Adapter reliability ≥ 95% per week (spec §6 NFR) — a broken adapter must not affect others
- 25+ different board structures — API, Playwright, static HTML
- Each adapter needs its own rate limits and backoff (spec §6.1)
- Upstream already has 13 ATS handlers with a scraping engine

## Considered options

1. **Per-board adapter with uniform contract** — each board has its own adapter module with search/fetch_details/health_check/normalize.
2. **Generic scraper with per-board config** — one engine with CSS selectors and XPath per board.

## Decision outcome

**Chosen:** Option 1. Per-board adapters. Each adapter is independent and testable. A broken adapter does not affect the others. The uniform contract (search, fetch_details, health_check, normalize) lets the core system stay ignorant of board details. Each adapter has its own integration tests with HTML fixtures.

## Consequences

**Positive**
- Independent, testable adapters.
- A new board = a new adapter with no changes to the core.
- Per-adapter rate limits, error handling, and health status.

**Negative**
- 25+ adapter modules to build and maintain.
- The contract must be generic enough for all board types.
- Some boards may need adapter-specific workarounds.

**Neutral**
- The contract aligns with upstream's ATS handler patterns. Stage 0 audit confirms.

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
