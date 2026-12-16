-- Rollback 08: drop cover_letters

DROP INDEX IF EXISTS idx_cover_letters_job;
DROP TABLE IF EXISTS cover_letters;
