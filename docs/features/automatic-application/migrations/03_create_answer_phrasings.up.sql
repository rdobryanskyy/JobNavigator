-- Migration 03: create answer_phrasings
-- Depends on: 02_create_verified_answers
-- Staged for feature automatic-application.
-- Promote-time hint: add ORM class AnswerPhrasing to backend/models/db.py; create_tables() builds it.

CREATE TABLE IF NOT EXISTS answer_phrasings (
    id                 UUID        NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
    account_id         UUID        REFERENCES accounts(id) ON DELETE CASCADE,
    verified_answer_id UUID        NOT NULL REFERENCES verified_answers(id) ON DELETE CASCADE,
    text               TEXT        NOT NULL,   -- the question as the form wrote it
    text_hash          VARCHAR(64) NOT NULL,   -- SHA-256 of the text without case and punctuation
    lang               VARCHAR(2),             -- de | en
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- One phrasing leads to one answer; also the exact-match lookup (Flow 4)
    CONSTRAINT uq_answer_phrasings_account_hash UNIQUE (account_id, text_hash)
);

CREATE INDEX IF NOT EXISTS ix_answer_phrasings_account_id
    ON answer_phrasings (account_id);

CREATE INDEX IF NOT EXISTS ix_answer_phrasings_verified_answer_id
    ON answer_phrasings (verified_answer_id);
