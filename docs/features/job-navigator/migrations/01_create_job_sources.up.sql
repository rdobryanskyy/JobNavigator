-- Migration 01: create job_sources
-- Staged for feature job-navigator. Promote to live migrations/ during implement.
-- Promote-time hint: Alembic timestamp IDs — implement assigns the real timestamp at promotion.

CREATE TABLE IF NOT EXISTS job_sources (
    id                  SERIAL PRIMARY KEY,
    name                TEXT          NOT NULL,
    adapter_type        TEXT          NOT NULL,
    url                 TEXT          NOT NULL,
    schedule            TEXT,
    is_enabled          BOOLEAN       NOT NULL DEFAULT true,
    health_status       TEXT,
    last_run_at         TIMESTAMPTZ,
    last_success_at     TIMESTAMPTZ,
    last_error          TEXT,
    last_processed_hash TEXT,
    success_rate        NUMERIC(5, 2),
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT now()
);
