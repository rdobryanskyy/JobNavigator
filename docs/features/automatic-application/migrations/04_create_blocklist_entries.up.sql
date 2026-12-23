-- Migration 04: create blocklist_entries
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class BlocklistEntry to backend/models/db.py; create_tables() builds it.

CREATE TABLE IF NOT EXISTS blocklist_entries (
    id         UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    name       VARCHAR     NOT NULL,
    name_key   VARCHAR     NOT NULL,   -- name without legal form, country and case (AC-17)
    kind       VARCHAR(20) NOT NULL,   -- current_employer | related | other
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_blocklist_entries_account_key UNIQUE (account_id, name_key)
);

CREATE INDEX IF NOT EXISTS ix_blocklist_entries_account_id
    ON blocklist_entries (account_id);
