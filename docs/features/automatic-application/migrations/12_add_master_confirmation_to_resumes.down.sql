-- Rollback 12: drop the confirmation columns from resumes
-- Deploy the code without these columns first: the ORM selects each mapped column.
-- WARNING: drops the Master CV confirmation. This action cannot be reversed.

ALTER TABLE resumes DROP COLUMN IF EXISTS master_confirmed_at;
ALTER TABLE resumes DROP COLUMN IF EXISTS master_confirmed_hash;
