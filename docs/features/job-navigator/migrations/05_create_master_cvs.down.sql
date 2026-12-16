-- Rollback 05: drop master_cvs
-- Run this AFTER rolling back migrations that reference master_cvs (07, etc.).

DROP TABLE IF EXISTS master_cvs;
