-- Migration 13: copy the US work-permit answers from personas to verified_answers (ADR-0004, AC-32)
-- Depends on: 01_create_apply_settings, 02_create_verified_answers
-- Staged for feature automatic-application.
-- Promote-time hint: write it as migrate_us_answers(db) in backend/seed.py and call it from run_seeds()
-- after seed_persona(). Keep the guard: run_seeds() runs at each start.
-- Guard: persona_copied_at. Without it, a restart would bring back an answer that the Job Seeker deleted.
-- One statement, so the copy and its guard succeed or fail together. personas does not change.

WITH src AS (
    SELECT p.account_id, p.work_auth::jsonb AS wa, COALESCE(p.updated_at, now()) AS confirmed_at
      FROM personas p
     WHERE p.account_id IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM apply_settings s
                        WHERE s.account_id = p.account_id AND s.persona_copied_at IS NOT NULL)
), copied AS (
    INSERT INTO verified_answers (account_id, kind, country, value, origin, confirmed_at)
    SELECT src.account_id, m.kind, 'US',
           CASE m.raw WHEN 'true' THEN 'yes' WHEN 'false' THEN 'no' ELSE m.raw END,
           'persona_copy', src.confirmed_at
      FROM src
     CROSS JOIN LATERAL (VALUES
           ('work_permit',             src.wa ->> 'authorized_us'),
           ('work_permit_type',        src.wa ->> 'work_auth_type'),
           ('visa_sponsorship_now',    src.wa ->> 'requires_sponsorship_now'),
           ('visa_sponsorship_future', src.wa ->> 'requires_sponsorship_future')
     ) AS m(kind, raw)
     WHERE COALESCE(m.raw, '') <> ''
    ON CONFLICT DO NOTHING
)
INSERT INTO apply_settings (account_id, persona_copied_at)
SELECT account_id, now() FROM src
ON CONFLICT (account_id) DO UPDATE SET persona_copied_at = EXCLUDED.persona_copied_at;
