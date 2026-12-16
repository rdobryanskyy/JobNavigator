-- Rollback 06: drop applications
-- Run this AFTER rolling back migrations that reference applications (07, 08, etc.).

DROP INDEX IF EXISTS idx_applications_job_applied;
DROP INDEX IF EXISTS idx_applications_status;
DROP INDEX IF EXISTS idx_applications_job_id;
DROP TABLE IF EXISTS applications;
