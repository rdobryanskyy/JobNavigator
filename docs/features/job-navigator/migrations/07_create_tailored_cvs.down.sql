-- Rollback 07: drop tailored_cvs

DROP INDEX IF EXISTS idx_tailored_cvs_job;
DROP INDEX IF EXISTS idx_tailored_cvs_master_cv;
DROP TABLE IF EXISTS tailored_cvs;
