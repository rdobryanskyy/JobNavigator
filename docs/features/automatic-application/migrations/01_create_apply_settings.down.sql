-- Rollback 01: drop apply_settings
-- Run it after rollback 13.
-- WARNING: drops Send Limits, the stop flag and the Unattended Mode state. This action cannot be reversed.

DROP TABLE IF EXISTS apply_settings;
