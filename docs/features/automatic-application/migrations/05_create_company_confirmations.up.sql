-- Migration 05: create company_confirmations ("this is a different company", AC-17)
-- Depends on: 04_create_blocklist_entries
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class CompanyConfirmation to backend/models/db.py; create_tables() builds it.

CREATE TABLE IF NOT EXISTS company_confirmations (
    id                 UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id         UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    blocklist_entry_id UUID        NOT NULL REFERENCES blocklist_entries(id) ON DELETE CASCADE,
    company_key        VARCHAR     NOT NULL,   -- same normalization as blocklist_entries.name_key
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- Also the FK index: blocklist_entry_id is the first column
    CONSTRAINT uq_company_confirmations_entry_company UNIQUE (blocklist_entry_id, company_key)
);

CREATE INDEX IF NOT EXISTS ix_company_confirmations_account_id
    ON company_confirmations (account_id);
