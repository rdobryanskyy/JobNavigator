---
status: Accepted
owner: "Rostyslav Dobryanskyy"
reviewers: ["Tech Lead"]
updated_at: "2026-12-15"
feature_size: "XL"
ticket: ""
---

# 0002 — Keep React SPA for the web-frontend surface

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** Rostyslav Dobryanskyy

## Context

The upstream JobNavigator v3.1 uses React 18 + Vite as a client-side SPA. We must decide if we keep this or switch to a server-rendered framework (Next.js, Remix). The system is a localhost tool for one user. SEO and initial load time are not critical.

## Decision drivers

- Fork-and-extend strategy (ADR-0003) — minimize divergence from upstream
- One-user localhost tool — SEO and first-paint time are not relevant
- MVP ASAP — no time for a frontend rewrite (spec §2 Organisational constraint)

## Considered options

1. **Keep SPA (React 18 + Vite)** — no code change from upstream.
2. **Switch to SSR (Next.js or Remix)** — full frontend rewrite.

## Decision outcome

**Chosen:** Option 1. Keep the React SPA. The system is a localhost tool for one user. SPA gives a smooth, app-like experience. No code change is necessary. Future upstream updates can be cherry-picked.

## Consequences

**Positive**
- Zero frontend migration cost.
- Upstream merge path stays open.
- SPA gives a responsive, app-like UX.

**Negative**
- Initial load downloads the full JavaScript bundle (not a problem on localhost).
- No server-side rendering for content previews.

**Neutral**
- If SSR becomes important later, a migration to Next.js is possible but costs 2-4 weeks.

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
- Related ADR: [[0001-select-three-target-surfaces]]
