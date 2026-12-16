-- Migration 02: create jobs
-- Staged for feature job-navigator. Promote to live migrations/ during implement.

CREATE TABLE IF NOT EXISTS jobs (
    id                       SERIAL        PRIMARY KEY,
    title                    TEXT          NOT NULL,
    normalized_title         TEXT          NOT NULL,
    company_name             TEXT          NOT NULL,
    normalized_company_name  TEXT          NOT NULL,
    location                 TEXT,
    description              TEXT,
    url                      TEXT,
    language                 TEXT,
    salary_min               NUMERIC,
    salary_max               NUMERIC,
    salary_currency          TEXT,
    experience_level         TEXT,
    content_hash             TEXT          NOT NULL,
    ai_score                 NUMERIC(5, 2),
    ai_score_explanation     TEXT,
    scoring_status           TEXT          NOT NULL DEFAULT 'pending',
    last_updated_from_source TIMESTAMPTZ   NOT NULL DEFAULT now(),
    posted_at                TIMESTAMPTZ,
    created_at               TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at               TIMESTAMPTZ   NOT NULL DEFAULT now(),

    CONSTRAINT uq_jobs_content_hash UNIQUE (content_hash)
);

-- Fuzzy dedup stage 2: candidates by normalized company name and title (AC-09, ADR-0006)
CREATE INDEX IF NOT EXISTS idx_jobs_dedup
    ON jobs (normalized_company_name, normalized_title);

-- Filter unscored jobs; list jobs without AI scores (AC-11, Flow 8)
CREATE INDEX IF NOT EXISTS idx_jobs_scoring_status
    ON jobs (scoring_status);

-- Staleness check for document generation (AC-10, Flow 9)
CREATE INDEX IF NOT EXISTS idx_jobs_last_updated
    ON jobs (last_updated_from_source);

-- Sort job list by AI relevance score (AC-01, Flow 1)
CREATE INDEX IF NOT EXISTS idx_jobs_ai_score
    ON jobs (ai_score DESC NULLS LAST);
