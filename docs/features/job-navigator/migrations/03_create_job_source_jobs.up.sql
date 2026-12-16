-- Migration 03: create job_source_jobs (many-to-many between jobs and job_sources)
-- Staged for feature job-navigator. Promote to live migrations/ during implement.
-- Depends on: 01_create_job_sources, 02_create_jobs

CREATE TABLE IF NOT EXISTS job_source_jobs (
    job_id        INTEGER     NOT NULL REFERENCES jobs(id),
    job_source_id INTEGER     NOT NULL REFERENCES job_sources(id),
    source_url    TEXT,
    scraped_at    TIMESTAMPTZ NOT NULL DEFAULT now(),

    PRIMARY KEY (job_id, job_source_id)
    -- PK index covers job_id as the leading key; no separate index on job_id is needed.
);

-- FK index on job_source_id: join from job_sources to jobs
CREATE INDEX IF NOT EXISTS idx_job_source_jobs_source
    ON job_source_jobs (job_source_id);
