-- Migration 06: create application_packages (the Application before and after sending, ADR-0009)
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class ApplicationPackage to backend/models/db.py; create_tables() builds it.

CREATE TABLE IF NOT EXISTS application_packages (
    id                 UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id         UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    job_id             UUID        REFERENCES jobs(id) ON DELETE SET NULL,          -- the record outlives the job
    company_id         UUID        REFERENCES companies(id) ON DELETE SET NULL,     -- set only for a career page
    resume_id          UUID        REFERENCES resumes(id) ON DELETE SET NULL,       -- Tailored CV made for this package
    cover_letter_id    UUID        REFERENCES cover_letters(id) ON DELETE SET NULL, -- Cover Letter made for this package
    application_id     UUID        REFERENCES applications(id) ON DELETE SET NULL,  -- tracker row
    company            VARCHAR,                                -- NULL = the employer is unknown (AC-19)
    company_key        VARCHAR,                                -- same normalization as blocklist_entries.name_key
    title              VARCHAR     NOT NULL,
    origin             VARCHAR(12) NOT NULL,                   -- manual | unattended
    status             VARCHAR(16) NOT NULL DEFAULT 'preparing',
    reason_code        VARCHAR(40),                            -- Handoff, block or failed AC-13 condition
    reason_detail      TEXT,
    form_url           VARCHAR,
    form_source        VARCHAR(12),                            -- career_page | pasted | import; NULL = no form
    ats                VARCHAR(32),                            -- same values as jobs.apply_ats
    form_read_status   VARCHAR(12),                            -- requested | reading | done | failed
    form_read_attempts INTEGER     NOT NULL DEFAULT 0,
    form_requested_at  TIMESTAMPTZ,
    form_structure     JSON,
    answers            JSON        NOT NULL DEFAULT '[]',
    consents           JSON        NOT NULL DEFAULT '[]',
    facts              JSON        NOT NULL DEFAULT '[]',
    open_items         JSON        NOT NULL DEFAULT '[]',
    submitted_at       TIMESTAMPTZ,
    submitted_via      VARCHAR(12),                            -- approval | unattended | manual
    copies_purged_at   TIMESTAMPTZ,                            -- AC-31
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- One package for each job (idempotency key of Flow 7); also the FK index
    CONSTRAINT uq_application_packages_job UNIQUE (job_id)
);

CREATE INDEX IF NOT EXISTS ix_application_packages_account_id
    ON application_packages (account_id);

-- Review list, newest first (p95 <= 1 s for 500 rows)
CREATE INDEX IF NOT EXISTS ix_application_packages_acct_status_updated
    ON application_packages (account_id, status, updated_at DESC);

-- Earlier applications of the same company (Flow 12, AC-23)
CREATE INDEX IF NOT EXISTS ix_application_packages_acct_company
    ON application_packages (account_id, company_key);

-- The worker takes the oldest form-read request (Critical flow 1, Flow 3)
CREATE INDEX IF NOT EXISTS ix_application_packages_form_queue
    ON application_packages (form_requested_at)
    WHERE form_read_status IN ('requested', 'reading');

-- FK indexes: ON DELETE SET NULL looks up these columns
CREATE INDEX IF NOT EXISTS ix_application_packages_company_id
    ON application_packages (company_id);
CREATE INDEX IF NOT EXISTS ix_application_packages_resume_id
    ON application_packages (resume_id);
CREATE INDEX IF NOT EXISTS ix_application_packages_cover_letter_id
    ON application_packages (cover_letter_id);
CREATE INDEX IF NOT EXISTS ix_application_packages_application_id
    ON application_packages (application_id);
