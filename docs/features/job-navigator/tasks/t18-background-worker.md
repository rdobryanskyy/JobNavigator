# T18 — Background worker: APScheduler scraping schedule and AI scoring queue

**Layer:** `app`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T9, T10, T11, T6, T7
**ACs:** [spec.md §5 AC-01](../spec.md), [AC-09](../spec.md), [AC-11](../spec.md), [AC-12](../spec.md)

## Goal

Implement the background worker process (ADR-0001, sad.md §5). The worker runs as a separate Docker container and uses APScheduler to schedule two recurring pipelines:
1. **Scraping pipeline** — runs each adapter on its configured schedule; passes results through the deduplication service (T10).
2. **Scoring queue** — scores jobs with `scoring_status=pending` using the AI Provider abstraction (T11); writes the score back via the Job repository (T7).

The worker shares the PostgreSQL database with the API (sad.md §5). There is no direct IPC between worker and API.

## Implementation notes

1. `backend/worker/main.py` — entry point. Loads the APScheduler, registers jobs, starts the scheduler in blocking mode. Catches `KeyboardInterrupt` for clean shutdown.

2. `backend/worker/scheduler.py` — `WorkerScheduler`:
   - On startup: query all enabled sources from `SourceRegistryRepository.get_all()` and register a scraping job per source using its `schedule` cron expression.
   - Each scraping job calls `ScrapeAndIngestPipeline.run(source_id)`.
   - Scoring job: runs every 60 seconds; calls `ScoringQueueProcessor.process_batch(limit=50)`.

3. `backend/worker/scheduler.py` — `ScrapeAndIngestPipeline.run(source_id)`:
   - Load source config from `SourceRegistryRepository.get_by_id`.
   - Load the correct adapter by `adapter_type`.
   - Call `adapter.search(profile)` for each active Search Profile.
   - For each raw job: call `adapter.normalize()` then `DeduplicationService.process()`.
   - After run: call `AdapterHealthRecorder.record(source_id, result)` (AC-12).

4. `backend/worker/scoring_queue.py` — `ScoringQueueProcessor.process_batch(limit)`:
   - Call `JobRepository.get_unscored(limit)`.
   - For each job: call `AIProviderRouter.score_job(job.description, skills_from_profiles)`.
   - On success: call `JobRepository.update_score(id, score, explanation, SCORED)`.
   - On `AIProviderUnavailableError`: call `JobRepository.update_scoring_status(id, UNAVAILABLE)` (AC-11).

5. The worker process must not crash when one adapter or one job scoring call fails. All errors are caught per-item, logged, and health data is recorded (AC-12).

## DoD

- Worker process starts without error from `python -m backend.worker.main`.
- Enabled sources are scheduled using their `schedule` cron expression from the database.
- A simulated scrape (mocked adapter) results in jobs being inserted or merged in the database via the deduplication pipeline (AC-09).
- After a simulated scrape, the adapter `health_status` and `last_run_at` are updated in `job_sources` (AC-12).
- A simulated scoring batch sets `scoring_status=scored` on pending jobs and `scoring_status=unavailable` when the AI Provider is mocked to raise (AC-11).
- All tests in `backend/worker/tests/test_scheduler.py` pass with `pytest -x` (adapters, AI Provider, and repositories mocked).
