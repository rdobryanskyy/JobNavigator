-- Rollback 06: drop application_packages
-- Run it after rollbacks 09, 08 and 07.
-- WARNING: drops all Application packages. Tracker rows in applications stay. This action cannot be reversed.

DROP TABLE IF EXISTS application_packages;
