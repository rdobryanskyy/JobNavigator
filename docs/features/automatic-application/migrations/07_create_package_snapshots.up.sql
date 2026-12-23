-- Migration 07: create package_snapshots (frozen content that an Approval refers to, ADR-0003)
-- Depends on: 06_create_application_packages
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class PackageSnapshot to backend/models/db.py; create_tables() builds it.
-- Declare cv_pdf and cover_letter_pdf as deferred(Column(LargeBinary)), so lists do not load them.
-- Rows are never updated. AC-31 deletes the row.

CREATE TABLE IF NOT EXISTS package_snapshots (
    id               UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id       UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    package_id       UUID        NOT NULL REFERENCES application_packages(id) ON DELETE CASCADE,
    version          INTEGER     NOT NULL,   -- the highest version is the current copy
    sha256           VARCHAR(64) NOT NULL,   -- over all content columns below
    cv_pdf           BYTEA       NOT NULL,
    cover_letter_pdf BYTEA,
    answers          JSON        NOT NULL,   -- each item keeps the id of its Verified Answer
    consents         JSON        NOT NULL,
    facts            JSON        NOT NULL,
    job_text         TEXT        NOT NULL,   -- normalized, for the comparison before sending (AC-05)
    form_text        TEXT,                   -- normalized; NULL = Handoff without a readable form
    form_url         VARCHAR,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- Also the FK index and the "current copy" lookup: package_id is the first column
    CONSTRAINT uq_package_snapshots_package_version UNIQUE (package_id, version)
);

CREATE INDEX IF NOT EXISTS ix_package_snapshots_account_id
    ON package_snapshots (account_id);
