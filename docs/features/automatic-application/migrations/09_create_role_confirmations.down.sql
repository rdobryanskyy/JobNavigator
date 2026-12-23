-- Rollback 09: drop role_confirmations
-- Run it before rollback 06.
-- WARNING: drops all role confirmations. This action cannot be reversed.

DROP TABLE IF EXISTS role_confirmations;
