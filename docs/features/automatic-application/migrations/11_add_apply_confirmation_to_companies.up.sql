-- Migration 11: add the Job Seeker confirmation to companies (ADR-0006)
-- Staged for feature automatic-application.
-- Promote-time hint: add both statements to the run_migrations() list in backend/seed.py
-- and both columns to the Company model.
-- The hash covers the name and scrape_urls. If a later change gives a different hash,
-- the confirmation is not valid, whatever code path made the change (UI, API or MCP).
-- Safety: nullable columns without a default do not rewrite the table.

ALTER TABLE companies ADD COLUMN IF NOT EXISTS apply_confirmed_hash VARCHAR(64);
ALTER TABLE companies ADD COLUMN IF NOT EXISTS apply_confirmed_at TIMESTAMPTZ;
