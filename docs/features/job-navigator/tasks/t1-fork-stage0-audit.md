# T1 — Fork upstream JobNavigator v3.1; run Stage 0 audit; establish Docker Compose skeleton

**Layer:** `wiring`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** L (up to 1 day — audit findings are unknown until the fork runs)
**Deps:** none
**ACs:** none (foundation task; no spec AC is directly satisfied here)

## Goal

Fork the upstream JobNavigator v3.1 repository. Run the Stage 0 audit to determine which upstream features actually work. Establish a Docker Compose skeleton that starts all four containers (api, worker, frontend, postgres). Record the audit findings so later tasks can build on verified ground.

This task is the root of the dependency graph. All other tasks depend on it.

## Implementation notes

1. Fork `https://github.com/josephj/job-navigator` (or the confirmed v3.1 upstream) into the `JobNavigator` repo.
2. Run `docker compose up` with the upstream configuration.
3. For each claimed upstream capability, test it and record the result in `docs/features/job-navigator/_audit/stage0-findings.md`:
   - Job scraping (does the scheduler run and produce jobs?)
   - AI scoring (does the scoring pipeline run?)
   - CV tailoring (does the generation endpoint return a document?)
   - Application tracking (does the status workflow work?)
   - Chrome extension (not in MVP scope — note as out-of-scope)
4. Adjust the Docker Compose file to add the separate worker container (ADR-0001).
5. Create `.env.example` with every required variable (AI API keys, DB URL, LM Studio URL).
6. Document the upstream conventions (file structure, naming, test runner) in `docs/features/job-navigator/_audit/upstream-conventions.md`.

**Risk (sad.md §11):** upstream may not work as claimed. If more than 50% of features are broken, escalate before continuing — the fallback is to build from the same stack with no upstream code reuse.

## DoD

- `docker compose up --build` starts api, worker, frontend, and postgres containers without errors.
- Stage 0 audit findings are recorded in `docs/features/job-navigator/_audit/stage0-findings.md`.
- Upstream conventions (naming, test runner, ORM style) are recorded in `docs/features/job-navigator/_audit/upstream-conventions.md`.
- `.env.example` documents every required variable.
- The Docker Compose file has four services: `api`, `worker`, `frontend`, `postgres`.
