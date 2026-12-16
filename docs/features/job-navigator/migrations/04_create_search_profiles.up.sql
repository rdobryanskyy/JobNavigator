-- Migration 04: create search_profiles
-- Staged for feature job-navigator. Promote to live migrations/ during implement.
-- No FK dependencies.

CREATE TABLE IF NOT EXISTS search_profiles (
    id                SERIAL      PRIMARY KEY,
    name              TEXT        NOT NULL,
    job_titles        TEXT[]      NOT NULL DEFAULT '{}',
    skills            TEXT[]      NOT NULL DEFAULT '{}',
    locations         TEXT[]      NOT NULL DEFAULT '{}',
    salary_min        NUMERIC,
    salary_max        NUMERIC,
    languages         TEXT[]      NOT NULL DEFAULT '{}',
    experience_levels TEXT[]      NOT NULL DEFAULT '{}',
    is_active         BOOLEAN     NOT NULL DEFAULT true,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
