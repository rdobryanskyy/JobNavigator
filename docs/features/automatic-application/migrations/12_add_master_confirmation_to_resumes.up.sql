-- Migration 12: add the Master CV confirmation to resumes (ADR-0008)
-- Staged for feature automatic-application.
-- Promote-time hint: add both statements to the run_migrations() list in backend/seed.py
-- and both columns to the Resume model.
-- The hash covers json_data. A different hash means that the base CV changed after the confirmation.
-- Safety: nullable columns without a default do not rewrite the table.

ALTER TABLE resumes ADD COLUMN IF NOT EXISTS master_confirmed_hash VARCHAR(64);
ALTER TABLE resumes ADD COLUMN IF NOT EXISTS master_confirmed_at TIMESTAMPTZ;
