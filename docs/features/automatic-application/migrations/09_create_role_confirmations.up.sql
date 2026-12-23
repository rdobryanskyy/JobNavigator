-- Migration 09: create role_confirmations ("this is a different role", AC-23)
-- Depends on: 06_create_application_packages
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class RoleConfirmation to backend/models/db.py; create_tables() builds it.
-- The earlier application is a package or an old tracker row. Exactly one of the two columns has a value
-- when the row is created (checked in code).

CREATE TABLE IF NOT EXISTS role_confirmations (
    id                      UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id              UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    package_id              UUID        NOT NULL REFERENCES application_packages(id) ON DELETE CASCADE,
    previous_package_id     UUID        REFERENCES application_packages(id) ON DELETE CASCADE,
    previous_application_id UUID        REFERENCES applications(id) ON DELETE CASCADE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- The first one is also the FK index of package_id
    CONSTRAINT uq_role_confirmations_package UNIQUE (package_id, previous_package_id),
    CONSTRAINT uq_role_confirmations_application UNIQUE (package_id, previous_application_id)
);

CREATE INDEX IF NOT EXISTS ix_role_confirmations_account_id
    ON role_confirmations (account_id);
CREATE INDEX IF NOT EXISTS ix_role_confirmations_previous_package_id
    ON role_confirmations (previous_package_id);
CREATE INDEX IF NOT EXISTS ix_role_confirmations_previous_application_id
    ON role_confirmations (previous_application_id);
