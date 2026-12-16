-- Migration 05: create master_cvs
-- Staged for feature job-navigator. Promote to live migrations/ during implement.
-- No FK dependencies. Each upload inserts a new row; the service layer reads the latest by id DESC.
-- AC-06: Master CV is read-only for automated processes. Enforced in the Python service layer (ADR-0010).

CREATE TABLE IF NOT EXISTS master_cvs (
    id         SERIAL      PRIMARY KEY,
    content    TEXT,
    file_path  TEXT,
    format     TEXT        NOT NULL,
    file_name  TEXT,
    version    INTEGER     NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    -- TBD: add CHECK (content IS NOT NULL OR file_path IS NOT NULL) if the repo adopts CHECK
    -- constraints after the Stage 0 audit of upstream JobNavigator v3.1.
);
