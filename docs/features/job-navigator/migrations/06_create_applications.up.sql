-- Migration 06: create applications
-- Staged for feature job-navigator. Promote to live migrations/ during implement.
-- Depends on: 02_create_jobs

CREATE TABLE IF NOT EXISTS applications (
    id                     SERIAL      PRIMARY KEY,
    job_id                 INTEGER     NOT NULL REFERENCES jobs(id),
    status                 TEXT        NOT NULL DEFAULT 'draft',
    notes                  TEXT,
    stale_job_acknowledged BOOLEAN     NOT NULL DEFAULT false,
    submitted_at           TIMESTAMPTZ,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
    -- Valid statuses: draft | documents_ready | approved | applied | withdrawn (ADR-0008, AC-03).
    -- State machine transitions are enforced in the Python service layer, not by a DB constraint.
);

-- FK index on job_id: duplicate guard — find existing application for a job (AC-08, Flow 7)
CREATE INDEX IF NOT EXISTS idx_applications_job_id
    ON applications (job_id);

-- Filter applications by status (Flow 7)
CREATE INDEX IF NOT EXISTS idx_applications_status
    ON applications (status);

-- Partial UNIQUE index: enforce one Applied application per job (AC-08)
CREATE UNIQUE INDEX IF NOT EXISTS idx_applications_job_applied
    ON applications (job_id) WHERE status = 'applied';
