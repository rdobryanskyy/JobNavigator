-- Rollback 05: drop company_confirmations
-- Run it before rollback 04.
-- WARNING: drops all company confirmations. This action cannot be reversed.

DROP TABLE IF EXISTS company_confirmations;
