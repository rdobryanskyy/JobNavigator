-- Migration 07: create tailored_cvs
-- Staged for feature job-navigator. Promote to live migrations/ during implement.
-- Depends on: 02_create_jobs, 05_create_master_cvs, 06_create_applications

CREATE TABLE IF NOT EXISTS tailored_cvs (
    id               SERIAL      PRIMARY KEY,
    application_id   INTEGER     NOT NULL REFERENCES applications(id),
    master_cv_id     INTEGER     NOT NULL REFERENCES master_cvs(id),
    job_id           INTEGER     NOT NULL REFERENCES jobs(id),
    content          TEXT,
    file_path        TEXT,
    format           TEXT        NOT NULL,
    language         TEXT        NOT NULL,
    fact_sources     JSONB,
    unverified_facts JSONB,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- One tailored CV per application (one-to-one enforced at the DB level)
    CONSTRAINT uq_tailored_cvs_application UNIQUE (application_id)
    -- fact_sources: JSON mapping of CV fact text to Master CV section path (ADR-0007)
    -- unverified_facts: JSON array of facts flagged as not traceable to Master CV
);

-- FK index on master_cv_id: find tailored CVs by Master CV version
CREATE INDEX IF NOT EXISTS idx_tailored_cvs_master_cv
    ON tailored_cvs (master_cv_id);

-- FK index on job_id: find tailored CVs for a job
CREATE INDEX IF NOT EXISTS idx_tailored_cvs_job
    ON tailored_cvs (job_id);
