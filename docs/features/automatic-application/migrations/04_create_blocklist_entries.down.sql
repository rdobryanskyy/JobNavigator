-- Rollback 04: drop blocklist_entries
-- Run it after rollback 05.
-- WARNING: drops the Blocklist and the current employer. This action cannot be reversed.

DROP TABLE IF EXISTS blocklist_entries;
