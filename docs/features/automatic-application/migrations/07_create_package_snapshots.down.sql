-- Rollback 07: drop package_snapshots
-- Run it after rollback 08 and before rollback 06.
-- WARNING: drops the exact copies of all sent documents. This action cannot be reversed.

DROP TABLE IF EXISTS package_snapshots;
