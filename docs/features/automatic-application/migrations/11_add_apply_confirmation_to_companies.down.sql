-- Rollback 11: drop the confirmation columns from companies
-- Deploy the code without these columns first: the ORM selects each mapped column.
-- WARNING: drops all company confirmations. This action cannot be reversed.

ALTER TABLE companies DROP COLUMN IF EXISTS apply_confirmed_at;
ALTER TABLE companies DROP COLUMN IF EXISTS apply_confirmed_hash;
