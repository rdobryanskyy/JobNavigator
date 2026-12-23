-- Migration 08: create submissions (queue, state and record in one table, ADR-0002)
-- Depends on: 06_create_application_packages, 07_create_package_snapshots
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class Submission to backend/models/db.py; create_tables() builds it.
-- Give both partial indexes postgresql_where and sqlite_where, as the Setting model does.

CREATE TABLE IF NOT EXISTS submissions (
    id                UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id        UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    package_id        UUID        NOT NULL REFERENCES application_packages(id) ON DELETE CASCADE,
    snapshot_id       UUID        REFERENCES package_snapshots(id) ON DELETE SET NULL,  -- NULL after AC-31
    snapshot_sha256   VARCHAR(64),             -- the hash that was approved; NULL after AC-31
    mode              VARCHAR(12) NOT NULL,    -- approval | unattended
    approved_at       TIMESTAMPTZ,             -- NULL in Unattended Mode; valid for 72 hours (AC-05)
    status            VARCHAR(12) NOT NULL DEFAULT 'queued',
    attempt           INTEGER     NOT NULL DEFAULT 0,   -- saved before the form opens (AC-30)
    reason_code       VARCHAR(40),
    reason_detail     TEXT,
    confirmation_text TEXT,                    -- what the employer showed (AC-03)
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at        TIMESTAMPTZ,             -- first attempt; uses the daily limit (AC-13)
    clicked_at        TIMESTAMPTZ,             -- saved before the click
    finished_at       TIMESTAMPTZ,
    resolved_at       TIMESTAMPTZ,             -- the Job Seeker gave the real result (AC-21)
    marked_error_at   TIMESTAMPTZ              -- the Job Seeker marked an error (AC-16)
);

CREATE INDEX IF NOT EXISTS ix_submissions_account_id
    ON submissions (account_id);

-- A package has one Submission that is active, unconfirmed or confirmed.
-- The database refuses a second send after an unclear result (quality goal 2).
CREATE UNIQUE INDEX IF NOT EXISTS uq_submissions_package_live
    ON submissions (package_id)
    WHERE status IN ('queued', 'running', 'clicking', 'unconfirmed', 'confirmed');

-- The worker takes the oldest queued row and finds interrupted rows after a restart
CREATE INDEX IF NOT EXISTS ix_submissions_open
    ON submissions (status, created_at)
    WHERE status IN ('queued', 'running', 'clicking');

-- Daily limit (AC-13), Trial Run count (AC-12), last three results (AC-16)
CREATE INDEX IF NOT EXISTS ix_submissions_acct_mode_started
    ON submissions (account_id, mode, started_at DESC);

-- FK indexes
CREATE INDEX IF NOT EXISTS ix_submissions_package_id
    ON submissions (package_id);
CREATE INDEX IF NOT EXISTS ix_submissions_snapshot_id
    ON submissions (snapshot_id);
