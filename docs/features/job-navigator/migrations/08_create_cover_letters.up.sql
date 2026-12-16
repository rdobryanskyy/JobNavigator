-- Migration 08: create cover_letters
-- Staged for feature job-navigator. Promote to live migrations/ during implement.
-- Depends on: 02_create_jobs, 06_create_applications

CREATE TABLE IF NOT EXISTS cover_letters (
    id             SERIAL      PRIMARY KEY,
    application_id INTEGER     NOT NULL REFERENCES applications(id),
    job_id         INTEGER     NOT NULL REFERENCES jobs(id),
    content        TEXT,
    file_path      TEXT,
    format         TEXT        NOT NULL,
    language       TEXT        NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- One cover letter per application (one-to-one enforced at the DB level)
    CONSTRAINT uq_cover_letters_application UNIQUE (application_id)
);

-- FK index on job_id: find cover letters for a job
CREATE INDEX IF NOT EXISTS idx_cover_letters_job
    ON cover_letters (job_id);
