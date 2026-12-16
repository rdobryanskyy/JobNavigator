-- Rollback 01: drop job_sources
-- Run this AFTER rolling back migrations that reference job_sources (03, etc.).

DROP TABLE IF EXISTS job_sources;
