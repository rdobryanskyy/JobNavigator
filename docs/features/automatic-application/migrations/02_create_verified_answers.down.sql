-- Rollback 02: drop verified_answers
-- Run it after rollbacks 13 and 03.
-- WARNING: drops all Verified Answers. This action cannot be reversed.

DROP TABLE IF EXISTS verified_answers;
