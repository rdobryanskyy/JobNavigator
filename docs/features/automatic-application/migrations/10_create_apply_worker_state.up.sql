-- Migration 10: create apply_worker_state (one row for the whole install, id = 1)
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class ApplyWorkerState to backend/models/db.py; create_tables() builds it.
-- No account_id: one worker serves all accounts, and the 2-minute pause applies to all accounts.

CREATE TABLE IF NOT EXISTS apply_worker_state (
    id                          INTEGER     NOT NULL PRIMARY KEY,
    last_seen_at                TIMESTAMPTZ,   -- dashboard warning after 60 s (SAD section 7)
    last_submission_finished_at TIMESTAMPTZ    -- pause of 2 minutes between Submissions (spec section 6)
);
