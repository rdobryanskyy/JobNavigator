-- Rollback 03: drop job_source_jobs

DROP INDEX IF EXISTS idx_job_source_jobs_source;
DROP TABLE IF EXISTS job_source_jobs;
