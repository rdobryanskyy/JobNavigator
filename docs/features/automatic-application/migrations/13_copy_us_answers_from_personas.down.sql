-- Rollback 13: remove the copied US answers and clear the guard
-- Run it before rollbacks 02 and 01. The originals stay in personas.
-- WARNING: also removes a copied answer that the Job Seeker changed later, with its phrasings.

DELETE FROM verified_answers WHERE origin = 'persona_copy';
UPDATE apply_settings SET persona_copied_at = NULL WHERE persona_copied_at IS NOT NULL;
