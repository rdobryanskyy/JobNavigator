-- Rollback 03: drop answer_phrasings
-- Run it before rollback 02.
-- WARNING: drops all confirmed phrasings. This action cannot be reversed.

DROP TABLE IF EXISTS answer_phrasings;
