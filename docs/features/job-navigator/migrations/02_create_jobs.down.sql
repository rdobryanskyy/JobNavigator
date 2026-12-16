-- Rollback 02: drop jobs
-- Run this AFTER rolling back migrations that reference jobs (03, 06, 07, 08, etc.).

DROP INDEX IF EXISTS idx_jobs_ai_score;
DROP INDEX IF EXISTS idx_jobs_last_updated;
DROP INDEX IF EXISTS idx_jobs_scoring_status;
DROP INDEX IF EXISTS idx_jobs_dedup;
DROP TABLE IF EXISTS jobs;
