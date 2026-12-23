-- Rollback 08: drop submissions
-- Stop the submitter container first. Run it before rollbacks 07 and 06.
-- WARNING: drops the send queue and the record of all Submissions. This action cannot be reversed.

DROP TABLE IF EXISTS submissions;
