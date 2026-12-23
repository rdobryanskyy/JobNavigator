-- Rollback 10: drop apply_worker_state
-- Stop the submitter container first.
-- WARNING: drops the worker heartbeat. This action cannot be reversed.

DROP TABLE IF EXISTS apply_worker_state;
