-- Migration 01: create apply_settings (one row for each account)
-- Staged for feature automatic-application. Do not run it on a live database by hand.
-- Promote-time hint: add ORM class ApplySettings to backend/models/db.py; create_tables() builds it.
-- Not in the settings table: /api/settings can write there, and these values must have a PIN (ADR-0006).

CREATE TABLE IF NOT EXISTS apply_settings (
    id                               UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id                       UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    sending_stopped_at               TIMESTAMPTZ,                       -- NULL = sending is active (AC-15)
    unattended_enabled_at            TIMESTAMPTZ,                       -- NULL = Unattended Mode is off (AC-29)
    unattended_off_reason            VARCHAR(40),                       -- AC-16
    min_score                        INTEGER     NOT NULL DEFAULT 80,   -- AC-25: 70-100, checked in code
    daily_limit                      INTEGER     NOT NULL DEFAULT 5,    -- AC-25: 1-10, checked in code
    allowed_ats                      JSON        NOT NULL DEFAULT '[]', -- AC-25: empty at the start
    trial_run_since                  TIMESTAMPTZ,                       -- last marked error (AC-12); NULL = count all
    no_current_employer_confirmed_at TIMESTAMPTZ,                       -- AC-18
    persona_copied_at                TIMESTAMPTZ,                       -- guard of migration 13
    created_at                       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                       TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_apply_settings_account UNIQUE (account_id)
);

CREATE INDEX IF NOT EXISTS ix_apply_settings_account_id
    ON apply_settings (account_id);
