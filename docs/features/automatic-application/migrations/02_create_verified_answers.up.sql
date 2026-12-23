-- Migration 02: create verified_answers
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class VerifiedAnswer to backend/models/db.py; create_tables() builds it.

CREATE TABLE IF NOT EXISTS verified_answers (
    id           UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id   UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    kind         VARCHAR(32) NOT NULL,
    country      VARCHAR(2),                                  -- ISO 3166-1 alpha-2; NULL = no country
    value        TEXT        NOT NULL,
    origin       VARCHAR(16) NOT NULL DEFAULT 'job_seeker',   -- job_seeker | persona_copy
    confirmed_at TIMESTAMPTZ NOT NULL DEFAULT now(),          -- start of the 90 days (AC-07)
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_verified_answers_account_id
    ON verified_answers (account_id);

-- One answer for each kind and country (AC-09, AC-32), also the lookup of a probable answer.
-- 'other' is free: one country can have many different questions of that kind.
CREATE UNIQUE INDEX IF NOT EXISTS uq_verified_answers_account_kind_country
    ON verified_answers (account_id, kind, country)
    WHERE country IS NOT NULL AND kind <> 'other';
